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
