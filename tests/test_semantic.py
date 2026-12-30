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
        self.plugin._request = AsyncMock(
            return_value={"code": 0, "message": "ok", "data": {}}
        )

    async def call(self, tool, **kwargs):
        return await self.handlers["gtnh_admin_" + tool](
            self.plugin, self.event, **kwargs
        )

    async def test_command_templates_do_not_replace_tool_data(self):
        self.plugin.config["command_templates"] = {
            "rcon_list": [
                {
                    "code": 0,
                    "template": "**{data.online_count}/{data.max_players}**\n{data.players} · {data.players[0]}",
                }
            ],
        }
        self.plugin._request.return_value = {
            "code": 0,
            "message": "ok",
            "data": {"online_count": 2, "max_players": 10, "players": ["A", "B"]},
        }
        self.event.get_message_str = lambda: "/gtnhctl list"
        expected = "**2/10**\nA、B · A"
        self.assertEqual(await anext(self.plugin.gtnhctl(self.event)), expected)
        self.assertEqual(
            json.loads(await self.call("players"))["data"],
            self.plugin._request.return_value["data"],
        )
        self.plugin.config["access"]["rules"] = []
        self.assertIn("无权", await anext(self.plugin.gtnhctl(self.event)))

    async def test_empty_players_return_to_model_without_sending(self):
        self.event.plain_result = lambda _: self.fail("工具不能直接回复聊天")
        data = {"online_count": 0, "max_players": 20, "players": []}
        self.plugin._request.return_value = {
            "code": 0,
            "data": {**data, "password": "private", "path": "/app/private"},
        }
        result = json.loads(await self.call("players"))
        self.assertEqual(result["data"], data)
        self.assertEqual(result["outcome"], "success")

    async def test_tool_submission_and_failure(self):
        self.plugin._request.return_value = {
            "code": 0,
            "data": {"accepted": True, "operation_id": "abc", "state": "stopped"},
        }
        result = json.loads(await self.call("server_start"))
        self.assertEqual(result["outcome"], "submitted")
        self.assertEqual(result["data"]["state_before_submission"], "stopped")
        self.plugin._request.return_value["data"]["accepted"] = False
        self.assertEqual(
            json.loads(await self.call("server_start"))["outcome"], "not_submitted"
        )
        self.plugin._request.side_effect = self.module.GTNHAdminError(
            "维护中", {"code": 1103, "data": {"secret": "hidden"}}
        )
        result = json.loads(await self.call("server_start"))
        self.assertEqual(
            result,
            {"code": 1103, "outcome": "error", "message": "维护中", "data": None},
        )
        self.plugin._request.side_effect = TimeoutError
        result = json.loads(await self.call("server_start"))
        self.assertIsNone(result["code"])
        self.assertEqual(result["outcome"], "error")

    async def test_tool_logs_and_pagination(self):
        self.plugin._request.return_value = {
            "code": 0,
            "data": {"lines": ["rcon.password=private", "file /app/config.yaml"]},
        }
        logs = await self.call("logs")
        self.assertNotIn("private", logs)
        self.assertNotIn("/app", logs)
        self.plugin._request.return_value = {
            "code": 0,
            "data": {
                "snapshots": [
                    {"id": str(i), "status": "ready", "filename": "/private"}
                    for i in range(4)
                ]
            },
        }
        data = json.loads(await self.call("snapshots", lines=1, page=2, skip=1))["data"]
        self.assertEqual(
            data,
            {"count": 4, "offset": 2, "snapshots": [{"id": "2", "status": "ready"}]},
        )

    async def test_error_template_keeps_backend_error_separate(self):
        self.plugin.config["command_templates"] = {
            "server_start": [
                {"code": 0, "template": "成功"},
                {"code": 1103, "template": "[{code}] {message} {data.reason}"},
            ],
            "server_stop": [{"code": 1103, "template": "停止失败"}],
        }
        self.event.get_message_str = lambda: "/gtnhctl server start"
        for status, code, expected in [
            (200, 1103, "[1103] 维护中 busy"),
            (200, 1104, "维护中"),
            (409, 1103, "维护中"),
            (502, 1103, "维护中"),
            (302, 0, "维护中"),
            (200, False, "维护中"),
        ]:
            with self.assertRaises(self.module.GTNHAdminError) as err:
                self.module.parse_response(
                    status,
                    {"code": code, "message": "维护中", "data": {"reason": "busy"}},
                )
            self.plugin._request.side_effect = err.exception
            self.assertEqual(await anext(self.plugin.gtnhctl(self.event)), expected)
        self.plugin._request.side_effect = TimeoutError
        self.assertEqual(await anext(self.plugin.gtnhctl(self.event)), "服务请求超时")

    async def test_preflight_failure_does_not_send_delete(self):
        self.plugin.config["command_templates"] = {
            "snapshot_delete": [{"code": 1204, "template": "删除中止 {message}"}],
            "snapshot_list": [{"code": 1204, "template": "查询失败"}],
        }
        self.event.get_message_str = lambda: "/gtnhctl snapshot rm 01234567"
        with self.assertRaises(self.module.GTNHAdminError) as err:
            self.module.parse_response(
                200, {"code": 1204, "message": "存储不可用", "data": None}
            )
        self.plugin._request.side_effect = err.exception
        self.assertEqual(
            await anext(self.plugin.gtnhctl(self.event)), "删除中止 存储不可用"
        )
        self.plugin._request.assert_awaited_once_with("/api/v1/snapshot/list")

    async def test_snapshot_templates_respect_page_and_count(self):
        self.plugin.config["command_templates"] = {
            "snapshot_list": [
                {
                    "code": 0,
                    "template": "{page_count}/{data.count} {data.snapshots[0].display_name}\n{rows}",
                    "snapshot_row": "{index}. {short_id} {data.status} {size_gb}",
                }
            ],
            "snapshot_count": [{"code": 0, "template": "可用 {data.count}"}],
            "snapshot_inspect": [
                {
                    "code": 0,
                    "template": "{data.display_name} {data.tags} {source_name} {local_time}",
                }
            ],
            "snapshot_rename": [{"code": 0, "template": "更新 {data.display_name}"}],
        }
        rows = [
            {
                "id": f"{i:08x}-6597-44e7-9c4c-19a3d3953262",
                "display_name": f"row{i}",
                "filename": "test.zip",
                "size": 10**9,
                "tags": ["one", "two"],
                "created_at": "2026-12-08T19:37:20Z",
                "status": status,
                "source": "manual",
            }
            for i, status in enumerate(["ready", "creating", "failed"])
        ]
        self.plugin._request.return_value = {"code": 0, "data": {"snapshots": rows}}

        async def ask(args):
            self.event.get_message_str = lambda: "/gtnhctl snapshot " + args
            return await anext(self.plugin.gtnhctl(self.event))

        self.assertEqual(
            await ask("list -n 1 -p 2"), "1/3 row1\n2. 00000001 creating 1.0000"
        )
        self.assertEqual(await ask("count"), "可用 1")
        self.assertEqual(
            await ask("inspect 00000001"), "row1 one、two 手动备份 2026-12-09 03:37:20"
        )
        self.plugin._request.side_effect = [
            self.plugin._request.return_value,
            {"code": 0, "data": {"display_name": "new"}},
        ]
        self.assertEqual(await ask("rename 00000000 new"), "更新 new")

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
            self.assertIn("未开启", await handler(self.plugin, self.event, **kwargs))
            self.plugin.config["semantic"] = self.all
            self.event.get_sender_id = lambda: "43"
            self.assertIn("无权", await handler(self.plugin, self.event, **kwargs))
        self.plugin._request.assert_not_awaited()

    async def test_session_only_reports_current_origin_to_admin(self):
        for message in (
            "/gtnhctl session",
            "gtnhctl_session",
            "/gc session",
            "gc_session",
        ):
            self.event.get_message_str = lambda message=message: message
            self.event.is_admin = lambda: False
            self.assertIn(
                "仅 AstrBot 管理员", await anext(self.plugin.gtnhctl(self.event))
            )
            self.event.is_admin = lambda: True
            self.event.unified_msg_origin = "test:GroupMessage:42"
            self.assertEqual(
                await anext(self.plugin.gtnhctl(self.event)), "test:GroupMessage:42"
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
                return {"code": 0, "data": {"snapshots": [item]}}
            return {"code": 0, "data": {"state": "idle"}, "message": "ok"}

        self.plugin._request.side_effect = request
        for tool, command in self.module.TOOLS.items():
            handler = self.handlers[tool]
            values = {"name": "开荒", "player_name": "Steve", "snapshot_id": "5207"}
            args = {
                key: value
                for key, value in values.items()
                if key in inspect.signature(handler).parameters
            }
            result = await handler(self.plugin, self.event, **args)
            self.assertEqual(json.loads(result)["code"], 0)
            last = self.plugin._request.await_args
            path = command.path
            if path in ("snapshot/inspect", "snapshot/count"):
                path = "snapshot/list"
            if path == "snapshot/restore":
                self.assertEqual(last.kwargs["params"], {"target": "5207"})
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
        self.assertEqual(
            json.loads(await self.call("whitelist_add", player_name="Steve"))[
                "outcome"
            ],
            "success",
        )
        self.plugin._request.assert_awaited_once_with(
            "/api/v1/rcon/whitelist/add",
            method="POST",
            params={"player_name": "Steve"},
            body=None,
        )
        self.plugin.config["semantic"] = {}
        self.event.get_message_str = lambda: "/gtnhctl whitelist add Steve"
        self.assertEqual(await anext(self.plugin.gtnhctl(self.event)), "ok")
        self.event.get_message_str = lambda: "/gtnhctl whitelist remove Steve"
        self.assertIn("无权", await anext(self.plugin.gtnhctl(self.event)))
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
        self.event.get_message_str = lambda: "/gtnhctl snapshot inspect latest"
        self.assertIn("无权", await anext(self.plugin.gtnhctl(self.event)))
        self.assertIn("无权", await self.call("snapshot_status"))
        self.assertEqual(self.plugin._request.await_count, 2)
