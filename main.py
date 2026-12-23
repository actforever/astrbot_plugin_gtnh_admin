"""redstinger 的 AstrBot HTTP 适配插件。"""

import json
from typing import Any
from uuid import uuid4

import aiohttp
from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star

from .commands import ALIASES, parse_command
from .policy import allowed, migrate_access
from .protocol import (
    RedstingerError,
    format_reply,
    id_prefix,
    inspect_snapshot,
    inspect_task,
    parse_response,
    resolve_delete_ids,
    resolve_record,
)


class RedstingerPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        if migrate_access(config.get("access", {})):
            config.save_config()

    def _sender_id(self, event: AstrMessageEvent) -> str:
        return str(event.get_sender_id())

    def _can_use(self, event: AstrMessageEvent, capability: str) -> bool:
        access = self.config.get("access", {})
        return allowed(
            str(access.get("mode", "whitelist")),
            access.get("rules", []),
            self._sender_id(event),
            capability,
        )

    async def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, str | list[str]] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        base_url = str(self.config.get("base_url", "")).rstrip("/")
        if not base_url:
            raise RedstingerError("尚未配置 redstinger 地址")

        timeout = aiohttp.ClientTimeout(total=int(self.config.get("timeout", 30)))
        trace_id = str(uuid4())
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.request(
                method,
                f"{base_url}{path}",
                params=params,
                json=body,
                headers={"Accept": "application/json", "X-Trace-ID": trace_id},
            ) as response,
        ):
            try:
                payload = await response.json(content_type=None)
            except (json.JSONDecodeError, aiohttp.ContentTypeError) as exc:
                raise RedstingerError("无法解析服务响应") from exc

        return parse_response(response.status, payload)

    async def _inspect(self, params):
        if not params:
            latest = await self._request("/api/v1/gtnh/snapshot/status")
            return inspect_task(latest["data"])
        prefix = id_prefix(params["snapshot_id"])
        listing = await self._request("/api/v1/gtnh/snapshot/list")
        record = resolve_record(listing, prefix)
        return inspect_snapshot(record)

    async def _invoke(
        self,
        event: AstrMessageEvent,
        capability: str,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, str | list[str]] | None = None,
        body: dict[str, Any] | None = None,
    ) -> str:
        if not self._can_use(event, capability):
            return f"无权使用能力：{capability}"
        try:
            if path == "/api/v1/gtnh/snapshot/create" and params:
                body, params = params, None
            if path == "/api/v1/gtnh/snapshot/list" and params:
                try:
                    limit = int(params["lines"])
                    skip = int(params.get("skip", "0"))
                    page = int(params.get("page", "1"))
                except ValueError:
                    return "快照分页参数过大"
                return format_reply(
                    await self._request(path),
                    snapshot_limit=limit,
                    snapshot_offset=skip + (page - 1) * limit,
                )
            if path == "/api/v1/gtnh/snapshot/count":
                listing = await self._request("/api/v1/gtnh/snapshot/list")
                return format_reply(listing, snapshot_count=True)
            if path == "/api/v1/gtnh/snapshot/inspect":
                return await self._inspect(params)
            if path == "/api/v1/gtnh/snapshot/delete" and params:
                ids = params["snapshot_id"]
                prefixes = [
                    id_prefix(value)
                    for value in ([ids] if isinstance(ids, str) else ids)
                ]
                listing = await self._request("/api/v1/gtnh/snapshot/list")
                params = {"snapshot_id": resolve_delete_ids(listing, prefixes)}
            elif params and "snapshot_id" in params:
                prefix = id_prefix(params["snapshot_id"])
                listing = await self._request("/api/v1/gtnh/snapshot/list")
                item = resolve_record(listing, prefix)
                if item.get("status") != "ready":
                    raise RedstingerError("该快照暂不可用")
                if path == "/api/v1/gtnh/snapshot/metadata":
                    body = {**params, "snapshot_id": item["id"]}
                    await self._request(path, method=method, body=body)
                    if set(params) == {"snapshot_id", "display_name"}:
                        return "已重命名快照"
                    return "已更新快照"
                params = {"snapshot_id": item["id"]}
            return format_reply(
                await self._request(path, method=method, params=params, body=body)
            )
        except RedstingerError as exc:
            return str(exc)
        except TimeoutError:
            return "服务请求超时"
        except aiohttp.ClientError:
            return "服务连接失败"

    @filter.command("rs", alias=ALIASES)
    async def rs(self, event: AstrMessageEvent):
        """管理 GTNH 服务，输入 `rs help` 查看命令。"""
        result = parse_command(event.get_message_str())
        if isinstance(result, str):
            yield event.plain_result(result)
            return
        command, params = result
        yield event.plain_result(
            await self._invoke(
                event,
                command.capability,
                f"/api/v1/gtnh/{command.path}",
                method=command.method,
                params=params,
            )
        )

    @filter.llm_tool(name="redstinger_status")
    async def status_tool(self, event: AstrMessageEvent):
        """查询 GTNH 服务当前的启动、运行、停止或恢复阶段，不检测 RCON 连接。"""
        yield event.plain_result(
            await self._invoke(
                event, "gtnh.server.status", "/api/v1/gtnh/server/status"
            )
        )

    @filter.llm_tool(name="redstinger_players")
    async def players_tool(self, event: AstrMessageEvent):
        """查询 GTNH 当前在线玩家、人数和服务器人数上限。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.players", "/api/v1/gtnh/rcon/list")
        )

    @filter.llm_tool(name="redstinger_whitelist")
    async def whitelist_tool(self, event: AstrMessageEvent):
        """查询 GTNH 白名单成员。"""
        yield event.plain_result(
            await self._invoke(
                event, "gtnh.whitelist.read", "/api/v1/gtnh/rcon/whitelist"
            )
        )

    @filter.llm_tool(name="redstinger_snapshots")
    async def snapshots_tool(self, event: AstrMessageEvent):
        """查询 GTNH 可用快照及其短 ID、显示名称、大小（GB）和创建时间。"""
        yield event.plain_result(
            await self._invoke(
                event, "gtnh.snapshot.read", "/api/v1/gtnh/snapshot/list"
            )
        )

    @filter.llm_tool(name="redstinger_snapshot_status")
    async def snapshot_status_tool(self, event: AstrMessageEvent):
        """查询 GTNH 最近一次恢复任务的状态。"""
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.snapshot.read",
                "/api/v1/gtnh/snapshot/status",
            )
        )
