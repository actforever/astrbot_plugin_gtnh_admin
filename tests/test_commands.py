import unittest

from commands import ALIASES, COMMANDS, SNAPSHOT_STATUS, parse_command
from policy import CAPABILITIES


class CommandTests(unittest.TestCase):
    def test_prefix_and_default_group(self):
        for prefix in ("rs", "/rs"):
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

    def test_bare_rs_returns_overview(self):
        for message in ("/rs", "rs"):
            self.assertEqual(parse_command(message), parse_command("/rs help"))

    def test_underscore_aliases(self):
        self.assertEqual(parse_command("/rs_help"), parse_command("/rs help"))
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
            alias = "rs_" + name.replace(" ", "_")
            self.assertIn(alias, ALIASES)
            self.assertIn(alias + "_help", ALIASES)
            self.assertEqual(
                parse_command(alias + "_help"), parse_command("rs " + name + " help")
            )
            self.assertEqual(parse_command("/" + alias), parse_command("/rs " + name))

    def test_only_command_tokens_are_expanded(self):
        for name, arg in (
            ("whitelist_add", "Steve_01"),
            ("snapshot_rename", "abcd World_1"),
            ("snapshot_inspect", "52073e69"),
            ("snapshot_remove", "abcd"),
        ):
            self.assertEqual(
                parse_command(f"/rs_{name} {arg}"),
                parse_command(f"rs {name.replace('_', ' ')} {arg}"),
            )
        for head in (
            "redstinger",
            "redstinger_server_stop",
            "rs__server_stop",
            "rs_server_stop_now",
        ):
            self.assertNotIn(head, ALIASES)
            self.assertIsInstance(parse_command(f"/{head} server stop"), str)
        self.assertIsInstance(parse_command("/rs_server_stop now"), str)

    def test_unknown_commands_use_deepest_matched_help(self):
        for message, expected in (
            ("/rs status", "/rs help"),
            ("/rs control status", "/rs help"),
            ("/rs_control_start", "/rs help"),
            ("/rs unknown help", "/rs help"),
            ("/rs_status", "/rs help"),
            ("/rs server bogus", "/rs server help"),
            ("/rs snapshot status", "/rs snapshot help"),
            ("/rs_snapshot bogus", "/rs snapshot help"),
            ("/rs rcon status", "/rs rcon help"),
            ("/rs whitelist bogus", "/rs whitelist help"),
            ("/rs rcon whitelist bogus", "/rs rcon whitelist help"),
            ("/rs_rcon_whitelist bogus", "/rs rcon whitelist help"),
        ):
            with self.subTest(message=message):
                self.assertEqual(parse_command(message), parse_command(expected))
        self.assertEqual(parse_command("/rs rcon"), parse_command("/rs rcon help"))
        self.assertEqual(
            parse_command("/rs snapshot list -n"),
            parse_command("/rs snapshot list help"),
        )

    def test_help_scope(self):
        overview = parse_command("rs help")
        self.assertTrue(overview.startswith("命令用法："))
        for label in (
            "命令示例：",
            "命令列表：",
            "`rs COMMAND help`",
            "> 支持下划线命令书写风格，例如`rs_snapshot_list`",
        ):
            self.assertIn(label, overview)
        self.assertEqual(
            {cmd.capability for cmd in (*COMMANDS.values(), SNAPSHOT_STATUS)},
            set(CAPABILITIES),
        )
        for group in ("snapshot", "server", "rcon", "rcon whitelist"):
            help_text = parse_command(f"rs {group} help")
            self.assertIn("命令列表：", help_text)
            if group != "rcon whitelist":
                for form in (f"rs {group}", f"rs_{group}", f"rs_{group}_help"):
                    self.assertEqual(parse_command(form), help_text)
            for name in COMMANDS:
                if name.startswith(group + " "):
                    self.assertIn("- `rs " + name, help_text)
        self.assertNotIn("rollback", parse_command("rs server help"))
        self.assertNotIn("status", parse_command("rs snapshot help"))

    def test_command_usage(self):
        for name, argument in (
            ("snapshot restore", "SNAPSHOT_ID"),
            ("snapshot inspect", "[latest|SNAPSHOT_ID]"),
            ("rcon whitelist add", "PLAYER_NAME"),
        ):
            text = parse_command(f"rs {name} help")
            self.assertIn(f"- `rs {name} {argument}`", text)
            self.assertIn("命令示例：", text)
            self.assertEqual(text, parse_command(f"rs {name} one two"))
        self.assertEqual(
            parse_command("rs server stop help"),
            "命令用法：\n\n- `rs server stop`\n\n> 停止服务",
        )

    def test_batch_remove(self):
        help_text = parse_command("rs snapshot remove help")
        self.assertIn("SNAPSHOT_ID [SNAPSHOT_ID ...]", help_text)
        for cmd in (
            "rs snapshot rm",
            "rs snapshot remove",
            "/rs_snapshot_rm",
            "/rs_snapshot_remove",
        ):
            self.assertEqual(parse_command(cmd), help_text)
            self.assertEqual(
                parse_command(cmd + " abcd"), parse_command("rs snapshot remove abcd")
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
                {"snapshot_id": "abc"},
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
                cmd, query = parse_command("rs " + text)
                self.assertEqual(
                    (cmd.method, cmd.path, cmd.capability, query),
                    ("POST", path, "gtnh." + capability, params),
                )
                self.assertIsInstance(parse_command("rs " + text + " confirm"), str)

    def test_create_snapshot_name(self):
        cmd = COMMANDS["snapshot create"]
        for text in ("/rs snapshot create -n", "/rs_snapshot_create --name"):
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
        help_text = parse_command("rs snapshot create help")
        self.assertIn("--name", help_text)
        for args in (
            "name",
            "-n",
            "--name",
            "-n one --name two",
            "-n --name",
            "-n " + "x" * 81,
        ):
            self.assertEqual(parse_command("rs snapshot create " + args), help_text)

    def test_snapshot_metadata_options(self):
        options = '--tags "TAG1, TAG2" -n 开荒 纪念 --description "首次 登月"'
        fields = {
            "tags": ["TAG1", "TAG2"],
            "display_name": "开荒 纪念",
            "description": "首次 登月",
        }
        self.assertEqual(
            parse_command("/rs snapshot create " + options),
            (COMMANDS["snapshot create"], fields),
        )
        cmd = COMMANDS["snapshot update"]
        self.assertEqual(
            parse_command("/rs_snapshot_update abcd " + options),
            (cmd, {"snapshot_id": "abcd", **fields}),
        )
        self.assertEqual(
            parse_command('rs snapshot update abcd -d "" --tags ""'),
            (cmd, {"snapshot_id": "abcd", "description": "", "tags": []}),
        )
        self.assertEqual(
            parse_command("rs snapshot update abcd --name 新 名"),
            parse_command("rs snapshot rename abcd 新 名"),
        )
        help_text = parse_command("rs snapshot update help")
        for args in (
            "abcd",
            "abcd -d",
            "abcd --tags a,,b",
            "abcd --bad hi",
            "abcd -n A --name B",
            'abcd -d "broken',
            "abcd -d " + "a" * 501,
        ):
            self.assertEqual(parse_command("rs snapshot update " + args), help_text)

    def test_snapshot_filename_rejected(self):
        for name in ("restore", "inspect", "rm", "remove", "rename"):
            for filename in ("2026-12-08-09-37-20.zip", "World  1.ZIP"):
                self.assertIsInstance(
                    parse_command(f"/rs_snapshot_{name} {filename}"), str
                )
            self.assertNotIn("FILENAME", parse_command(f"rs snapshot {name} help"))

        self.assertIsInstance(parse_command("/rs_snapshot_rm abcd a.zip"), str)

    def test_snapshot_rename(self):
        self.assertEqual(
            parse_command("rs update abcd --name 开荒"),
            parse_command("rs snapshot rename abcd 开荒"),
        )
        _, params = parse_command("rs snapshot rename abcd World 1.zip")
        self.assertEqual(params["display_name"], "World 1.zip")
        self.assertIsInstance(parse_command("rs backup list"), str)
        self.assertNotIn("rs_backup_list", ALIASES)
        self.assertEqual(
            parse_command("/rs_snapshot_rename abcd World 1"),
            (
                COMMANDS["snapshot rename"],
                {"snapshot_id": "abcd", "display_name": "World 1"},
            ),
        )
        self.assertIn("SNAPSHOT_ID NAME", parse_command("rs snapshot rename abc"))

    def test_snapshot_identifiers(self):
        for text, key, value in (
            ("inspect", "snapshot_id", "52073e69"),
            ("remove", "snapshot_id", "abcd"),
            ("restore", "snapshot_id", "abcd"),
        ):
            _cmd, params = parse_command(f"rs snapshot {text} {value}")
            self.assertEqual(params, {key: value})
        self.assertNotIn("rs snapshot status", parse_command("rs help"))
        self.assertIsInstance(parse_command("rs snapshot status"), str)

    def test_snapshot_count(self):
        cmd = COMMANDS["snapshot count"]
        for text in ("rs snapshot count", "/rs_snapshot_count"):
            self.assertEqual(parse_command(text), (cmd, None))
        self.assertIn("查询可用快照总数", parse_command("rs snapshot help"))

    def test_snapshot_list_aliases(self):
        for alias in ("rs snapshots", "rs snapshot ls"):
            token = alias.replace(" ", "_")
            self.assertIn(token, ALIASES)
            self.assertIn(token + "_help", ALIASES)
            for suffix in ("", " help", " remove abcd"):
                expected = parse_command("rs snapshot list" + suffix)
                self.assertEqual(parse_command(alias + suffix), expected)
                self.assertEqual(parse_command("/" + token + suffix), expected)
            self.assertEqual(
                parse_command("/" + token + "_help"),
                parse_command("rs snapshot list help"),
            )

    def test_server_logs(self):
        cmd = COMMANDS["server logs"]
        self.assertEqual(cmd.capability, "gtnh.server.logs")
        self.assertEqual(
            parse_command("/rs server logs"), (cmd, {"lines": "10", "skip": "0"})
        )
        for options in ("-n 5 -s 2 -p 2", "--page 2 --skip 2 --lines 5"):
            self.assertEqual(
                parse_command("/rs_server_logs " + options),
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
                parse_command("rs server logs " + options),
                parse_command("rs server logs help"),
            )

    def test_list_options_and_help(self):
        cmd = COMMANDS["snapshot list"]
        usage = parse_command("rs snapshot list help")
        self.assertIn("最近 5 个可用快照", usage)
        for alias in ("rs snapshots", "rs snapshot ls", "rs snapshot rm"):
            self.assertIn(f"`{alias}`", parse_command("rs snapshot help"))
        for name in (
            "rs snapshot list",
            "rs snapshots",
            "/rs_snapshot_ls",
            "/rs_snapshots",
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
            cmd, params = parse_command("rs " + text)
            self.assertEqual(
                (cmd.method, cmd.path, params), ("GET", text.replace(" ", "/"), None)
            )
        self.assertEqual(parse_command("rs snapshot inspect"), (SNAPSHOT_STATUS, None))
        self.assertEqual(
            parse_command("rs snapshot inspect latest"),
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
            self.assertIsInstance(parse_command("rs " + text), str)
