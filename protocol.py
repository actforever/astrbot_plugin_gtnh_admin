"""解析 redstinger 的统一 HTTP 响应。"""

from typing import Any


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


def _task_reply(task: dict[str, Any]) -> str:
    if task["state"] == "idle":
        return "暂无恢复或回滚任务"
    state = _TASK_STATES.get(task["state"], "状态未知")
    rollback = "可回滚" if task["can_rollback"] else "不可回滚"
    error = f"（{task['error']}）" if task.get("error") else ""
    return f"任务 {task['operation_id']} {state}{error}，{rollback}"


def format_reply(payload: dict[str, Any]) -> str:
    """指令和 LLM 工具共用文字回复，只展示查询和后续操作需要的信息。"""
    message = str(payload.get("message") or "操作成功")
    data = payload.get("data")
    if not isinstance(data, dict):
        return message
    if "players" in data:
        names = "、".join(data["players"]) or "无"
        if "max_players" in data:
            return f"在线玩家（{data['online_count']}/{data['max_players']}）：{names}"
        return f"白名单（{data['count']} 人）：{names}"
    if "whitelisted" in data:
        if data["whitelisted"]:
            return f"{data['player_name']} 已在白名单中"
        return f"{data['player_name']} 不在白名单中或已被移除"
    if "backups" in data:
        states = {"ready": "可用", "pending": "待确认", "invalid": "无效"}
        return (
            "\n".join(
                f"{item['filename']}（{states.get(item['status'], '状态未知')}，"
                f"{item['size']} 字节），备份 ID 为 {item['id']}"
                for item in data["backups"]
            )
            or "暂无备份"
        )
    if "operations" in data:
        return "\n".join(map(_task_reply, data["operations"])) or "暂无恢复或回滚记录"
    if "operation_id" in data:
        if "state" in data:
            return _task_reply(data)
        return f"{message}，任务 ID 为 {data['operation_id']}"
    return message
