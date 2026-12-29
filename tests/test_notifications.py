import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from notifications import LABELS, Notifications

TOPIC = "gtnh.snapshot.created"


def event(i, topic=TOPIC, **payload):
    return {
        "id": i,
        "type": topic,
        "payload": payload,
        "resource_id": "task",
        "created_at": datetime.now(UTC).isoformat(),
    }


class NotificationTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.plugin = SimpleNamespace(
            config={
                "base_url": "http://test",
                "notifications": {
                    "rules": [{"targets": ["one", "two", "one"], "events": [TOPIC]}]
                },
            },
            _request=AsyncMock(),
            get_kv_data=AsyncMock(return_value=None),
            put_kv_data=AsyncMock(),
            send_notification=AsyncMock(return_value=True),
        )
        self.n = Notifications(self.plugin)
        self.page([], 500)

    def page(self, rows, latest, stream="a"):
        self.plugin._request.return_value = {
            "data": {
                "stream_id": stream,
                "latest": latest,
                "next_cursor": latest,
                "events": rows,
                "reset": False,
            }
        }

    async def test_skip_initial_duplicate_delivery_retry_and_reload(self):
        async def send():
            return {"data": {"id": "task", "accepted": True}}

        await self.n.submit(SimpleNamespace(unified_msg_origin="one"), send)
        self.assertEqual(self.n.state["cursor"], 500)
        self.page([event(501, source="manual"), event(502, source="auto")], 502)
        await self.n.poll()
        self.assertEqual(len(self.n.state["queue"]), 2)
        self.plugin.send_notification.side_effect = [False, True, True]
        with self.assertLogs("notifications"):
            await self.n.deliver()
        self.assertEqual(len(self.n.state["queue"]), 1)
        saved = self.plugin.put_kv_data.await_args.args[1]
        self.plugin.get_kv_data.return_value = json.loads(json.dumps(saved))
        other = Notifications(self.plugin)
        await other.load()
        await other.deliver()
        self.assertEqual(self.plugin.send_notification.await_count, 2)
        other.state["queue"][0]["due"] = 0
        await other.deliver()
        self.assertEqual(self.plugin.send_notification.await_args.args[0], "one")
        self.assertFalse(other.state["queue"])

    async def test_shared_template_is_rendered_once_before_delivery(self):
        self.plugin.config["event_templates"] = {
            "snapshot_created": "{display_name} {event_id}"
        }
        await self.n.load()
        self.n.state["origins"]["task"] = ["one", 9999999999]
        self.page([event(501, source="manual", display_name="world")], 501)
        await self.n.poll()
        self.plugin.config["event_templates"]["snapshot_created"] = "changed"
        await self.n.deliver()
        self.assertEqual(
            [c.args for c in self.plugin.send_notification.await_args_list],
            [("one", "world 501"), ("two", "world 501")],
        )

    async def test_origin_failure_then_late_and_stream_reset(self):
        await self.n.load()
        self.n.state["origins"]["task"] = ["private", 9999999999]
        self.page(
            [
                event(501, "gtnh.snapshot.failed"),
                event(502, late=True, source="manual"),
            ],
            502,
        )
        await self.n.poll()
        await self.n.deliver()
        self.assertEqual(len(self.n.state["queue"]), 1)
        self.assertIn("补充确认", self.n.state["queue"][0]["text"])
        self.page([], 0, "recreated")
        with self.assertLogs("notifications"):
            await self.n.poll()
        self.assertFalse(self.n.state["queue"])
        self.assertFalse(self.n.state["origins"])

    async def test_server_and_restore_receipts(self):
        await self.n.load()
        self.n.state["origins"] = {
            "op": ["one", 9999999999],
            "task": ["two", 9999999999],
        }
        self.page(
            [
                event(501, "gtnh.server.started", operation_ids=["op"])
                | {"resource_id": "stamp"},
                event(
                    502, "gtnh.snapshot.restore_failed", state="succeeded_start_failed"
                ),
            ],
            502,
        )
        await self.n.poll()
        await self.n.deliver()
        self.assertFalse(self.n.state["origins"])
        self.assertEqual(self.plugin.send_notification.await_count, 2)
        self.assertIn("启动失败", self.plugin.send_notification.await_args.args[1])

    async def test_restore_late_start_receipt(self):
        await self.n.load()
        self.n.state["origins"] = {"task": ["one", 9999999999]}
        self.page(
            [
                event(
                    501, "gtnh.snapshot.restore_failed", state="succeeded_start_timeout"
                )
            ],
            501,
        )
        await self.n.poll()
        await self.n.deliver()
        self.assertIn(
            "等待服务就绪超时", self.plugin.send_notification.await_args.args[1]
        )
        self.page(
            [event(502, "gtnh.snapshot.restored", state="succeeded", late_start=1)], 502
        )
        await self.n.poll()
        await self.n.deliver()
        self.assertIn("服务已就绪", self.plugin.send_notification.await_args.args[1])
        self.assertFalse(self.n.state["origins"])

    def test_schema(self):
        cfg = json.loads(
            (Path(__file__).parents[1] / "_conf_schema.json").read_text(encoding="utf8")
        )
        settings = cfg["notifications"]["items"]
        self.assertFalse(settings["enabled"]["default"])
        rule = settings["rules"]["templates"]["subscription"]["items"]
        self.assertEqual(set(rule["events"]["options"]), set(LABELS))
