"""redstinger 插件的独立权限策略。"""

from collections.abc import Iterable, Mapping
from typing import Any

CAPABILITY_GROUPS = {
    "control": (
        "gtnh.status",
        "gtnh.control.start",
        "gtnh.control.stop",
        "gtnh.control.restart",
    ),
    "rcon": ("gtnh.players", "gtnh.whitelist.read", "gtnh.whitelist.write"),
    "snapshot": (
        "gtnh.snapshot.read",
        "gtnh.snapshot.create",
        "gtnh.snapshot.restore",
        "gtnh.snapshot.rename",
        "gtnh.snapshot.delete",
    ),
}
CAPABILITIES = tuple(item for group in CAPABILITY_GROUPS.values() for item in group)


def _selected(rule, mode):
    selected = {
        "gtnh.snapshot.create"
        if item == "gtnh.backup.start"
        else item.replace("gtnh.backup.", "gtnh.snapshot.", 1)
        for key in (*CAPABILITY_GROUPS, "capabilities")
        for item in rule.get(key, [])
        if isinstance(item, str)
    }
    if mode == "blacklist" and "gtnh.snapshot.rollback" in selected:
        selected.add("gtnh.snapshot.restore")
    return selected


def migrate_access(access):
    """将旧的平铺能力列表移到三个复选框组，避免取消勾选后仍受旧值影响。"""
    changed = False
    for rule in access.get("rules", []):
        if "capabilities" not in rule:
            continue
        selected = _selected(rule, access.get("mode", "whitelist"))
        for key, options in CAPABILITY_GROUPS.items():
            rule[key] = [item for item in options if item in selected]
        del rule["capabilities"]
        changed = True
    return changed


def allowed(
    mode: str,
    rules: Iterable[Mapping[str, Any]],
    user_id: str,
    capability: str,
) -> bool:
    """按名单模式判断用户能否使用单个能力。"""
    matched = any(
        capability in _selected(rule, mode)
        for rule in rules
        if user_id in {str(value) for value in rule.get("user_ids", [])}
    )
    if mode == "whitelist":
        return matched
    if mode == "blacklist":
        return not matched
    return False
