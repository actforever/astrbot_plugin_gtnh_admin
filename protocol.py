"""解析 gtnh-admin 的统一 HTTP 响应。"""

import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID


class GTNHAdminError(RuntimeError):
    """表示 gtnh-admin 返回的业务错误或不可解析响应。"""

    def __init__(self, message, payload=None):
        super().__init__(message)
        self.payload = payload


def parse_response(status: int, payload: Any) -> dict[str, Any]:
    """把 HTTP 与业务码转换为成功响应或明确异常。"""
    if not isinstance(payload, dict):
        raise GTNHAdminError("gtnh-admin 响应不是 JSON 对象")
    code = payload.get("code")
    business = 200 <= status < 300 and type(code) is int
    if not business or code != 0:
        message = payload.get("message")
        raise GTNHAdminError(
            message if isinstance(message, str) and message.strip() else "服务请求失败",
            payload if business else None,
        )
    return payload


_TASK_STATES = {
    "preparing": "正在准备",
    "extracting": "正在解压",
    "switching": "正在切换存档",
    "succeeded": "恢复成功",
    "compensating": "正在还原原存档",
    "stopping_service": "正在停止服务",
    "starting_service": "正在启动服务",
    "succeeded_start_timeout": "存档已恢复，等待服务就绪超时",
    "succeeded_start_failed": "恢复成功，但服务启动失败",
    "failed": "恢复失败",
    "recovery_required": "需要人工检查存档",
}


def _short_id(value: str, width: int = 8) -> str:
    return value.replace("-", "")[:width]


def _display_width(items, key):
    ids = [item[key].replace("-", "") for item in items if item.get(key)]
    for width in range(8, 32, 4):
        if len({value[:width] for value in ids}) == len(ids):
            return width
    return 32


def _task_reply(task: dict[str, Any], width: int = 8) -> str:
    if task["state"] == "idle":
        return "暂无恢复记录"
    state = _TASK_STATES.get(task["state"], "状态未知")
    error = f"（{task['error']}）" if task.get("error") else ""
    return f"恢复操作 {_short_id(task['operation_id'], width)} {state}{error}"


def id_prefix(value: str) -> str:
    compact = value.replace("-", "").lower()
    if not re.fullmatch(r"[0-9a-f]{4,32}", compact):
        raise GTNHAdminError("请提供至少 4 位的十六进制 ID 前缀或完整 UUID")
    canonical = str(UUID(compact.ljust(32, "0")))
    if "-" in value and (
        value.endswith("-") or not canonical.startswith(value.lower())
    ):
        raise GTNHAdminError("ID 格式无效")
    return compact


