"""解析 rs 指令，只允许固定的后端操作。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    capability: str
    path: str
    method: str = "GET"
    argument: str = ""


COMMANDS = {
    "rcon list": Command("gtnh.players", "rcon/list"),
    "rcon whitelist list": Command("gtnh.whitelist.read", "rcon/whitelist"),
    "rcon whitelist add": Command(
        "gtnh.whitelist.write", "rcon/whitelist/add", "POST", "player_name"
    ),
    "rcon whitelist remove": Command(
        "gtnh.whitelist.write", "rcon/whitelist/remove", "POST", "player_name"
    ),
    "control status": Command("gtnh.status", "control/status"),
    "control start": Command("gtnh.control.start", "control/start", "POST"),
    "control stop": Command("gtnh.control.stop", "control/stop", "POST"),
    "control restart": Command("gtnh.control.restart", "control/restart", "POST"),
    "backup list": Command("gtnh.backup.read", "backup/list"),
    "backup inspect": Command("gtnh.backup.read", "backup/inspect", argument="id"),
    "backup history": Command(
        "gtnh.backup.read", "backup/history", argument="operation_id"
    ),
    "backup start": Command("gtnh.backup.start", "rcon/backup/start", "POST"),
    "backup restore": Command(
        "gtnh.backup.restore", "backup/restore", "POST", "backup_id"
    ),
    "backup rollback": Command(
        "gtnh.backup.rollback", "backup/rollback", "POST", "operation_id"
    ),
    "backup delete": Command(
        "gtnh.backup.delete", "backup/delete", "POST", "backup_id"
    ),
}


GROUPS = {
    "rcon": "查询在线玩家，管理白名单",
    "control": "查询服务状态，启动、停止或重启服务",
    "backup": "管理备份、恢复存档和回滚任务",
}

# AstrBot 按首个单词匹配命令，只有命令部分使用下划线别名。
_COMMAND_NAMES = {*GROUPS, *COMMANDS, "rcon whitelist", "whitelist"}
_COMMAND_NAMES.update(
    name.removeprefix("rcon ") for name in COMMANDS if name.startswith("rcon ")
)
ALIASES = {"rs_help"} | {
    "rs_" + name.replace(" ", "_") + suffix
    for name in _COMMAND_NAMES
    for suffix in ("", "_help")
}

DESCRIPTIONS = {
    "rcon list": "查看在线玩家和人数",
    "rcon whitelist list": "查看白名单",
    "rcon whitelist add": "将玩家加入白名单",
    "rcon whitelist remove": "将玩家移出白名单",
    "control status": "查看服务状态",
    "control start": "启动服务",
    "control stop": "停止服务",
    "control restart": "重启服务",
    "backup list": "列出可用备份",
    "backup inspect": "查看备份或任务详情，默认查看最近任务",
    "backup history": "列出恢复和回滚历史，可按任务 ID 筛选",
    "backup start": "创建备份",
    "backup restore": "从指定备份恢复存档",
    "backup rollback": "回到指定任务执行前的存档",
    "backup delete": "永久删除指定备份",
}

ARGUMENTS = {
    "backup history": "[OPERATION_ID]",
    "backup inspect": "[TARGET]",
    "backup restore": "BACKUP_ID|FILENAME",
}


def usage(name: str) -> str:
    argument = ARGUMENTS.get(name, COMMANDS[name].argument.upper())
    return f"{name} {argument}".rstrip()


def _rows(entries: dict[str, str]) -> str:
    width = max(map(len, entries))
    return "\n".join(f"  {label:<{width}}  {text}" for label, text in entries.items())


def help_text(group: str = "") -> str:
    if not group:
        common = {
            "list": DESCRIPTIONS["rcon list"],
            "whitelist": DESCRIPTIONS["rcon whitelist list"],
            "control status": DESCRIPTIONS["control status"],
            "backup list": DESCRIPTIONS["backup list"],
            "help": "查看总帮助",
        }
        return (
            "Usage:  rs COMMAND [ARGS]\n\n"
            "管理 GTNH 服务。默认分组为 rcon。命令可用下划线连接，例如 rs_backup_list。\n\n"
            f"Common Commands:\n{_rows(common)}\n\n"
            f"Management Commands:\n{_rows(GROUPS)}\n\n"
            "使用 rs COMMAND help 查看用法，例如 rs backup help。"
        )
    title = "管理白名单" if group == "rcon whitelist" else GROUPS[group]
    entries = {
        usage(name).removeprefix(group + " "): DESCRIPTIONS[name]
        for name in COMMANDS
        if name.startswith(group + " ")
    }
    prefix = "whitelist" if group == "rcon whitelist" else group
    command = "[COMMAND]" if prefix == "whitelist" else "COMMAND"
    text = f"Usage:  rs {prefix} {command} [ARGS]\n\n{title}\n\nCommands:\n{_rows(entries)}"
    if group == "backup":
        text += (
            "\n\nTARGET 可填备份 ID、任务 ID、完整文件名或 latest。"
            "\nID 可使用至少 4 位的唯一前缀。"
        )
    if group.startswith("rcon"):
        text += "\n\nrs whitelist 等同于 rs rcon whitelist list。"
    return text


def command_help(name: str) -> str:
    text = f"Usage:  rs {usage(name)}\n\n{DESCRIPTIONS[name]}"
    example = {
        "backup inspect": "52073e69",
        "backup history": "a1b2c3d4",
        "backup restore": "2026-12-08-09-37-20.zip",
        "backup rollback": "a1b2c3d4",
        "backup delete": "52073e69",
        "rcon whitelist add": "Steve",
        "rcon whitelist remove": "Steve",
    }.get(name)
    if name == "backup inspect":
        text += "\nTARGET 可填备份 ID、任务 ID、完整文件名或 latest。"
    if example:
        text += f"\n\nExample:\n  rs {name} {example}"
    return text


def parse_command(message: str) -> str | tuple[Command, dict[str, str] | None]:
    parts = message.strip().removeprefix("/").split(maxsplit=1)
    if not parts or (parts[0] != "rs" and parts[0] not in ALIASES):
        return "未知命令，请输入 rs help。"
    parts[0] = parts[0].replace("_", " ")
    message = " ".join(parts)
    words = message.split()[1:]
    if not words or words == ["help"]:
        return help_text()
    if words[0] not in ("backup", "control", "rcon"):
        words.insert(0, "rcon")
    group = words.pop(0)
    if group == "rcon" and words[:1] == ["whitelist"]:
        group = "rcon whitelist"
        words.pop(0)
        if not words:
            words.append("list")
    if not words or words == ["help"]:
        return help_text(group)
    name = f"{group} {words.pop(0)}"
    command = COMMANDS.get(name)
    if not command:
        return "未知命令。\n" + help_text(group)
    if words == ["help"]:
        return command_help(name)
    if name == "backup inspect" and (
        not words or (len(words) == 1 and words[0].lower() == "latest")
    ):
        return command, None
    if name == "backup history" and not words:
        return command, None
    if (
        name in ("backup restore", "backup inspect")
        and words
        and words[-1].lower().endswith(".zip")
    ):
        return command, {"filename": message.strip().split(maxsplit=3)[3]}
    if command.argument and len(words) == 1:
        return command, {command.argument: words[0]}
    if command.argument or words:
        return command_help(name)
    return command, None
