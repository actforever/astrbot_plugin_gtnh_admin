import unittest

from protocol import RedstingerError, format_reply, parse_response


class ProtocolTests(unittest.TestCase):
    def test_202_is_a_successful_submission(self):
        payload = {"code": 0, "message": "已提交", "data": {"accepted": True}}

        self.assertIs(parse_response(202, payload, "trace"), payload)

    def test_business_error_includes_trace_id(self):
        with self.assertRaisesRegex(RedstingerError, "结果未知.*1007.*trace"):
            parse_response(
                502,
                {"code": 1007, "message": "写入结果未知", "data": None},
                "trace",
            )

    def test_non_object_payload_is_rejected(self):
        with self.assertRaisesRegex(RedstingerError, "JSON 对象"):
            parse_response(200, [], "trace")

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
            format_reply({"data": {"players": [], "count": 0}}), "白名单（0 人）：无"
        )

    def test_backup_replies_keep_action_ids(self):
        item = {"filename": "a.zip", "size": 12, "status": "ready", "id": "abc"}
        self.assertEqual(
            format_reply({"data": {"backups": [item]}}),
            "a.zip（可用，12 字节），备份 ID 为 abc",
        )
        task = {"operation_id": "xyz", "state": "succeeded", "can_rollback": True}
        self.assertEqual(format_reply({"data": task}), "任务 xyz 恢复成功，可回滚")
        self.assertEqual(
            format_reply({"data": {"operations": [task]}}), format_reply({"data": task})
        )


if __name__ == "__main__":
    unittest.main()
