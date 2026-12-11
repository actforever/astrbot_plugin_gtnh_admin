"""redstinger 的 AstrBot HTTP 适配插件。"""

import json
from typing import Any
from uuid import uuid4

import aiohttp
from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star

from .policy import allowed
from .protocol import RedstingerError, parse_response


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

    @staticmethod
    def _format(payload: dict[str, Any]) -> str:
        message = str(payload.get("message") or "ok")
        data = payload.get("data")
        if data is None:
            return message
        return f"{message}\n{json.dumps(data, ensure_ascii=False, indent=2)}"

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
            return self._format(
                await self._request(path, method=method, params=params, body=body)
            )
        except (RedstingerError, aiohttp.ClientError, TimeoutError) as exc:
            return f"调用 redstinger 失败：{exc}"

    @staticmethod
    def _confirmed(value: str) -> bool:
        return value.lower() in {"confirm", "yes", "确认"}

    @filter.command_group("redstinger")
    def redstinger(self):
        """redstinger 管理指令。"""

    @redstinger.command("status")
    async def status(self, event: AstrMessageEvent):
        """查询 GTNH 服务状态。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.status", "/api/v1/gtnh/control/status")
        )

    @redstinger.command("players")
    async def players(self, event: AstrMessageEvent):
        """查询在线玩家。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.players", "/api/v1/gtnh/rcon/list")
        )

    @redstinger.command("whitelist")
    async def whitelist(self, event: AstrMessageEvent):
        """查询白名单。"""
        yield event.plain_result(
            await self._invoke(
                event, "gtnh.whitelist.read", "/api/v1/gtnh/rcon/whitelist"
            )
        )

    @redstinger.command("whitelist_add")
    async def whitelist_add(self, event: AstrMessageEvent, player_name: str):
        """添加白名单玩家。"""
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.whitelist.write",
                "/api/v1/gtnh/rcon/whitelist/add",
                method="POST",
                params={"player_name": player_name},
            )
        )

    @redstinger.command("whitelist_remove")
    async def whitelist_remove(self, event: AstrMessageEvent, player_name: str):
        """移除白名单玩家。"""
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.whitelist.write",
                "/api/v1/gtnh/rcon/whitelist/remove",
                method="POST",
                params={"player_name": player_name},
            )
        )

    @redstinger.command("start")
    async def start(self, event: AstrMessageEvent):
        """提交服务启动任务。"""
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.control.start",
                "/api/v1/gtnh/control/start",
                method="POST",
            )
        )

    @redstinger.command("stop")
    async def stop(self, event: AstrMessageEvent, confirm: str):
        """停止服务，第二参数须为 confirm。"""
        result = (
            await self._invoke(
                event,
                "gtnh.control.stop",
                "/api/v1/gtnh/control/stop",
                method="POST",
            )
            if self._confirmed(confirm)
            else "确认参数无效，请使用 confirm"
        )
        yield event.plain_result(result)

    @redstinger.command("restart")
    async def restart(self, event: AstrMessageEvent, confirm: str):
        """重启服务，第二参数须为 confirm。"""
        result = (
            await self._invoke(
                event,
                "gtnh.control.restart",
                "/api/v1/gtnh/control/restart",
                method="POST",
            )
            if self._confirmed(confirm)
            else "确认参数无效，请使用 confirm"
        )
        yield event.plain_result(result)

    @redstinger.command("backups")
    async def backups(self, event: AstrMessageEvent):
        """查询备份列表。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.backup.read", "/api/v1/gtnh/backup/list")
        )

    @redstinger.command("backup_status")
    async def backup_status(self, event: AstrMessageEvent, operation_id: str):
        """查询备份任务，operation_id 可传 latest。"""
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

    @redstinger.command("backup_history")
    async def backup_history(self, event: AstrMessageEvent):
        """查询备份恢复和回滚历史。"""
        yield event.plain_result(
            await self._invoke(event, "gtnh.backup.read", "/api/v1/gtnh/backup/history")
        )

    @redstinger.command("backup_start")
    async def backup_start(self, event: AstrMessageEvent):
        """触发服务端备份。"""
        yield event.plain_result(
            await self._invoke(
                event,
                "gtnh.backup.start",
                "/api/v1/gtnh/rcon/backup/start",
                method="POST",
            )
        )

    @redstinger.command("restore")
    async def restore(self, event: AstrMessageEvent, backup_id: str, confirm: str):
        """恢复备份，第三参数须为 confirm。"""
        result = (
            await self._invoke(
                event,
                "gtnh.backup.restore",
                "/api/v1/gtnh/backup/restore",
                method="POST",
                params={"backup_id": backup_id},
            )
            if self._confirmed(confirm)
            else "确认参数无效，请使用 confirm"
        )
        yield event.plain_result(result)

    @redstinger.command("rollback")
    async def rollback(self, event: AstrMessageEvent, operation_id: str, confirm: str):
        """回滚操作，第三参数须为 confirm。"""
        result = (
            await self._invoke(
                event,
                "gtnh.backup.rollback",
                "/api/v1/gtnh/backup/rollback",
                method="POST",
                params={"operation_id": operation_id},
            )
            if self._confirmed(confirm)
            else "确认参数无效，请使用 confirm"
        )
        yield event.plain_result(result)

    @redstinger.command("delete")
    async def delete(self, event: AstrMessageEvent, backup_id: str, confirm: str):
        """永久删除备份，第三参数须为 confirm。"""
        result = (
            await self._invoke(
                event,
                "gtnh.backup.delete",
                "/api/v1/gtnh/backup/delete",
                method="POST",
                params={"backup_id": backup_id},
            )
            if self._confirmed(confirm)
            else "确认参数无效，请使用 confirm"
        )
        yield event.plain_result(result)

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
