import json
import unittest
from pathlib import Path

from commands import COMMANDS, SNAPSHOT_STATUS
from notifications import LABELS
from protocol import GTNHAdminError, parse_response
from templates import command_reply, event_reply, render


class TemplateTests(unittest.TestCase):
    def test_schema_covers_commands_and_notifications(self):
        cfg = json.loads(
            (Path(__file__).parents[1] / "_conf_schema.json").read_text(encoding="utf8")
        )
        commands = {
            c.path.replace("/", "_") for c in [*COMMANDS.values(), SNAPSHOT_STATUS]
        }
        topics = {name.removeprefix("gtnh.").replace(".", "_") for name in LABELS}
        for key, expected in [
            ("command_templates", commands),
            ("event_templates", topics),
        ]:
            items = cfg[key]["items"]
            self.assertTrue(expected <= set(items))
            for item in items.values():
                if key == "command_templates":
                    self.assertEqual(
                        (item["type"], item["default"]), ("template_list", [])
                    )
                    fields = item["templates"]["reply"]["items"]
                    self.assertEqual(fields["code"]["default"], 0)
                    item = fields["template"]
                self.assertEqual((item["type"], item["default"]), ("text", ""))
                self.assertTrue(item["hint"])

    def test_code_json_escape_and_no_second_expansion(self):
        data = {"ready": False, "error": None, "name": "*X*|{code}\nA"}
        template = "{{ok}} {code} {data.ready} {data.error} {data.name}\n{default}"
        reply = command_reply(
            {"test": [{"code": 0, "template": template}]},
            "test",
            {"code": 0, "data": data},
            "**OK**",
        )
        self.assertEqual(reply, "{ok} 0 false 无 \\*X\\*\\|{code} A\n**OK**")
        with self.assertRaises(GTNHAdminError) as cm:
            parse_response(409, {"code": 1103, "message": "冲突"})
        self.assertIsNone(cm.exception.payload)

    def test_fallback_without_evaluation(self):
        for bad in (
            "{data.__class__}",
            "{data.get()}",
            "{data[0]}",
            "{x[99]}",
            "{data}",
            "{message!r}",
            "{message:10000}",
            "{",
            "}",
            "{foo}",
        ):
            with self.subTest(bad=bad), self.assertLogs("templates"):
                self.assertEqual(
                    render({"t": bad}, "t", "fallback", {"data": {}, "x": []}),
                    "fallback",
                )
        self.assertEqual(render({"t": "  "}, "t", "fallback", {}), "fallback")

    def test_event_overrides_and_special_state_fallback(self):
        evt = {
            "id": 2,
            "type": "gtnh.snapshot.created",
            "resource_id": "01234567-abcd",
            "created_at": "2026-12-08 19:37:20",
            "payload": {"size": 10**9, "display_name": "world", "source": "auto"},
        }
        templates = {
            "snapshot_created": "{event_id} {short_id} {display_name} {payload.source} {size_gb} {created_at}"
        }
        self.assertEqual(
            event_reply(templates, evt, "ok"),
            "2 01234567 world auto 1.0000 2026-12-09 03:37:20",
        )
        evt["payload"]["late"] = True
        self.assertEqual(event_reply(templates, evt, "补充确认"), "补充确认")
        templates["snapshot_late"] = "补登 {source_name}"
        self.assertEqual(event_reply(templates, evt, "ok"), "补登 自动备份")
