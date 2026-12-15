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


def usage(name: str) -> str:
    command = COMMANDS[name]
    line = f"rs {name}"
    if name == "backup history":
        line += " [operation_id]"
    elif name == "backup inspect":
        line += " [latest|BACKUP_ID|OPERATION_ID|FILENAME]"
    elif name == "backup restore":
        line += " <FILENAME|BACKUP_ID>"
    elif command.argument:
        line += f" <{command.argument}>"
    return line


def help_text(group: str = "") -> str:
    lines = ["rs|redstinger COMMAND help"]
    lines.extend(
        usage(name) for name in COMMANDS if not group or name.startswith(group + " ")
    )
    return "\n".join(lines)


def parse_command(message: str) -> str | tuple[Command, dict[str, str] | None]:
    # AstrBot 已匹配前缀，保留原始参数以拒绝多余输入。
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
        return "用法：" + usage(name)
    return command, None
