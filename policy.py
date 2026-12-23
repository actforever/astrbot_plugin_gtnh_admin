"""redstinger 插件的独立权限策略。"""

from collections.abc import Iterable, Mapping
from typing import Any

CAPABILITY_GROUPS = {
    "server": (
        "gtnh.server.status",
        "gtnh.server.logs",
        "gtnh.server.start",
        "gtnh.server.stop",
        "gtnh.server.restart",
        "gtnh.server.cleanup",
    ),
    "rcon": (
        "gtnh.players",
        "gtnh.whitelist.read",
        "gtnh.whitelist.add",
        "gtnh.whitelist.remove",
    ),
    "snapshot": (
        "gtnh.snapshot.list",
        "gtnh.snapshot.inspect",
        "gtnh.snapshot.count",
        "gtnh.snapshot.status",
        "gtnh.snapshot.create",
        "gtnh.snapshot.restore",
        "gtnh.snapshot.update",
        "gtnh.snapshot.delete",
    ),
}
CAPABILITIES = tuple(item for group in CAPABILITY_GROUPS.values() for item in group)


_SPLIT = {
    "gtnh.whitelist.write": ("gtnh.whitelist.add", "gtnh.whitelist.remove"),
    "gtnh.snapshot.read": (
        "gtnh.snapshot.list",
        "gtnh.snapshot.inspect",
        "gtnh.snapshot.count",
        "gtnh.snapshot.status",
    ),
    "gtnh.snapshot.rename": ("gtnh.snapshot.update",),
}


def semantic_enabled(config, capability):
    """语义触发只认可对应分组中显式勾选的单项能力。"""
    if not isinstance(config, Mapping):
        return False
    for key, options in CAPABILITY_GROUPS.items():
        if capability in options:
            enabled = config.get(key)
            return isinstance(enabled, list) and capability in enabled
    return False


def _migrate_capability(item):
    if item == "gtnh.status":
        return "gtnh.server.status"
    if item == "gtnh.backup.start":
        return "gtnh.snapshot.create"
    return item.replace("gtnh.control.", "gtnh.server.", 1).replace(
        "gtnh.backup.", "gtnh.snapshot.", 1
    )


def _selected(rule, mode):
    selected = {
        _migrate_capability(item)
        for key in (*CAPABILITY_GROUPS, "control", "capabilities")
        for item in rule.get(key, [])
        if isinstance(item, str)
    }
    if mode == "blacklist" and "gtnh.snapshot.rollback" in selected:
        selected.add("gtnh.snapshot.restore")
    return {key for item in selected for key in _SPLIT.get(item, (item,))}


def migrate_access(access):
    """迁移旧权限组和能力列表，避免取消勾选后仍受旧值影响。"""
    changed = False
    for rule in access.get("rules", []):
        selected = _selected(rule, access.get("mode", "whitelist"))
        for key, options in CAPABILITY_GROUPS.items():
            values = [item for item in options if item in selected]
            if values != rule.get(key, []):
                rule[key] = values
                changed = True
        if "control" not in rule and "capabilities" not in rule:
            continue
        rule.pop("capabilities", None)
        rule.pop("control", None)
        changed = True
    return changed


def allowed(
    mode: str,
    rules: Iterable[Mapping[str, Any]],
    user_id: str,
    capability: str,
) -> bool:
    """按名单模式判断用户能否使用单个能力。"""
    if capability not in CAPABILITIES or not user_id:
        return False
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
