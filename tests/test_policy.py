import json
import unittest
from pathlib import Path

from policy import CAPABILITIES, CAPABILITY_GROUPS, allowed, migrate_access


class PolicyTests(unittest.TestCase):
    def test_whitelist_defaults_to_deny(self):
        rules = [{"user_ids": ["1"], "capabilities": ["gtnh.server.status"]}]

        self.assertTrue(allowed("whitelist", rules, "1", "gtnh.server.status"))
        self.assertFalse(allowed("whitelist", rules, "1", "gtnh.server.logs"))
        self.assertFalse(allowed("whitelist", rules, "2", "gtnh.server.status"))
        self.assertFalse(allowed("whitelist", rules, "1", "gtnh.players"))

    def test_blacklist_defaults_to_allow(self):
        rules = [{"user_ids": ["1"], "capabilities": ["gtnh.snapshot.delete"]}]

        self.assertFalse(allowed("blacklist", rules, "1", "gtnh.snapshot.delete"))
        self.assertTrue(allowed("blacklist", rules, "1", "gtnh.server.status"))
        self.assertTrue(allowed("blacklist", rules, "2", "gtnh.snapshot.delete"))

    def test_same_user_rules_are_merged(self):
        rules = [
            {"user_ids": ["1"], "capabilities": ["gtnh.server.status"]},
            {"user_ids": ["1"], "capabilities": ["gtnh.players"]},
        ]

        self.assertTrue(allowed("whitelist", rules, "1", "gtnh.server.status"))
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


def test_cleanup_is_independent_of_stop():
    rules = [{"user_ids": ["1"], "server": ["gtnh.server.stop"]}]
    assert not allowed("whitelist", rules, "1", "gtnh.server.cleanup")
    rules[0]["server"].append("gtnh.server.cleanup")
    assert allowed("whitelist", rules, "1", "gtnh.server.cleanup")
    assert not allowed("blacklist", rules, "1", "gtnh.server.cleanup")


def test_checkbox_groups():
    schema = json.loads(
        (Path(__file__).parents[1] / "_conf_schema.json").read_text(encoding="utf-8")
    )
    items = schema["access"]["items"]["rules"]["templates"]["user_access"]["items"]
    semantic = schema["semantic"]["items"]
    for key in CAPABILITY_GROUPS:
        for prop in ("options", "labels", "render_type"):
            assert semantic[key][prop] == items[key][prop]
    assert "capabilities" not in items
    assert len(CAPABILITIES) == len(set(CAPABILITIES)) == 18
    for key, options in CAPABILITY_GROUPS.items():
        assert items[key]["render_type"] == "checkbox"
        assert tuple(items[key]["options"]) == options
        assert len(items[key]["labels"]) == len(options)
        assert items[key]["default"] == []
    assert (
        items["server"]["labels"][items["server"]["options"].index("gtnh.server.logs")]
        == "查询服务日志"
    )
    assert items["snapshot"]["labels"] == [
        "查询快照列表",
        "查询快照详情",
        "查询可用快照数量",
        "查询恢复任务状态",
        "创建快照",
        "恢复快照",
        "修改快照名称、标签和描述",
        "删除快照",
    ]


def test_migrate_permissions_preserves_each_decision():
    for mode in ("whitelist", "blacklist"):
        for old in (
            *CAPABILITIES,
            "gtnh.backup.start",
            "gtnh.backup.rollback",
            "gtnh.backup.delete",
        ):
            rule = {"user_ids": ["1"], "label": "owner", "capabilities": [old]}
            rules = [rule, {"user_ids": ["1"], "rcon": ["gtnh.players"]}]
            access = {"rules": rules, "mode": mode}
            before = [allowed(mode, rules, "1", key) for key in CAPABILITIES]
            assert migrate_access(access)
            assert not migrate_access(access)
            assert rule["label"] == "owner" and rule["user_ids"] == ["1"]
            assert "capabilities" not in rule
            assert before == [allowed(mode, rules, "1", key) for key in CAPABILITIES]


def test_grouped_rules_can_revoke_old_selections():
    rule = {
        "user_ids": ["1"],
        "capabilities": ["gtnh.server.status", "gtnh.snapshot.delete"],
        "snapshot": ["gtnh.snapshot.read"],
    }
    rules = [rule]
    migrate_access({"rules": rules})
    assert rule["server"] == ["gtnh.server.status"]
    assert rule["snapshot"] == [
        *CAPABILITY_GROUPS["snapshot"][:4],
        "gtnh.snapshot.delete",
    ]
    rule["snapshot"].remove("gtnh.snapshot.delete")
    assert not allowed("whitelist", rules, "1", "gtnh.snapshot.delete")
    assert allowed("whitelist", rules, "1", "gtnh.snapshot.list")


def test_server_permissions_migrate_without_changing_access():
    for mode in ("whitelist", "blacklist"):
        for group in ("control", "capabilities"):
            rule = {"user_ids": ["1"], group: ["gtnh.status", "gtnh.control.stop"]}
            access = {"mode": mode, "rules": [rule]}
            for migrated in (False, True):
                if migrated:
                    assert migrate_access(access)
                    assert group not in rule
                    assert rule["server"] == ["gtnh.server.status", "gtnh.server.stop"]
                    assert not migrate_access(access)
                for action in ("status", "start", "stop", "restart"):
                    selected = action in ("status", "stop")
                    assert allowed(mode, [rule], "1", f"gtnh.server.{action}") == (
                        selected if mode == "whitelist" else not selected
                    )


def test_already_grouped_permissions_split_and_can_be_revoked_individually():
    for mode in ("whitelist", "blacklist"):
        rule = {
            "user_ids": ["1"],
            "rcon": ["gtnh.whitelist.write"],
            "snapshot": ["gtnh.snapshot.read", "gtnh.snapshot.rename"],
        }
        access = {"rules": [rule], "mode": mode}
        assert migrate_access(access)
        assert not migrate_access(access)
        assert rule["rcon"] == ["gtnh.whitelist.add", "gtnh.whitelist.remove"]
        assert rule["snapshot"] == [
            *CAPABILITY_GROUPS["snapshot"][:4],
            "gtnh.snapshot.update",
        ]
        rule["rcon"].remove("gtnh.whitelist.remove")
        rule["snapshot"].remove("gtnh.snapshot.inspect")
        for capability in CAPABILITIES:
            selected = capability in rule["rcon"] + rule["snapshot"]
            assert allowed(mode, [rule], "1", capability) == (
                selected if mode == "whitelist" else not selected
            )
        assert not allowed(mode, [rule], "1", "gtnh.unknown")
