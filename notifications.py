"""按会话投递业务通知，进度与待发送队列一起持久化。"""

import asyncio
import logging
from copy import deepcopy
from datetime import UTC, datetime
from time import time

if __package__:
    from .templates import event_reply
else:
    from templates import event_reply

log = logging.getLogger(__name__)
KEY = "notifications_v1"
LABELS = {
    "gtnh.server.starting": "服务正在启动",
    "gtnh.server.started": "服务已启动",
    "gtnh.server.stopping": "服务正在停止",
    "gtnh.server.stopped": "服务已停止",
    "gtnh.server.crashed": "服务异常退出",
    "gtnh.server.unconfirmed": "服务操作结果未确认，请检查服务状态",
    "gtnh.snapshot.created": "快照创建完成",
    "gtnh.snapshot.failed": "快照创建超时",
    "gtnh.snapshot.restored": "快照恢复完成",
    "gtnh.snapshot.restore_failed": "快照恢复失败",
}
OPERATIONS = {
    "server/start",
    "server/stop",
    "server/restart",
    "snapshot/create",
    "snapshot/restore",
}


def render(event):
    topic = event["type"]
    data = event["payload"]
    text = LABELS[topic]
    if data.get("late"):
        text = "快照已补充确认"
    if data.get("late_start"):
        text = "存档已恢复，服务已就绪"
    elif data.get("state") == "succeeded_start_timeout":
        text = "存档已恢复，等待服务就绪超时"
    elif data.get("state") == "succeeded_start_failed":
        text = "存档已恢复，服务启动失败"
    elif data.get("state") == "recovery_required":
        text = "存档切换未确认，请人工检查"
    if topic.startswith("gtnh.snapshot."):
        uid = data.get("snapshot_id") or event["resource_id"]
        text += f"（ID：{uid[:8]}）"
        if data.get("display_name"):
            text += "\n名称：" + " ".join(data["display_name"].splitlines())[:80]
        if "size" in data:
            text += f"\n大小：{data['size'] / 1e9:.4f} GB"
    return text


class Notifications:
    def __init__(self, plugin):
        self.plugin = plugin
        self.options = plugin.config["notifications"]
        self.lock = asyncio.Lock()
        self.key = KEY + ":" + plugin.config["base_url"].rstrip("/")
        self.state = None

    async def save(self, state):
        await self.plugin.put_kv_data(self.key, state)
        self.state = state

    async def fetch(self, cursor=None):
        params = {} if cursor is None else {"after": str(cursor), "limit": "50"}
        response = await self.plugin._request("/api/v1/events", params=params)
        return response["data"]

    async def load(self):
        if self.state is None:
            self.state = await self.plugin.get_kv_data(self.key, None)
        if self.state is None:
            page = await self.fetch()
            await self.save(
                {
                    "stream": page["stream_id"],
                    "cursor": page["latest"],
                    "origins": {},
                    "queue": [],
                }
            )

    async def submit(self, event, send):
        async with self.lock:
            try:
                await self.load()
            except Exception as ex:  # noqa: BLE001 - 隔离外部适配器和存储故障
                log.warning("通知初始化失败 %s", type(ex).__name__)
            result = await send()
            data = result.get("data") or {}
            uid = data.get("id") or data.get("operation_id")
            if uid and data.get("accepted") and self.state is not None:
                state = deepcopy(self.state)
                state["origins"][uid] = [
                    event.unified_msg_origin,
                    int(time()) + 7 * 86400,
                ]
                try:
                    await self.save(state)
                except Exception as ex:  # noqa: BLE001 - 隔离外部适配器和存储故障
                    log.warning("操作已提交，回执目标未保存 %s", type(ex).__name__)
            return result

    def targets(self, topic, source):
        for rule in self.options.get("rules", []):
            if not rule.get("enabled", True) or topic not in rule.get("events", []):
                continue
            if source and source not in rule.get("sources", ["manual"]):
                continue
            for target in rule.get("targets", []):
                if isinstance(target, str) and target.strip():
                    yield target.strip()

    def enqueue(self, state, event, now):
        topic = event["type"]
        if topic not in LABELS:
            return
        data = event["payload"]
        ids = data.get("operation_ids", []) + [event["resource_id"]]
        origins = set()
        for uid in ids:
            origin = state["origins"].get(uid)
            if origin and self.options.get("reply_to_origin", True):
                origins.add(origin[0])
            if (
                topic != "gtnh.snapshot.failed"
                and data.get("state") != "succeeded_start_timeout"
            ):
                state["origins"].pop(uid, None)
        stamp = datetime.fromisoformat(event["created_at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        if now - stamp.timestamp() > 3600:
            return
        source = data.get("source")
        targets = origins | set(self.targets(topic, source))
        if not targets:
            return
        text = event_reply(
            self.plugin.config.get("event_templates", {}), event, render(event)
        )
        for target in sorted(targets):
            state["queue"].append(
                {
                    "id": event["id"],
                    "target": target,
                    "text": text,
                    "topic": topic,
                    "source": source,
                    "origin": target in origins,
                    "tries": 0,
                    "due": 0,
                    "expires": stamp.timestamp() + 3600,
                }
            )

    async def poll(self):
        async with self.lock:
            await self.load()

            page = await self.fetch(self.state["cursor"])
            state = deepcopy(self.state)
            now = time()
            state["origins"] = {k: v for k, v in state["origins"].items() if v[1] > now}
            if page["stream_id"] != state["stream"] or page["reset"]:
                log.warning("事件流已重建或游标过期，跳至最新位置")
                state.update(
                    stream=page["stream_id"],
                    cursor=page["latest"],
                    origins={},
                    queue=[],
                )
            else:
                if len(state["queue"]) >= 200:
                    return
                for event in page["events"]:
                    self.enqueue(state, event, now)
                state["cursor"] = page["next_cursor"]
            if state != self.state:
                await self.save(state)

    async def deliver(self):
        if self.state is None:
            return
        # 每轮每个会话至多一条，重试期间保持会话内顺序。
        seen = set()
        for item in list(self.state["queue"]):
            target = item["target"]
            if target in seen or len(seen) >= 10:
                continue
            seen.add(target)
            if item["due"] > time():
                continue
            allowed = (
                item["origin"] and self.options.get("reply_to_origin", True)
            ) or target in self.targets(item["topic"], item["source"])
            retry = False
            if allowed and item["expires"] > time():
                try:
                    async with asyncio.timeout(15):
                        if not await self.plugin.send_notification(
                            target, item["text"]
                        ):
                            raise RuntimeError("没有匹配的平台")
                except Exception as ex:  # noqa: BLE001 - 隔离外部适配器和存储故障
                    log.warning(
                        "通知投递失败 event=%s %s", item["id"], type(ex).__name__
                    )
                    retry = item["tries"] < 4
            async with self.lock:
                state = deepcopy(self.state)
                i = state["queue"].index(item)
                if retry:
                    state["queue"][i].update(
                        tries=item["tries"] + 1, due=time() + 10 * 2 ** item["tries"]
                    )
                else:
                    state["queue"].pop(i)
                await self.save(state)

    async def run(self):
        while True:
            for action in (self.poll, self.deliver):
                try:
                    await action()
                except Exception as ex:  # noqa: BLE001 - 隔离外部适配器和存储故障
                    log.warning("通知处理失败 %s", type(ex).__name__)
            await asyncio.sleep(max(1, int(self.options.get("poll_interval", 5))))
