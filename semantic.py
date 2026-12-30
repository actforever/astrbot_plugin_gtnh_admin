"""仅返回模型回答当前问题所需的业务字段，不直接发送聊天消息。"""

import json
import re

from .protocol import snapshot_page

_SUMMARY = "id display_name created_at status size source"
_DETAIL = _SUMMARY + " kind tags description"
_CHANGE = "player_name whitelisted changed"
_SUBMISSION = "operation_id accepted in_progress state"
_FIELDS = {
    "rcon/list": "online_count max_players players",
    "rcon/whitelist": "count players",
    "rcon/whitelist/add": _CHANGE,
    "rcon/whitelist/remove": _CHANGE,
    "server/status": "state running ready checked_at",
    "server/start": _SUBMISSION,
    "server/stop": _SUBMISSION,
    "server/restart": _SUBMISSION,
    "server/cleanup": "removed",
    "snapshot/inspect": _DETAIL,
    "snapshot/metadata": _DETAIL,
    "snapshot/count": "count",
    "snapshot/status": "operation_id snapshot_id state step error restart_after created_at",
    "snapshot/create": "accepted id",
    "snapshot/restore": "operation_id accepted in_progress",
    "snapshot/delete": "",
}


def _clean(text):
    text = re.sub(
        r"(?i)\b(?:password|passwd|token|secret|authorization|api[_-]?key)\b[\"']?\s*[:=].*",
        "[已隐藏凭据]",
        text,
    )
    return re.sub(r"(?<!\w)(?:/|[A-Za-z]:\\)[^\s]+", "[已隐藏路径]", text)


def _pick(data, fields):
    return {key: data[key] for key in fields.split() if key in data}


def tool_error(message, code=None):
    return json.dumps(
        {"code": code, "outcome": "error", "message": _clean(message), "data": None},
        ensure_ascii=False,
    )


def tool_result(path, response, limit, offset):
    data = response.get("data") or {}
    outcome = "success"
    if path == "snapshot/list":
        rows, total, _ = snapshot_page(data, limit, offset)
        selected = {
            "count": total,
            "offset": offset,
            "snapshots": [_pick(row, _SUMMARY) for row in rows],
        }
    elif path == "server/logs":
        selected = {"lines": [_clean(line) for line in data.get("lines", [])]}
    else:
        selected = _pick(data, _FIELDS[path])
        if selected.get("error"):
            selected["error"] = _clean(selected["error"])
    if "accepted" in selected:
        outcome = "submitted" if selected["accepted"] else "not_submitted"
        if "state" in selected:
            selected["state_before_submission"] = selected.pop("state")
    return json.dumps(
        {
            "code": response["code"],
            "outcome": outcome,
            "message": _clean(response.get("message") or ""),
            "data": selected,
        },
        ensure_ascii=False,
    )
