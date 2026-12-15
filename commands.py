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
    "rcon": "通过RCON连接到服务器并执行指令",
    "control": "查询服务进程状态，启动、停止或重启服务",
    "backup": "管理备份、恢复存档以及操作回滚",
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
    "rcon list": "列出在线玩家列表",
    "rcon whitelist list": "列出白名单列表",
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
    "backup inspect": "[latest|BACKUP_ID|OPERATION_ID|FILENAME]",
    "backup restore": "BACKUP_ID|FILENAME",
}


def usage(name: str) -> str:
    argument = ARGUMENTS.get(name, COMMANDS[name].argument.upper())
    return f"{name} {argument}".rstrip()


OVERVIEW = """命令用法：

- `rs help`：打印当前帮助文档
- `rs COMMAND help`：打印指定的子命令帮助文档
- `rs COMMAND [ARGS]`：执行子命令


> 控制服务进程、备份以及指令执行
>
> 子命令缺省时默认使用`rcon`子命令
>
>
> 支持下划线命令书写风格，例如`rs_backup_list`
>

命令示例：

- `rs list`：列出在线玩家列表
- `rs whitelist`：列出白名单列表
- `rs control status`：查看服务状态
- `rs backup list`：列出可用备份列表
- `rs help`：打印当前帮助文档


命令列表：

- `rs rcon`：通过RCON连接到服务器并执行指令
- `rs control`：查询服务进程状态，启动、停止或重启服务
- `rs backup`：管理备份、恢复存档以及操作回滚"""


def help_text(group: str = "") -> str:
    if not group:
        return OVERVIEW
    title = "管理白名单" if group == "rcon whitelist" else GROUPS[group]
    command = "[COMMAND]" if group == "rcon whitelist" else "COMMAND"
    entries = "\n".join(
        f"- `rs {usage(name)}`：{DESCRIPTIONS[name]}"
        for name in COMMANDS
        if name.startswith(group + " ")
    )
    return f"命令用法：\n\n- `rs {group} {command} [ARGS]`\n\n> {title}\n\n命令列表：\n\n{entries}"


def command_help(name: str) -> str:
    text = f"命令用法：\n\n- `rs {usage(name)}`\n\n> {DESCRIPTIONS[name]}"
    example = {
        "backup inspect": "52073e69",
        "backup history": "a1b2c3d4",
        "backup restore": "2026-12-08-09-37-20.zip",
        "backup rollback": "a1b2c3d4",
        "backup delete": "52073e69",
        "rcon whitelist add": "Steve",
        "rcon whitelist remove": "Steve",
    }.get(name)
    if example:
        text += f"\n\n命令示例：\n\n- `rs {name} {example}`"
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
