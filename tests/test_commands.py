import unittest

from commands import COMMANDS, parse_command
from policy import CAPABILITIES


class CommandTests(unittest.TestCase):
    def test_prefix_and_default_group(self):
        for prefix in ("rs", "redstinger"):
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

    def test_help_scope(self):
        overview = parse_command("rs help")
        self.assertEqual(
            {cmd.capability for cmd in COMMANDS.values()}, set(CAPABILITIES)
        )
        for name in COMMANDS:
            self.assertIn("rs " + name, overview)
        for group in ("backup", "control", "rcon", "rcon whitelist"):
            help_text = parse_command(f"rs {group} help")
            for name in COMMANDS:
                self.assertEqual(
                    "rs " + name in help_text, name.startswith(group + " ")
                )

    def test_write_routes(self):
        for text, path, capability, params in [
            ("control stop", "control/stop", "control.stop", None),
            ("control restart", "control/restart", "control.restart", None),
            ("control start", "control/start", "control.start", None),
            ("backup start", "rcon/backup/start", "backup.start", None),
            (
                "backup restore abc",
                "backup/restore",
                "backup.restore",
                {"backup_id": "abc"},
            ),
            (
                "backup delete abc",
                "backup/delete",
                "backup.delete",
                {"backup_id": "abc"},
            ),
            (
                "backup rollback xyz",
                "backup/rollback",
                "backup.rollback",
                {"operation_id": "xyz"},
            ),
            (
                "whitelist add Steve",
                "rcon/whitelist/add",
                "whitelist.write",
                {"player_name": "Steve"},
            ),
            (
                "rcon whitelist remove Alex",
                "rcon/whitelist/remove",
                "whitelist.write",
                {"player_name": "Alex"},
            ),
        ]:
            with self.subTest(text=text):
                cmd, query = parse_command("redstinger " + text)
                self.assertEqual(
                    (cmd.method, cmd.path, cmd.capability, query),
                    ("POST", path, "gtnh." + capability, params),
                )
                self.assertIsInstance(parse_command("rs " + text + " confirm"), str)

    def test_queries(self):
        for text in ("backup list", "backup history", "control status", "rcon list"):
            cmd, params = parse_command("rs " + text)
            self.assertEqual(
                (cmd.method, cmd.path, params), ("GET", text.replace(" ", "/"), None)
            )
        self.assertEqual(
            parse_command("rs backup status"), parse_command("rs backup status latest")
        )
        self.assertEqual(
            parse_command("rs backup status xyz")[1], {"operation_id": "xyz"}
        )

    def test_invalid_input_never_dispatches(self):
        for text in (
            "stop",
            "rcon stop",
            "backup delete",
            "control stop now",
            "whitelist add",
            "list extra",
            "backup restore a b",
            "backup status latest extra",
        ):
            self.assertIsInstance(parse_command("rs " + text), str)
