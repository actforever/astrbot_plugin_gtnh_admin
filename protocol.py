"""解析 redstinger 的统一 HTTP 响应。"""

import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID


class RedstingerError(RuntimeError):
    """表示 redstinger 返回的业务错误或不可解析响应。"""


def parse_response(status: int, payload: Any, trace_id: str) -> dict[str, Any]:
    """把 HTTP 与业务码转换为成功响应或明确异常。"""
    if not isinstance(payload, dict):
        raise RedstingerError("redstinger 响应不是 JSON 对象")
    code = payload.get("code")
    if status >= 400 or code != 0:
        message = payload.get("message") or "redstinger 请求失败"
        raise RedstingerError(
            f"{message}（HTTP {status}，业务码 {code}，追踪 {trace_id}）"
        )
    return payload


_TASK_STATES = {
    "preparing": "正在准备",
    "extracting": "正在解压",
    "switching": "正在切换存档",
    "succeeded": "恢复成功",
    "rolling_back": "正在回滚",
    "rolled_back": "回滚成功",
    "stopping_service": "正在停止服务",
    "starting_service": "正在启动服务",
    "succeeded_start_failed": "恢复成功，但服务启动失败",
    "rolled_back_start_failed": "回滚成功，但服务启动失败",
    "failed": "任务失败",
    "recovery_required": "需要人工检查存档",
}


def _short_id(value: str, width: int = 8) -> str:
    return value.replace("-", "")[:width]


def _display_width(items, key):
    ids = [item[key].replace("-", "") for item in items if item.get(key)]
    for width in range(8, 32, 4):
        if len({value[:width] for value in ids}) == len(ids):
            return width
    return 32


def _task_reply(task: dict[str, Any], width: int = 8) -> str:
    if task["state"] == "idle":
        return "暂无恢复或回滚任务"
    state = _TASK_STATES.get(task["state"], "状态未知")
    rollback = "可回滚" if task["can_rollback"] else "不可回滚"
    error = f"（{task['error']}）" if task.get("error") else ""
    return f"任务 {_short_id(task['operation_id'], width)} {state}{error}，{rollback}"


def id_prefix(value: str) -> str:
    compact = value.replace("-", "").lower()
    if not re.fullmatch(r"[0-9a-f]{4,32}", compact):
        raise RedstingerError("请提供至少 4 位的十六进制 ID 前缀或完整 UUID")
    canonical = str(UUID(compact.ljust(32, "0")))
    if "-" in value and (
        value.endswith("-") or not canonical.startswith(value.lower())
    ):
        raise RedstingerError("ID 格式无效")
    return compact


def _matching_records(payload, key, value):
    collection = "operations" if key == "operation_id" else "snapshots"
    field = "operation_id" if key == "operation_id" else "id"
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get(collection), list):
        raise RedstingerError("列表格式异常")
    matches = []
    for item in data[collection]:
        try:
            uid = UUID(str(item[field]))
        except (KeyError, TypeError, ValueError) as exc:
            raise RedstingerError("列表中的 ID 无效") from exc
        if key == "filename":
            matched = item.get("filename") == value
        else:
            matched = uid.hex.startswith(value)
        if matched:
            matches.append(item)
    return matches


def resolve_record(payload, key, value, *, history=None):
    matches = _matching_records(payload, key, value)
    if history is not None:
        matches.extend(_matching_records(history, "operation_id", value))
    if not matches:
        raise RedstingerError("未找到匹配记录，请核对 ID 或文件名")
    if len(matches) != 1:
        raise RedstingerError("匹配到多条记录，请使用更长的 ID 或完整 UUID")
    return matches[0]


def inspect_task(task):
    if task["state"] == "idle":
        return _task_reply(task)
    action = "回滚" if task["action"] == "rollback" else "恢复"
    lines = [
        f"{action}任务 ID：{task['operation_id']}",
        f"创建时间：{task['created_at']}",
        f"状态：{_TASK_STATES.get(task['state'], '状态未知')}",
        f"可回滚：{'是' if task['can_rollback'] else '否'}",
    ]
    if task.get("backup_id"):
        lines.append(f"快照 ID：{task['backup_id']}")
    if task.get("source_operation_id"):
        lines.append(f"来源任务 ID：{task['source_operation_id']}")
    if task.get("error"):
        lines.append(f"错误：{task['error']}")
    return "\n".join(lines)


def inspect_backup(item):
    return (
        f"快照 ID：{item['id']}\n"
        f"文件名：{item['filename']}\n"
        f"显示名称：{item.get('display_name') or item['filename']}\n"
        f"创建时间（文件修改时间）：{item['created_at']}\n"
        f"大小：{item['size'] / 1_000_000_000:.4f} GB\n"
        f"状态：{item['status']}\n"
        f"描述：{item.get('description') or '无'}"
    )


def format_reply(payload: dict[str, Any]) -> str:
    """指令和 LLM 工具共用文字回复，只展示查询和后续操作需要的信息。"""
    message = str(payload.get("message") or "操作成功")
    data = payload.get("data")
    if not isinstance(data, dict):
        return message
    if "players" in data:
        names = "、".join(data["players"])
        suffix = f"：{names}" if names else ""
        if "max_players" in data:
            return f"在线玩家（{data['online_count']}/{data['max_players']}）{suffix}"
        return f"白名单（{data['count']} 人）{suffix}"
    if "whitelisted" in data and "changed" not in data:
        if data["whitelisted"]:
            return f"{data['player_name']} 已在白名单中"
        return f"{data['player_name']} 不在白名单中或已被移除"
    if "snapshots" in data:
        width = _display_width(data["snapshots"], "id")
        rows = []
        for item in data["snapshots"]:
            if item.get("status") != "ready":
                continue
            display_name = (
                item["display_name"].replace("\\", "\\\\").replace("|", "\\|")
            )
            display_name = " ".join(display_name.splitlines())
            created = datetime.fromisoformat(item["created_at"]).astimezone(
                timezone(timedelta(hours=8))
            )
            rows.append(
                f"| {_short_id(item['id'], width)} | {display_name} | "
                f"{item['size'] / 1_000_000_000:.4f} GB | {created:%Y-%m-%d %H:%M:%S} |"
            )
        if not rows:
            return "暂无可用快照"
        return "\n".join(
            [
                "| ID | 名称 | 文件大小 | 创建时间 |",
                "| --- | --- | ---: | --- |",
                *rows,
            ]
        )
    if "operations" in data:
        width = _display_width(data["operations"], "operation_id")
        return (
            "\n".join(_task_reply(task, width) for task in data["operations"])
            or "暂无恢复或回滚记录"
        )
    if "operation_id" in data:
        if "state" in data:
            return _task_reply(data)
        return f"{message}，任务 ID 为 {_short_id(data['operation_id'])}"
    return message
