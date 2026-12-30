import unittest

from commands import ALIASES, COMMANDS, SNAPSHOT_STATUS, parse_command
from policy import CAPABILITIES


class CommandTests(unittest.TestCase):
    def test_prefix_and_default_group(self):
        for prefix in ("gtnhctl", "/gtnhctl", "gc", "/gc"):
            for group in ("", "rcon "):
                self.assertEqual(
                    parse_command(f"{prefix} {group}list"),
                    (COMMANDS["rcon list"], None),
                )
                for suffix in ("", " list"):
                    self.assertEqual(
                        parse_command(f"{prefix} {group}whitelist{suffix}"),
                        (COMMANDS["rcon whitelist list"], None),
                    )

    def test_bare_command_returns_overview(self):
        for message in ("/gtnhctl", "gtnhctl", "gc", "/gc"):
            self.assertEqual(parse_command(message), parse_command("/gtnhctl help"))

    def test_short_prefix(self):
        self.assertIn("gc", ALIASES)
        for alias in ALIASES:
            self.assertFalse(alias.startswith("ga_"))
            if alias.startswith("gtnhctl_"):
                short = alias.replace("gtnhctl_", "gc_", 1)
                self.assertIn(short, ALIASES)
                self.assertEqual(parse_command("/" + short), parse_command("/" + alias))
        self.assertEqual(
            parse_command("/gc snapshot restore my_backup"),
            parse_command("/gtnhctl_snapshot_restore my_backup"),
        )

    def test_underscore_aliases(self):
        self.assertEqual(parse_command("/gtnhctl_help"), parse_command("/gtnhctl help"))
        for name in (
            *COMMANDS,
            "rcon",
            "server",
            "snapshot",
            "snapshot rm",
            "rcon whitelist",
            "whitelist",
            "list",
            "whitelist add",
            "whitelist remove",
            "whitelist list",
        ):
            alias = "gtnhctl_" + name.replace(" ", "_")
            self.assertIn(alias, ALIASES)
            self.assertIn(alias + "_help", ALIASES)
            self.assertEqual(
                parse_command(alias + "_help"),
                parse_command("gtnhctl " + name + " help"),
            )
            self.assertEqual(
                parse_command("/" + alias), parse_command("/gtnhctl " + name)
            )

    def test_only_command_tokens_are_expanded(self):
        for name, arg in (
            ("whitelist_add", "Steve_01"),
            ("snapshot_rename", "abcd World_1"),
            ("snapshot_inspect", "52073e69"),
            ("snapshot_remove", "abcd"),
        ):
            self.assertEqual(
                parse_command(f"/gtnhctl_{name} {arg}"),
                parse_command(f"gtnhctl {name.replace('_', ' ')} {arg}"),
            )
        for head in (
            "rs",
            "rs_server_stop",
            "gtnh-admin",
            "gtnh_admin_server_stop",
            "gtnhctl__server_stop",
            "gtnhctl_server_stop_now",
        ):
            self.assertNotIn(head, ALIASES)
            self.assertIsInstance(parse_command(f"/{head} server stop"), str)
        self.assertIsInstance(parse_command("/gtnhctl_server_stop now"), str)

    def test_unknown_commands_use_deepest_matched_help(self):
        for message, expected in (
            ("/gtnhctl status", "/gtnhctl help"),
            ("/gtnhctl control status", "/gtnhctl help"),
            ("/gtnhctl_control_start", "/gtnhctl help"),
            ("/gtnhctl unknown help", "/gtnhctl help"),
            ("/gtnhctl_status", "/gtnhctl help"),
            ("/gtnhctl server bogus", "/gtnhctl server help"),
            ("/gtnhctl snapshot status", "/gtnhctl snapshot help"),
            ("/gtnhctl_snapshot bogus", "/gtnhctl snapshot help"),
            ("/gtnhctl rcon status", "/gtnhctl rcon help"),
            ("/gtnhctl whitelist bogus", "/gtnhctl whitelist help"),
            ("/gtnhctl rcon whitelist bogus", "/gtnhctl rcon whitelist help"),
            ("/gtnhctl_rcon_whitelist bogus", "/gtnhctl rcon whitelist help"),
        ):
            with self.subTest(message=message):
                self.assertEqual(parse_command(message), parse_command(expected))
        self.assertEqual(
            parse_command("/gtnhctl rcon"), parse_command("/gtnhctl rcon help")
        )
        self.assertEqual(
            parse_command("/gtnhctl snapshot list -n"),
            parse_command("/gtnhctl snapshot list help"),
        )

    def test_help_scope(self):
        overview = parse_command("gtnhctl help")
        self.assertTrue(overview.startswith("命令用法："))
        for label in (
            "命令示例：",
            "命令列表：",
            "`gtnhctl COMMAND help`",
            "> 支持下划线命令书写风格，例如`gtnhctl_snapshot_list`",
        ):
            self.assertIn(label, overview)
        self.assertEqual(
            {cmd.capability for cmd in (*COMMANDS.values(), SNAPSHOT_STATUS)},
            set(CAPABILITIES),
        )
        for group in ("snapshot", "server", "rcon", "rcon whitelist"):
            help_text = parse_command(f"gtnhctl {group} help")
            self.assertIn("命令列表：", help_text)
            if group != "rcon whitelist":
                for form in (
                    f"gtnhctl {group}",
                    f"gtnhctl_{group}",
                    f"gtnhctl_{group}_help",
                ):
                    self.assertEqual(parse_command(form), help_text)
            for name in COMMANDS:
                if name.startswith(group + " "):
                    self.assertIn("- `gtnhctl " + name, help_text)
        self.assertNotIn("rollback", parse_command("gtnhctl server help"))
        self.assertNotIn("status", parse_command("gtnhctl snapshot help"))

    def test_command_usage(self):
        for name, argument in (
            ("snapshot restore", "SNAPSHOT_ID|NAME"),
            ("snapshot inspect", "[latest|SNAPSHOT_ID]"),
            ("rcon whitelist add", "PLAYER_NAME"),
        ):
            text = parse_command(f"gtnhctl {name} help")
            self.assertIn(f"- `gtnhctl {name} {argument}`", text)
            self.assertIn("命令示例：", text)
            self.assertEqual(text, parse_command(f"gtnhctl {name} one two"))
        self.assertEqual(
            parse_command("gtnhctl server stop help"),
            "命令用法：\n\n- `gtnhctl server stop`\n\n> 停止服务",
        )

    def test_batch_remove(self):
        help_text = parse_command("gtnhctl snapshot remove help")
        self.assertIn("SNAPSHOT_ID [SNAPSHOT_ID ...]", help_text)
        for cmd in (
            "gtnhctl snapshot rm",
            "gtnhctl snapshot remove",
            "/gtnhctl_snapshot_rm",
            "/gtnhctl_snapshot_remove",
        ):
            self.assertEqual(parse_command(cmd), help_text)
            self.assertEqual(
                parse_command(cmd + " abcd"),
                parse_command("gtnhctl snapshot remove abcd"),
            )
            self.assertEqual(
                parse_command(cmd + " abcd 1234 5678"),
                (
                    COMMANDS["snapshot remove"],
                    {"snapshot_id": ["abcd", "1234", "5678"]},
                ),
            )

    def test_write_routes(self):
        for text, path, capability, params in [
            ("server cleanup", "server/cleanup", "server.cleanup", None),
            ("server stop", "server/stop", "server.stop", None),
            ("server restart", "server/restart", "server.restart", None),
            ("server start", "server/start", "server.start", None),
            ("snapshot create", "snapshot/create", "snapshot.create", None),
            (
                "snapshot restore abc",
                "snapshot/restore",
                "snapshot.restore",
                {"target": "abc"},
            ),
            (
                "snapshot remove abc",
                "snapshot/delete",
                "snapshot.delete",
                {"snapshot_id": "abc"},
            ),
            (
                "whitelist add Steve",
                "rcon/whitelist/add",
                "whitelist.add",
                {"player_name": "Steve"},
            ),
            (
                "rcon whitelist remove Alex",
                "rcon/whitelist/remove",
                "whitelist.remove",
                {"player_name": "Alex"},
            ),
        ]:
            with self.subTest(text=text):
                cmd, query = parse_command("gtnhctl " + text)
                self.assertEqual(
                    (cmd.method, cmd.path, cmd.capability, query),
                    ("POST", path, "gtnh." + capability, params),
                )
                self.assertIsInstance(
                    parse_command("gtnhctl " + text + " confirm"), str
                )

    def test_create_snapshot_name(self):
        cmd = COMMANDS["snapshot create"]
        for text in ("/gtnhctl snapshot create -n", "/gtnhctl_snapshot_create --name"):
            self.assertEqual(
                parse_command(text + " 第一次 登月"),
                (cmd, {"display_name": "第一次 登月"}),
            )
            self.assertEqual(
                parse_command(text + " ../x"),
                (cmd, {"display_name": "../x"}),
            )
            self.assertEqual(
                parse_command(text + " " + "名" * 80),
                (cmd, {"display_name": "名" * 80}),
            )
        help_text = parse_command("gtnhctl snapshot create help")
        self.assertIn("--name", help_text)
        for args in (
            "name",
            "-n",
            "--name",
            "-n one --name two",
            "-n --name",
            "-n " + "x" * 81,
        ):
            self.assertEqual(
                parse_command("gtnhctl snapshot create " + args), help_text
            )

    def test_snapshot_metadata_options(self):
        options = '--tags "TAG1, TAG2" -n 开荒 纪念 --description "首次 登月"'
        fields = {
            "tags": ["TAG1", "TAG2"],
            "display_name": "开荒 纪念",
            "description": "首次 登月",
        }
        self.assertEqual(
            parse_command("/gtnhctl snapshot create " + options),
            (COMMANDS["snapshot create"], fields),
        )
        cmd = COMMANDS["snapshot update"]
        self.assertEqual(
            parse_command("/gtnhctl_snapshot_update abcd " + options),
            (cmd, {"snapshot_id": "abcd", **fields}),
        )
        self.assertEqual(
            parse_command('gtnhctl snapshot update abcd -d "" --tags ""'),
            (cmd, {"snapshot_id": "abcd", "description": "", "tags": []}),
        )
        self.assertEqual(
            parse_command("gtnhctl snapshot update abcd --name 新 名"),
            parse_command("gtnhctl snapshot rename abcd 新 名"),
        )
        help_text = parse_command("gtnhctl snapshot update help")
        for args in (
            "abcd",
            "abcd -d",
            "abcd --tags a,,b",
            "abcd --bad hi",
            "abcd -n A --name B",
            'abcd -d "broken',
            "abcd -d " + "a" * 501,
        ):
            self.assertEqual(
                parse_command("gtnhctl snapshot update " + args), help_text
            )

    def test_restore_name(self):
        for text, target in [
            ("gtnhctl snapshot restore my_backup", "my_backup"),
            ('/gtnhctl_snapshot_restore "第一  周目"', "第一  周目"),
            ("gtnhctl snapshot restore checkpoint-12345678", "checkpoint-12345678"),
        ]:
            self.assertEqual(
                parse_command(text), (COMMANDS["snapshot restore"], {"target": target})
            )
        for text in ['""', '"未闭合', "a b"]:
            self.assertEqual(
                parse_command("gtnhctl snapshot restore " + text),
                parse_command("gtnhctl snapshot restore help"),
            )

    def test_snapshot_filename_rejected(self):
        for name in ("inspect", "rm", "remove", "rename"):
            for filename in ("2026-12-08-09-37-20.zip", "World  1.ZIP"):
                self.assertIsInstance(
                    parse_command(f"/gtnhctl_snapshot_{name} {filename}"), str
                )
            self.assertNotIn("FILENAME", parse_command(f"gtnhctl snapshot {name} help"))

        self.assertIsInstance(parse_command("/gtnhctl_snapshot_rm abcd a.zip"), str)

    def test_snapshot_rename(self):
        self.assertEqual(
            parse_command("gtnhctl update abcd --name 开荒"),
            parse_command("gtnhctl snapshot rename abcd 开荒"),
        )
        _, params = parse_command("gtnhctl snapshot rename abcd World 1.zip")
        self.assertEqual(params["display_name"], "World 1.zip")
        self.assertIsInstance(parse_command("gtnhctl backup list"), str)
        self.assertNotIn("gtnhctl_backup_list", ALIASES)
        self.assertEqual(
            parse_command("/gtnhctl_snapshot_rename abcd World 1"),
            (
                COMMANDS["snapshot rename"],
                {"snapshot_id": "abcd", "display_name": "World 1"},
            ),
        )
        self.assertIn("SNAPSHOT_ID NAME", parse_command("gtnhctl snapshot rename abc"))

    def test_snapshot_identifiers(self):
        for text, key, value in (
            ("inspect", "snapshot_id", "52073e69"),
            ("remove", "snapshot_id", "abcd"),
            ("restore", "target", "abcd"),
        ):
            _cmd, params = parse_command(f"gtnhctl snapshot {text} {value}")
            self.assertEqual(params, {key: value})
        self.assertNotIn("gtnhctl snapshot status", parse_command("gtnhctl help"))
        self.assertIsInstance(parse_command("gtnhctl snapshot status"), str)

    def test_snapshot_count(self):
        cmd = COMMANDS["snapshot count"]
        for text in ("gtnhctl snapshot count", "/gtnhctl_snapshot_count"):
            self.assertEqual(parse_command(text), (cmd, None))
        self.assertIn("查询可用快照总数", parse_command("gtnhctl snapshot help"))

    def test_snapshot_list_aliases(self):
        for alias in ("gtnhctl snapshots", "gtnhctl snapshot ls"):
            token = alias.replace(" ", "_")
            self.assertIn(token, ALIASES)
            self.assertIn(token + "_help", ALIASES)
            for suffix in ("", " help", " remove abcd"):
                expected = parse_command("gtnhctl snapshot list" + suffix)
                self.assertEqual(parse_command(alias + suffix), expected)
                self.assertEqual(parse_command("/" + token + suffix), expected)
            self.assertEqual(
                parse_command("/" + token + "_help"),
                parse_command("gtnhctl snapshot list help"),
            )

    def test_server_logs(self):
        cmd = COMMANDS["server logs"]
        self.assertEqual(cmd.capability, "gtnh.server.logs")
        self.assertEqual(
            parse_command("/gtnhctl server logs"), (cmd, {"lines": "10", "skip": "0"})
        )
        for options in ("-n 5 -s 2 -p 2", "--page 2 --skip 2 --lines 5"):
            self.assertEqual(
                parse_command("/gtnhctl_server_logs " + options),
                (cmd, {"lines": "5", "skip": "7"}),
            )
        for options in (
            "-a",
            "-n 0",
            "-n 101",
            "-s -1",
            "-p 0",
            "-p 1001",
            "-s 1 --skip 2",
            "-s 9991",
        ):
            self.assertEqual(
                parse_command("gtnhctl server logs " + options),
                parse_command("gtnhctl server logs help"),
            )

    def test_list_options_and_help(self):
        cmd = COMMANDS["snapshot list"]
        usage = parse_command("gtnhctl snapshot list help")
        self.assertIn("最近 5 个快照", usage)
        for alias in (
            "gtnhctl snapshots",
            "gtnhctl snapshot ls",
            "gtnhctl snapshot rm",
        ):
            self.assertIn(f"`{alias}`", parse_command("gtnhctl snapshot help"))
        for name in (
            "gtnhctl snapshot list",
            "gtnhctl snapshots",
            "/gtnhctl_snapshot_ls",
            "/gtnhctl_snapshots",
        ):
            self.assertEqual(parse_command(name), (cmd, {"lines": "5"}))
            for flag in ("-n", "--lines"):
                self.assertEqual(
                    parse_command(f"{name} {flag} 3"), (cmd, {"lines": "3"})
                )
            for suffix in ("-s 2 -p 3 -n 4", "--page 3 --lines 4 --skip 2"):
                self.assertEqual(
                    parse_command(f"{name} {suffix}"),
                    (cmd, {"lines": "4", "skip": "2", "page": "3"}),
                )
            self.assertEqual(
                parse_command(f"{name} -p 2"), (cmd, {"lines": "5", "page": "2"})
            )
            self.assertEqual(
                parse_command(f"{name} -s 0"), (cmd, {"lines": "5", "skip": "0"})
            )
            for flag in ("-a", "--all"):
                self.assertEqual(parse_command(f"{name} {flag}"), (cmd, None))
            for invalid in (
                "-n",
                "-n 0",
                "--lines -1",
                "-n a",
                "-a -n 5",
                "-s -1",
                "--skip",
                "-p 0",
                "--page 1.5",
                "-p 2 --page 3",
                "--skip 1 -s 2",
                "-n 1 --lines 2",
                "-a -p 2",
                "-s 2 --all",
                "--all 3",
                "-x",
            ):
                self.assertEqual(parse_command(f"{name} {invalid}"), usage)

    def test_queries(self):
        for text in ("server status", "rcon list"):
            cmd, params = parse_command("gtnhctl " + text)
            self.assertEqual(
                (cmd.method, cmd.path, params), ("GET", text.replace(" ", "/"), None)
            )
        self.assertEqual(
            parse_command("gtnhctl snapshot inspect"), (SNAPSHOT_STATUS, None)
        )
        self.assertEqual(
            parse_command("gtnhctl snapshot inspect latest"),
            (SNAPSHOT_STATUS, None),
        )

    def test_invalid_input_never_dispatches(self):
        for text in (
            "stop",
            "rcon stop",
            "snapshot remove",
            "server stop now",
            "whitelist add",
            "list extra",
            "snapshot restore a b",
            "snapshot inspect latest extra",
        ):
            self.assertIsInstance(parse_command("gtnhctl " + text), str)
