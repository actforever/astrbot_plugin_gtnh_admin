"""redstinger 插件的独立权限策略。"""

from collections.abc import Iterable, Mapping
from typing import Any

CAPABILITIES = (
    "gtnh.status",
    "gtnh.players",
    "gtnh.whitelist.read",
    "gtnh.whitelist.write",
    "gtnh.control.start",
    "gtnh.control.stop",
    "gtnh.control.restart",
    "gtnh.snapshot.read",
    "gtnh.snapshot.create",
    "gtnh.snapshot.restore",
    "gtnh.snapshot.rename",
    "gtnh.snapshot.delete",
)


def allowed(
    mode: str,
    rules: Iterable[Mapping[str, Any]],
    user_id: str,
    capability: str,
) -> bool:
    """按名单模式判断用户能否使用单个能力。"""
    selected = {
        (
            "gtnh.snapshot.create"
            if item == "gtnh.backup.start"
            else item.replace("gtnh.backup.", "gtnh.snapshot.", 1)
        )
        for rule in rules
        if user_id in {str(value) for value in rule.get("user_ids", [])}
        for item in rule.get("capabilities", [])
        if isinstance(item, str)
    }
    if mode == "whitelist":
        return capability in selected
    if mode == "blacklist":
        if (
            capability == "gtnh.snapshot.restore"
            and "gtnh.snapshot.rollback" in selected
        ):
            return False
        return capability not in selected
    return False
