import unittest

from policy import allowed


class PolicyTests(unittest.TestCase):
    def test_whitelist_defaults_to_deny(self):
        rules = [{"user_ids": ["1"], "capabilities": ["gtnh.status"]}]

        self.assertTrue(allowed("whitelist", rules, "1", "gtnh.status"))
        self.assertFalse(allowed("whitelist", rules, "2", "gtnh.status"))
        self.assertFalse(allowed("whitelist", rules, "1", "gtnh.players"))

    def test_blacklist_defaults_to_allow(self):
        rules = [{"user_ids": ["1"], "capabilities": ["gtnh.snapshot.delete"]}]

        self.assertFalse(allowed("blacklist", rules, "1", "gtnh.snapshot.delete"))
        self.assertTrue(allowed("blacklist", rules, "1", "gtnh.status"))
        self.assertTrue(allowed("blacklist", rules, "2", "gtnh.snapshot.delete"))

    def test_same_user_rules_are_merged(self):
        rules = [
            {"user_ids": ["1"], "capabilities": ["gtnh.status"]},
            {"user_ids": ["1"], "capabilities": ["gtnh.players"]},
        ]

        self.assertTrue(allowed("whitelist", rules, "1", "gtnh.status"))
        self.assertTrue(allowed("whitelist", rules, "1", "gtnh.players"))


if __name__ == "__main__":
    unittest.main()


def test_legacy_denial():
    rules = [{"user_ids": ["1"], "capabilities": ["gtnh.backup.rollback"]}]
    assert not allowed("blacklist", rules, "1", "gtnh.snapshot.restore")


def test_legacy_snapshot_permissions():
    rules = [
        {"user_ids": ["1"], "capabilities": ["gtnh.backup.start", "gtnh.backup.delete"]}
    ]
    assert allowed("whitelist", rules, "1", "gtnh.snapshot.create")
    assert not allowed("blacklist", rules, "1", "gtnh.snapshot.delete")
