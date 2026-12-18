"""解析 rs 指令，只允许固定的后端操作。"""

import re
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
    "snapshot list": Command("gtnh.snapshot.read", "snapshot/list"),
    "snapshot inspect": Command(
        "gtnh.snapshot.read", "snapshot/inspect", argument="snapshot_id"
    ),
    "snapshot create": Command("gtnh.snapshot.create", "snapshot/create", "POST"),
    "snapshot restore": Command(
        "gtnh.snapshot.restore", "snapshot/restore", "POST", "snapshot_id"
    ),
    "snapshot rename": Command(
        "gtnh.snapshot.rename", "snapshot/metadata", "POST", "snapshot_id"
    ),
    "snapshot remove": Command(
        "gtnh.snapshot.delete", "snapshot/delete", "POST", "snapshot_id"
    ),
}


GROUPS = {
    "rcon": "通过RCON连接到服务器并执行指令",
    "control": "查询服务进程状态，启动、停止或重启服务",
    "snapshot": "管理快照和恢复存档",
}

# AstrBot 按首个单词匹配命令，只有命令部分使用下划线别名。
_COMMAND_NAMES = {
    *GROUPS,
    *COMMANDS,
    "snapshots",
    "snapshot ls",
    "snapshot rm",
    "rcon whitelist",
    "whitelist",
}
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
    "snapshot list": "默认列出最近 10 个可用快照，别名 `rs snapshots`、`rs snapshot ls`",
    "snapshot inspect": "查看快照详情，省略参数查看最近恢复任务",
    "snapshot create": "创建快照",
    "snapshot restore": "恢复指定快照，自动保存当前进度",
    "snapshot rename": "修改快照显示名称",
    "snapshot remove": "永久删除一个或多个快照，别名 `rs snapshot rm`",
}

ARGUMENTS = {
    "snapshot list": "[-n N | -a]",
    "snapshot inspect": "[latest|SNAPSHOT_ID]",
    "snapshot rename": "SNAPSHOT_ID NAME",
    "snapshot remove": "SNAPSHOT_ID [SNAPSHOT_ID ...]",
}


def usage(name: str) -> str:
    argument = ARGUMENTS.get(name, COMMANDS[name].argument.upper())
    return f"{name} {argument}".rstrip()


OVERVIEW = """命令用法：

- `rs help`：打印当前帮助文档
- `rs COMMAND help`：打印指定的子命令帮助文档
- `rs COMMAND [ARGS]`：执行子命令


> 控制服务进程、快照以及指令执行
>
> 子命令缺省时默认使用`rcon`子命令
>
>
> 支持下划线命令书写风格，例如`rs_snapshot_list`
>

命令示例：

- `rs list`：列出在线玩家列表
- `rs whitelist`：列出白名单列表
- `rs control status`：查看服务状态
- `rs snapshot list`：列出可用快照列表
- `rs help`：打印当前帮助文档


命令列表：

- `rs rcon`：通过RCON连接到服务器并执行指令
- `rs control`：查询服务进程状态，启动、停止或重启服务
- `rs snapshot`：管理快照和恢复存档"""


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
    return (
        f"命令用法：\n\n- `rs {group} {command} [ARGS]`\n\n"
        f"> {title}\n\n命令列表：\n\n{entries}"
    )


def command_help(name: str) -> str:
    text = f"命令用法：\n\n- `rs {usage(name)}`\n\n> {DESCRIPTIONS[name]}"
    if name == "snapshot list":
        text += (
            "\n\n选项：\n\n- `-n N`、`--lines N`：列出最近 N 个可用快照，N 为正整数"
            "\n- `-a`、`--all`：列出全部可用快照"
        )
    example = {
        "snapshot list": "-n 5",
        "snapshot inspect": "52073e69",
        "snapshot restore": "52073e69",
        "snapshot rename": "52073e69 开荒第一天",
        "snapshot remove": "52073e69 a6cc7c8c",
        "rcon whitelist add": "Steve",
        "rcon whitelist remove": "Steve",
    }.get(name)
    if example:
        text += f"\n\n命令示例：\n\n- `rs {name} {example}`"
    return text


def parse_command(
    message: str,
) -> str | tuple[Command, dict[str, str | list[str]] | None]:
    parts = message.strip().removeprefix("/").split(maxsplit=1)
    if not parts or (parts[0] != "rs" and parts[0] not in ALIASES):
        return help_text()
    parts[0] = parts[0].replace("_", " ")
    message = " ".join(parts)
    words = message.split()[1:]
    if not words or words == ["help"]:
        return help_text()
    if words[0] == "snapshots":
        words[:1] = ["snapshot", "list"]
    elif words[:2] == ["snapshot", "ls"]:
        words[1] = "list"
    if words[0] not in GROUPS:
        if words[0] != "whitelist" and f"rcon {words[0]}" not in COMMANDS:
            return help_text()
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
    if name == "snapshot rm":
        name = "snapshot remove"
    command = COMMANDS.get(name)
    if not command:
        return help_text(group)
    if words == ["help"]:
        return command_help(name)
    if name == "snapshot list":
        if not words:
            return command, {"lines": "10"}
        if words in (["-a"], ["--all"]):
            return command, None
        if (
            len(words) == 2
            and words[0] in ("-n", "--lines")
            and re.fullmatch(r"[1-9][0-9]*", words[1])
        ):
            return command, {"lines": words[1]}
        return command_help(name)
    if name == "snapshot inspect" and (
        not words or (len(words) == 1 and words[0].lower() == "latest")
    ):
        return command, None
    if command.argument == "snapshot_id":
        ids = words[:1] if name == "snapshot rename" else words
        if any(not re.fullmatch(r"[0-9A-Fa-f-]+", value) for value in ids):
            return command_help(name)
    if name == "snapshot remove" and len(words) > 1:
        return command, {"snapshot_id": words}
    if name == "snapshot rename":
        if len(words) < 2:
            return command_help(name)
        return command, {"snapshot_id": words[0], "display_name": " ".join(words[1:])}
    if command.argument and len(words) == 1:
        return command, {command.argument: words[0]}
    if command.argument or words:
        return command_help(name)
    return command, None
