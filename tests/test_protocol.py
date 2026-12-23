import unittest

from protocol import (
    RedstingerError,
    format_reply,
    id_prefix,
    inspect_snapshot,
    inspect_task,
    parse_response,
    resolve_delete_ids,
    resolve_record,
)


class ProtocolTests(unittest.TestCase):
    def test_batch_delete_targets(self):
        ids = [
            prefix + "-6597-44e7-9c4c-19a3d3953262"
            for prefix in ("52073e69", "52073e70", "a6cc7c8c")
        ]
        rows = [{"id": uid, "status": "ready"} for uid in ids]
        listing = {"data": {"snapshots": rows}}
        self.assertEqual(
            resolve_delete_ids(listing, ["52073e69", "52073e70", "a6cc"]), ids
        )
        rows[1]["status"] = "missing"
        for other in ("a6cc7c8c", "5207", "ffff", "52073e70"):
            with self.assertRaises(RedstingerError):
                resolve_delete_ids(listing, ["a6cc", other])

    def test_202_is_a_successful_submission(self):
        payload = {"code": 0, "message": "已提交", "data": {"accepted": True}}

        self.assertIs(parse_response(202, payload), payload)

    def test_business_error_only_returns_message(self):
        for status, code in ((409, 1103), (502, 1007), (200, 1007)):
            with self.assertRaises(RedstingerError) as error:
                parse_response(
                    status, {"code": code, "message": "存档维护中", "data": None}
                )
            self.assertEqual(str(error.exception), "存档维护中")

    def test_non_object_payload_is_rejected(self):
        with self.assertRaisesRegex(RedstingerError, "JSON 对象"):
            parse_response(200, [])

    def test_log_fences_and_empty_page(self):
        self.assertEqual(
            format_reply({"data": {"lines": ["a", "  b"]}}), "```txt\na\n  b\n```"
        )
        self.assertEqual(
            format_reply({"data": {"lines": ["```"]}}), "````txt\n```\n````"
        )
        self.assertEqual(
            format_reply({"message": "超出查询范围", "data": {"lines": []}}),
            "超出查询范围",
        )

    def test_status_only_shows_message(self):
        data = {
            "state": "stopped",
            "ready": False,
            "running": False,
            "checked_at": "now",
        }
        self.assertEqual(
            format_reply({"message": "服务已经停止", "data": data}), "服务已经停止"
        )

    def test_player_queries_keep_names_and_counts(self):
        data = {"players": ["Steve"], "online_count": 1, "max_players": 20}
        self.assertEqual(format_reply({"data": data}), "在线玩家（1/20）：Steve")
        self.assertEqual(
            format_reply({"data": {"players": [], "count": 0}}), "白名单（0 人）"
        )

        self.assertEqual(
            format_reply(
                {"data": {"players": [], "online_count": 0, "max_players": 20}}
            ),
            "在线玩家（0/20）",
        )
        self.assertEqual(
            format_reply({"data": {"players": ["Steve"], "count": 1}}),
            "白名单（1 人）：Steve",
        )

    def test_whitelist_change_uses_backend_confirmation(self):
        for member, changed, message in (
            (True, True, "已将 Steve 加入白名单"),
            (True, False, "Steve 已在白名单中，无需重复添加"),
            (False, True, "已将 Steve 移出白名单"),
            (False, False, "Steve 不在白名单中，无需移除"),
        ):
            data = {
                "player_name": "Steve",
                "changed": changed,
                "whitelisted": member,
                "response": "raw",
            }
            self.assertEqual(format_reply({"message": message, "data": data}), message)
        self.assertEqual(
            format_reply(
                {"message": "ok", "data": {"player_name": "Steve", "whitelisted": True}}
            ),
            "Steve 已在白名单中",
        )

    def test_inspect_by_id_displays_filename(self):
        uid = "52073e69-6597-44e7-9c4c-19a3d3953262"
        item = {
            "id": uid,
            "filename": "a.zip",
            "size": 7815719,
            "created_at": "2026-12-08T09:37:20Z",
            "status": "ready",
        }
        data = {"data": {"snapshots": [item]}}
        for value in ("5207", "52073E69", "52073e69-65", uid, uid.replace("-", "")):
            self.assertEqual(resolve_record(data, id_prefix(value)), item)
        details = inspect_snapshot(resolve_record(data, "5207"))
        self.assertIn("| 创建时间 | 2026-12-08 17:37:20 |", details)
        self.assertIn("| 标签 | 无 |", details)
        self.assertIn("| 描述 | 无 |", details)
        self.assertEqual(
            inspect_snapshot(
                dict(
                    item,
                    display_name="开荒",
                    tags=["A", "B"],
                    description="第一天",
                    source="manual",
                )
            ),
            "### 开荒\n\n"
            "| 属性 | 内容 |\n"
            "| --- | --- |\n"
            "| 创建时间 | 2026-12-08 17:37:20 |\n"
            "| 大小 | 0.0078 GB |\n"
            "| 状态 | `ready` |\n"
            "| 来源 | `manual` |\n"
            "| 标签 | `A` `B` |\n"
            "| 描述 | 第一天 |\n"
            "| 文件名 | a.zip |\n\n"
            f"**快照 ID**\n\n`{uid}`",
        )
        escaped = inspect_snapshot(
            dict(
                item,
                display_name="开荒\n第一天",
                tags=["`x`", "A|B"],
                description="a|b\n第二行",
            )
        )
        self.assertEqual(len(escaped.splitlines()), 15)
        self.assertTrue(escaped.startswith("### 开荒 第一天\n"))
        self.assertIn(r"| 标签 | `` `x` `` `A\|B` |", escaped)
        self.assertIn(r"| 描述 | a\|b 第二行 |", escaped)
        for value in ("", "a.zip", "abc", "5207-", "52-07", "xyz1", uid + "0"):
            with self.assertRaises(RedstingerError):
                id_prefix(value)
        for rows in (
            [],
            [item, item],
            [dict(item, id="62073e69-6597-44e7-9c4c-19a3d3953262")],
            [dict(item, id=None)],
            None,
        ):
            with self.assertRaises(RedstingerError):
                resolve_record({"data": {"snapshots": rows}}, "5207")

    def test_directory_snapshot_has_no_zip_filename(self):
        details = inspect_snapshot(
            {
                "id": "abc",
                "kind": "directory",
                "filename": "before-abc",
                "display_name": "恢复前的进度",
                "created_at": "2026-12-18",
                "size": 100,
                "status": "ready",
            }
        )
        self.assertIn("| 来源 | `checkpoint` |", details)
        self.assertIn("恢复前的进度", details)
        self.assertIn("| 文件名 | before-abc |", details)

    def test_inspect_restore_status(self):
        snapshot = {"id": "52073e69-6597-44e7-9c4c-19a3d3953262"}
        task = {
            "operation_id": "52074e69-6597-44e7-9c4c-19a3d3953262",
            "snapshot_id": snapshot["id"],
            "state": "failed",
            "created_at": "2026-12-08",
            "error": "恢复失败",
        }
        result = inspect_task(task)
        self.assertNotIn("回滚", result)
        self.assertIn("目标快照 ID", result)
        for field in (
            task["operation_id"],
            snapshot["id"],
            "2026-12-08",
            "恢复失败",
        ):
            self.assertIn(field, result)
        self.assertEqual(inspect_task({"state": "idle"}), "暂无恢复任务")

    def test_collision_and_task_ids(self):
        uid = "52073e69-6597-44e7-9c4c-19a3d3953262"
        other = uid.replace("6597", "1234")
        rows = [
            {
                "id": x,
                "state": "succeeded",
                "display_name": "测试快照",
                "created_at": "2026-12-08T09:37:20Z",
                "size": 12,
                "status": "ready",
            }
            for x in (uid, other)
        ]
        data = {"data": {"snapshots": rows}}
        with self.assertRaises(RedstingerError):
            resolve_record(data, "52073e69")
        self.assertEqual(resolve_record(data, "52073e696597"), rows[0])
        output = format_reply(data)
        self.assertIn("52073e696597", output)
        self.assertNotIn(uid, output)
        self.assertIn("52073e691234", output)
        self.assertEqual(
            format_reply({"message": "已提交", "data": {"operation_id": uid}}),
            "已提交，任务 ID 为 52073e69",
        )

    def test_list_limits_only_ready_rows_and_keeps_global_id_width(self):
        items = [
            {
                "id": f"12345678{i:024x}",
                "status": "ready",
                "display_name": f"row-{i}",
                "size": 1,
                "created_at": "2026-12-08T19:37:20Z",
            }
            for i in range(12)
        ]
        data = {"data": {"snapshots": [{"status": "pending"}, *items]}}
        output = format_reply(data, snapshot_limit=10)
        self.assertEqual(len(output.splitlines()), 12)
        last = format_reply(data, snapshot_limit=5, snapshot_offset=10)
        self.assertEqual(len(last.splitlines()), 4)
        self.assertIn(items[10]["id"], last)
        self.assertIn("row-11", last)
        self.assertNotIn("row-9", last)
        self.assertEqual(
            format_reply(data, snapshot_limit=5, snapshot_offset=12),
            "超出查询范围",
        )
        self.assertIn("row-9", output)
        self.assertNotIn("row-10", output)
        self.assertIn("row-11", format_reply(data))
        self.assertIn(items[0]["id"], format_reply(data, snapshot_limit=1))

    def test_snapshot_count_only_includes_ready(self):
        items = [{"status": "pending"}, {"status": "invalid"}]
        data = {"data": {"snapshots": items, "count": 2}}
        self.assertEqual(format_reply(data, snapshot_count=True), "共 0 个可用快照")
        items.append({"status": "ready"})
        self.assertEqual(format_reply(data, snapshot_count=True), "共 1 个可用快照")

    def test_snapshot_replies_keep_action_ids(self):
        item = {
            "filename": "hidden.zip",
            "display_name": "a|b\n存档",
            "created_at": "2026-12-08T19:37:20.123456+00:00",
            "size": 7815719,
            "status": "ready",
            "id": "abc",
        }
        hidden = [{"status": "pending"}, {"status": "invalid"}]
        self.assertEqual(format_reply({"data": {"snapshots": hidden}}), "暂无可用快照")
        self.assertEqual(
            format_reply({"data": {"snapshots": [item, *hidden]}}),
            "| ID | 名称 | 创建时间 | 文件大小 |\n| --- | --- | --- | ---: |\n"
            "| abc | a\\|b 存档 | 2026-12-09 03:37:20 | 0.0078 GB |",
        )
        task = {"operation_id": "xyz", "state": "succeeded"}
        self.assertEqual(format_reply({"data": task}), "任务 xyz 恢复成功")


if __name__ == "__main__":
    unittest.main()
