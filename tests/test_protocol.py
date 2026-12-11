import unittest

from protocol import RedstingerError, parse_response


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


if __name__ == "__main__":
    unittest.main()
