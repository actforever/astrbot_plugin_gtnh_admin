"""redstinger 的 AstrBot HTTP 适配插件。"""

import json
from typing import Any
from uuid import uuid4

import aiohttp
from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star

from .commands import parse_command
from .policy import allowed
from .protocol import RedstingerError, format_reply, parse_response


class RedstingerPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config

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
        params: dict[str, str] | None = None,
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
                raise RedstingerError(
                    f"redstinger 返回了无法解析的响应（HTTP {response.status}）"
                ) from exc

        return parse_response(response.status, payload, trace_id)

    async def _invoke(
        self,
        event: AstrMessageEvent,
        capability: str,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> str:
        if not self._can_use(event, capability):
            return f"无权使用能力：{capability}"
        try:
            return format_reply(
                await self._request(path, method=method, params=params, body=body)
            )
        except (RedstingerError, aiohttp.ClientError, TimeoutError) as exc:
            return f"调用 redstinger 失败：{exc}"

    @filter.command("rs", alias={"redstinger"})
    async def rs(self, event: AstrMessageEvent):
        """管理 GTNH 服务，输入 rs help 查看命令。"""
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
        """查询 GTNH 服务当前状态、运行状态和是否可处理游戏命令。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.status", "/api/v1/gtnh/control/status")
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

    @filter.llm_tool(name="redstinger_backups")
    async def backups_tool(self, event: AstrMessageEvent):
        """查询 GTNH 可用备份及其 UUID、文件名、状态和大小。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.backup.read", "/api/v1/gtnh/backup/list")
        )

    @filter.llm_tool(name="redstinger_backup_status")
    async def backup_status_tool(
        self, event: AstrMessageEvent, operation_id: str = "latest"
    ):
        """查询 GTNH 备份任务状态。

        Args:
            operation_id(string): 恢复或回滚任务 UUID，省略式可传 latest
        """
        params = (
            None if operation_id.lower() == "latest" else {"operation_id": operation_id}
        )
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.backup.read",
                "/api/v1/gtnh/backup/status",
                params=params,
            )
        )