def resolve_record(payload, prefix):
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("snapshots"), list):
        raise GTNHAdminError("列表格式异常")
    matches = []
    for item in data["snapshots"]:
        try:
            uid = UUID(str(item["id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise GTNHAdminError("列表中的 ID 无效") from exc
        if uid.hex.startswith(prefix):
            matches.append(item)
    if not matches:
        raise GTNHAdminError("未找到匹配的快照，请核对快照 ID")
    if len(matches) != 1:
        raise GTNHAdminError("匹配到多条记录，请使用更长的 ID 或完整 UUID")
    return matches[0]


def resolve_delete_ids(listing, prefixes):
    ids = []
    for prefix in prefixes:
        item = resolve_record(listing, prefix)
        if item.get("status") != "ready":
            raise GTNHAdminError("该快照暂不可用")
        if item["id"] in ids:
            raise GTNHAdminError("快照 ID 重复")
        ids.append(item["id"])
    return ids


def inspect_task(task):
    if task["state"] == "idle":
        return _task_reply(task)
    created = _created_at(task) if task.get("created_at") else "无"
    switched = task["state"] in {
        "starting_service",
        "succeeded",
        "succeeded_start_timeout",
        "succeeded_start_failed",
    }
    label = "临时还原点 ID" if switched else "恢复操作 ID"
    target = f"`{task['snapshot_id']}`" if task.get("snapshot_id") else "无"
    return (
        "| 属性 | 内容 |\n"
        "| --- | --- |\n"
        f"| {label} | `{task['operation_id']}` |\n"
        f"| 创建时间 | {created} |\n"
        f"| 状态 | `{_TASK_STATES.get(task['state'], '状态未知')}` |\n"
        f"| 目标快照 ID | {target} |\n"
        f"| 错误信息 | {_markdown_text(task.get('error') or '无')} |"
    )


def _created_at(item):
    created = datetime.fromisoformat(item["created_at"]).astimezone(
        timezone(timedelta(hours=8))
    )
    return f"{created:%Y-%m-%d %H:%M:%S}"


def _markdown_text(value):
    text = " ".join(value.splitlines())
    return re.sub(r"([\\|`*_\[\]<>~#])", r"\\\1", text)


def _tag(value):
    text = " ".join(value.splitlines()).replace("|", r"\|")
    fence = "`" * (1 + max(map(len, re.findall(r"`+", text)), default=0))
    if text.startswith("`") or text.endswith("`"):
        text = f" {text} "
    return f"{fence}{text}{fence}"


def inspect_snapshot(item):
    display_name = _markdown_text(item.get("display_name") or item["filename"])
    source = item.get(
        "source", "checkpoint" if item.get("kind") == "directory" else "未知"
    )
    tags = " ".join(_tag(tag) for tag in item.get("tags", [])) or "无"
    return (
        "| 属性 | 内容 |\n"
        "| --- | --- |\n"
        f"| ID | `{item['id']}` |\n"
        f"| 显示名称 | {display_name} |\n"
        f"| 创建时间 | {_created_at(item)} |\n"
        f"| 大小 | {item['size'] / 1_000_000_000:.4f} GB |\n"
        f"| 状态 | `{item['status']}` |\n"
        f"| 来源 | `{source}` |\n"
        f"| 标签 | {tags} |\n"
        f"| 描述 | {_markdown_text(item.get('description') or '无')} |\n"
        f"| 文件名 | {_markdown_text(item['filename'])} |"
    )


def snapshot_page(data, limit, offset):
    items = [
        item
        for item in data["snapshots"]
        if item.get("status") in {"ready", "creating", "failed"}
    ]
    end = offset + limit if limit else None
    return items[offset:end], len(items), _display_width(data["snapshots"], "id")


def format_reply(
    payload: dict[str, Any],
    *,
    snapshot_limit: int | None = None,
    snapshot_offset: int = 0,
    snapshot_count: bool = False,
    restore: bool = False,
) -> str:
    """指令和 LLM 工具共用文字回复，只展示查询和后续操作需要的信息。"""
    message = str(payload.get("message") or "操作成功")
    data = payload.get("data")
    if not isinstance(data, dict):
        return message
    if {"state", "running", "ready"} <= data.keys():
        return (
            "| 属性 | 内容 |\n"
            "| --- | --- |\n"
            f"| 服务状态 | `{data['state']}` |\n"
            f"| 正在运行 | `{str(data['running']).lower()}` |\n"
            f"| 就绪状态 | `{str(data['ready']).lower()}` |"
        )
    if "lines" in data:
        lines = data["lines"]
        if not isinstance(lines, list) or not all(
            isinstance(line, str) for line in lines
        ):
            raise GTNHAdminError("日志格式异常")
        if not lines:
            return message
        text = "\n".join(lines)
        fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
        return f"{fence}txt\n{text}\n{fence}"
    if "players" in data:
        names = "、".join(data["players"])
        suffix = f"：{names}" if names else ""
        if "max_players" in data:
            return f"在线玩家（{data['online_count']}/{data['max_players']}）{suffix}"
        return f"白名单（{data['count']} 人）{suffix}"
    if "whitelisted" in data and "changed" not in data:
        if data["whitelisted"]:
            return f"{data['player_name']} 已在白名单中"
        return f"{data['player_name']} 不在白名单中或已被移除"
    if data.get("accepted") and data.get("id"):
        return f"{message}（ID：{_short_id(data['id'])}）"
    if "snapshots" in data:
        if snapshot_count:
            count = sum(item.get("status") == "ready" for item in data["snapshots"])
            return f"共 {count} 个可用快照"
        return snapshot_table(*snapshot_page(data, snapshot_limit, snapshot_offset))
    if "operation_id" in data and "in_progress" in data and "state" in data:
        return message
    if "operation_id" in data:
        if "state" in data:
            return _task_reply(data)
        uid = _short_id(data["operation_id"])
        if restore and data.get("accepted"):
            return f"{message}（还原点 ID：{uid}）"
        return f"{message}（操作 ID：{uid}）"
    return message


def snapshot_table(items, total, width):
    if not total:
        return "暂无可用快照"
    if not items:
        return "超出查询范围"
    rows = []
    for item in items:
        display_name = item["display_name"].replace("\\", "\\\\").replace("|", "\\|")
        display_name = " ".join(display_name.splitlines())
        rows.append(
            f"| {_short_id(item['id'], width)} | {display_name} | "
            f"{_created_at(item)} | {item['status']} | {item['size'] / 1_000_000_000:.4f} GB |"
        )
    return "\n".join(
        [
            "| ID | 名称 | 创建时间 | 状态 | 文件大小 |",
            "| --- | --- | --- | --- | ---: |",
            *rows,
        ]
    )
