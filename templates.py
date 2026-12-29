"""全局消息模板，仅遍历传入的 JSON 字典和数组。"""

import logging
import re
from datetime import UTC, datetime, timedelta, timezone

log = logging.getLogger(__name__)
_TOKEN = re.compile(
    r"\{\{|\}\}|\{([a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*|\[[0-9]+\])*)\}|[{}]"
)
_SOURCES = {"auto": "自动备份", "manual": "手动备份", "checkpoint": "还原点"}


def _text(value):
    if value is None:
        return "无"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return "、".join(_text(v) for v in value) or "无"
    if isinstance(value, dict):
        raise TypeError
    text = " ".join(str(value).splitlines())
    return re.sub(r"([\\|*_\[\]<>~#\x60])", r"\\\1", text)


def render(templates, key, default, values, **formatted):
    template = templates.get(key)
    if not isinstance(template, str) or not template.strip():
        return default

    def replace(match):
        name = match[1]
        if not name:
            if len(match[0]) == 2:
                return match[0][0]
            raise ValueError
        if name == "default":
            return default
        if name in formatted:
            return formatted[name]
        value = values
        for part in name.replace("[", ".").replace("]", "").split("."):
            if isinstance(value, dict):
                value = value[part]
            elif isinstance(value, list) and part.isdecimal():
                value = value[int(part)]
            else:
                raise ValueError
        if name == "data.lines" and isinstance(value, list):
            return "\n".join(_text(line) for line in value) or "无"
        return _text(value)

    try:
        return _TOKEN.sub(replace, template).strip() or default
    except (KeyError, IndexError, ValueError, TypeError, OverflowError):
        log.warning("模板 %s 包含不可用的占位符，使用默认回复", key)
        return default


def fields(data, width=8):
    values = {}
    uid = data.get("id") or data.get("snapshot_id") or data.get("operation_id")
    if uid:
        values["short_id"] = uid.replace("-", "")[:width]
    if "source" in data:
        values["source_name"] = _SOURCES.get(data["source"], data["source"])
    if "size" in data:
        values["size_mb"] = f"{data['size'] / 1e6:.2f}"
        values["size_gb"] = f"{data['size'] / 1e9:.4f}"
    if data.get("created_at"):
        stamp = datetime.fromisoformat(data["created_at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        values["local_time"] = stamp.astimezone(timezone(timedelta(hours=8))).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    return values


def event_reply(templates, event, default):
    topic = event["type"]
    data = event["payload"]
    key = topic.removeprefix("gtnh.").replace(".", "_")
    if data.get("late"):
        key = "snapshot_late"
    elif data.get("state") in (
        "succeeded_start_failed",
        "succeeded_start_timeout",
        "recovery_required",
    ):
        key = data["state"]
    if not templates.get(key):
        return default
    uid = data.get("snapshot_id") or event["resource_id"]
    values = {
        **data,
        "id": uid,
        "event_id": event["id"],
        "event_type": topic,
        "created_at": event["created_at"],
        "resource_id": event["resource_id"],
        "payload": data,
    }
    values.update(fields(values))
    values["created_at"] = values["local_time"]
    return render(templates, key, default, values)


def command_rule(templates, key, code):
    rules = templates.get(key)
    if isinstance(rules, list):
        for rule in rules:
            if (
                isinstance(rule, dict)
                and type(rule.get("code")) is int
                and rule["code"] == code
            ):
                return rule
    return {}


def command_reply(templates, key, response, default):
    rule = command_rule(templates, key, response.get("code"))
    if not rule:
        return default
    data = response.get("data")
    values = {
        "code": response.get("code"),
        "message": response.get("message"),
        "data": data,
    }
    if isinstance(data, dict):
        values.update(fields(data))
    return render(rule, "template", default, values)
