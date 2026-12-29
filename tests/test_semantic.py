"""用轻量 AstrBot 事件和 HTTP 替身验证双层校验，不访问游戏服。"""

import inspect
import json
import re
import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from policy import CAPABILITIES, CAPABILITY_GROUPS

ROOT = Path(__file__).parents[1]


def load_plugin():
    registered = {}

    def register(name):
        def decorate(fn):
            registered[name] = fn
            return fn

        return decorate

    def noop(*args, **kwargs):
        return lambda fn: fn

    filters = SimpleNamespace(llm_tool=register, command=noop, on_llm_request=noop)
    package = ModuleType("test_plugin")
    package.__path__ = [str(ROOT)]
    with patch.dict(
        sys.modules,
        {
            "test_plugin": package,
            "aiohttp": SimpleNamespace(ClientError=OSError),
            "astrbot.api": SimpleNamespace(AstrBotConfig=dict),
            "astrbot.api.event": SimpleNamespace(
                AstrMessageEvent=object, filter=filters
            ),
            "astrbot.api.star": SimpleNamespace(Context=object, Star=object),
            "astrbot.api.provider": SimpleNamespace(ProviderRequest=object),
        },
    ):
        module = import_module("test_plugin.main")
    return module, registered


class ToolSet:
    def __init__(self, names):
        self.tools = list(names)

    def remove_tool(self, name):
        self.tools.remove(name)


class SemanticTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.module, self.handlers = load_plugin()
        self.plugin = object.__new__(self.module.GTNHAdminPlugin)
        self.all = {key: list(values) for key, values in CAPABILITY_GROUPS.items()}
        self.rule = {"user_ids": ["42"], **self.all}
        self.plugin.config = {
            "access": {"mode": "whitelist", "rules": [self.rule]},
            "semantic": self.all,
        }
        self.event = SimpleNamespace(get_sender_id=lambda: "42", plain_result=str)
        self.plugin._request = AsyncMock(return_value={"message": "ok", "data": {}})

    async def call(self, tool, **kwargs):
        return await anext(
            self.handlers["gtnh_admin_" + tool](self.plugin, self.event, **kwargs)
        )

    async def test_all_tools_enforce_both_gates(self):
        self.assertEqual(set(self.handlers), set(self.module.TOOLS))
        self.assertCountEqual(
            [cmd.capability for cmd in self.module.TOOLS.values()], CAPABILITIES
        )
        for handler in self.handlers.values():
            args = set(inspect.signature(handler).parameters) - {"self", "event"}
            self.assertEqual(
                args, set(re.findall(r"(\w+)\((?:number|string)\):", handler.__doc__))
            )
            kwargs = {
                key: val
                for key, val in {
                    "snapshot_id": "abcd",
                    "player_name": "Steve",
                    "name": "存档",
                }.items()
                if key in args
            }
            self.plugin.config["semantic"] = {}
            self.event.get_sender_id = lambda: "42"
            self.assertIn(
                "未开启", await anext(handler(self.plugin, self.event, **kwargs))
            )
            self.plugin.config["semantic"] = self.all
            self.event.get_sender_id = lambda: "43"
            self.assertIn(
                "无权", await anext(handler(self.plugin, self.event, **kwargs))
            )
        self.plugin._request.assert_not_awaited()

    async def test_session_only_reports_current_origin_to_admin(self):
        for message in ("/ga session", "ga_session"):
            self.event.get_message_str = lambda message=message: message
            self.event.is_admin = lambda: False
            self.assertIn("仅 AstrBot 管理员", await anext(self.plugin.ga(self.event)))
            self.event.is_admin = lambda: True
            self.event.unified_msg_origin = "test:GroupMessage:42"
            self.assertEqual(
                await anext(self.plugin.ga(self.event)), "test:GroupMessage:42"
            )
        self.plugin._request.assert_not_awaited()

    async def test_authorized_operations_reach_expected_routes(self):
        uid = "52073e69-6597-44e7-9c4c-19a3d3953262"
        item = {
            "id": uid,
            "filename": "a.zip",
            "display_name": "a",
            "size": 1,
            "status": "ready",
            "created_at": "2026-12-22T07:53:14Z",
        }

        async def request(path, **kwargs):
            if path.endswith("/snapshot/list"):
                return {"data": {"snapshots": [item]}}
            return {"data": {"state": "idle"}, "message": "ok"}

        self.plugin._request.side_effect = request
        for tool, command in self.module.TOOLS.items():
            handler = self.handlers[tool]
            values = {"name": "开荒", "player_name": "Steve", "snapshot_id": "5207"}
            args = {
                key: value
                for key, value in values.items()
                if key in inspect.signature(handler).parameters
            }
            await anext(handler(self.plugin, self.event, **args))
            last = self.plugin._request.await_args
            path = command.path
            if path in ("snapshot/inspect", "snapshot/count"):
                path = "snapshot/list"
            self.assertEqual(last.args[0], "/api/v1/" + path)
            self.assertEqual(last.kwargs.get("method", "GET"), command.method)
            self.plugin._request.reset_mock()

    async def test_visibility_is_per_request(self):
        settings = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf8"))
        self.plugin.config["semantic"] = {
            k: v["default"] for k, v in settings["semantic"]["items"].items()
        }
        base = ToolSet([*self.handlers, "other"])
        req = SimpleNamespace(func_tool=base)
        await self.plugin.filter_tools(self.event, req)
        self.assertCountEqual(
            req.func_tool.tools,
            [
                "other",
                "gtnh_admin_status",
                "gtnh_admin_players",
                "gtnh_admin_whitelist",
                "gtnh_admin_snapshots",
                "gtnh_admin_snapshot_count",
                "gtnh_admin_snapshot_inspect",
                "gtnh_admin_snapshot_status",
            ],
        )
        req.func_tool = base
        self.event.get_sender_id = lambda: "43"
        await self.plugin.filter_tools(self.event, req)
        self.assertEqual(req.func_tool.tools, ["other"])
        self.assertEqual(len(base.tools), 19)

    async def test_explicit_and_semantic_calls_share_user_gate(self):
        self.plugin.config["semantic"] = {
            "rcon": ["gtnh.whitelist.add", "gtnh.whitelist.remove"]
        }
        self.rule["rcon"] = ["gtnh.whitelist.add"]
        self.assertIn("无权", await self.call("whitelist_remove", player_name="Alex"))
        self.assertIn(
            "无效", await self.call("whitelist_add", player_name="Steve", user_id="42")
        )
        self.plugin._request.assert_not_awaited()
        self.assertEqual(await self.call("whitelist_add", player_name="Steve"), "ok")
        self.plugin._request.assert_awaited_once_with(
            "/api/v1/rcon/whitelist/add",
            method="POST",
            params={"player_name": "Steve"},
            body=None,
        )
        self.plugin.config["semantic"] = {}
        self.event.get_message_str = lambda: "/ga whitelist add Steve"
        self.assertEqual(await anext(self.plugin.ga(self.event)), "ok")
        self.event.get_message_str = lambda: "/ga whitelist remove Steve"
        self.assertIn("无权", await anext(self.plugin.ga(self.event)))
        self.assertEqual(self.plugin._request.await_count, 2)

    async def test_arguments_and_status_isolation(self):
        self.assertIn("无效", await self.call("logs", lines=101))
        self.assertIn("无效", await self.call("snapshot_update", snapshot_id="abcd"))
        self.plugin._request.assert_not_awaited()
        await self.call("logs", lines=5, page=2, skip=2)
        self.assertEqual(
            self.plugin._request.await_args.kwargs["params"],
            {"lines": "5", "skip": "7"},
        )
        await self.call(
            "snapshot_create", name="开荒", tags="A,B", description="第一天"
        )
        self.assertEqual(
            self.plugin._request.await_args.kwargs["body"],
            {"display_name": "开荒", "tags": ["A", "B"], "description": "第一天"},
        )
        self.rule["snapshot"] = ["gtnh.snapshot.inspect"]
        self.event.get_message_str = lambda: "/ga snapshot inspect latest"
        self.assertIn("无权", await anext(self.plugin.ga(self.event)))
        self.assertIn("无权", await self.call("snapshot_status"))
        self.assertEqual(self.plugin._request.await_count, 2)
