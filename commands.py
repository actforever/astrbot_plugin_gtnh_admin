"""解析 gtnhctl 指令，只允许固定的后端操作。"""

import re
import shlex
from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    capability: str
    path: str
    method: str = "GET"
    argument: str = ""


SNAPSHOT_STATUS = Command("gtnh.snapshot.status", "snapshot/status")

COMMANDS = {
    "rcon list": Command("gtnh.players", "rcon/list"),
    "rcon whitelist list": Command("gtnh.whitelist.read", "rcon/whitelist"),
    "rcon whitelist add": Command(
        "gtnh.whitelist.add", "rcon/whitelist/add", "POST", "player_name"
    ),
    "rcon whitelist remove": Command(
        "gtnh.whitelist.remove", "rcon/whitelist/remove", "POST", "player_name"
    ),
    "server logs": Command("gtnh.server.logs", "server/logs"),
    "server status": Command("gtnh.server.status", "server/status"),
    "server start": Command("gtnh.server.start", "server/start", "POST"),
    "server stop": Command("gtnh.server.stop", "server/stop", "POST"),
    "server cleanup": Command("gtnh.server.cleanup", "server/cleanup", "POST"),
    "server restart": Command("gtnh.server.restart", "server/restart", "POST"),
    "snapshot list": Command("gtnh.snapshot.list", "snapshot/list"),
    "snapshot count": Command("gtnh.snapshot.count", "snapshot/count"),
    "snapshot inspect": Command(
        "gtnh.snapshot.inspect", "snapshot/inspect", argument="snapshot_id"
    ),
    "snapshot create": Command("gtnh.snapshot.create", "snapshot/create", "POST"),
    "snapshot restore": Command(
        "gtnh.snapshot.restore", "snapshot/restore", "POST", "target"
    ),
    "snapshot update": Command(
        "gtnh.snapshot.update", "snapshot/metadata", "POST", "snapshot_id"
    ),
    "snapshot rename": Command(
        "gtnh.snapshot.update", "snapshot/metadata", "POST", "snapshot_id"
    ),
    "snapshot remove": Command(
        "gtnh.snapshot.delete", "snapshot/delete", "POST", "snapshot_id"
    ),
}


GROUPS = {
    "rcon": "通过RCON连接到服务器并执行指令",
    "server": "查询服务状态和日志，启停、重启服务或清理已停止服务的资源",
    "snapshot": "管理快照和恢复存档",
}

# AstrBot 按首个单词匹配命令，只有命令部分使用下划线别名。
_COMMAND_NAMES = {
    *GROUPS,
    *COMMANDS,
    "snapshots",
    "update",
    "snapshot ls",
    "snapshot rm",
    "rcon whitelist",
    "whitelist",
}
_COMMAND_NAMES.update(
    name.removeprefix("rcon ") for name in COMMANDS if name.startswith("rcon ")
)
ALIASES = {"gc"} | {
    f"{prefix}_{suffix}"
    for prefix in ("gtnhctl", "gc")
    for suffix in (
        "help",
        "session",
        *(
            name.replace(" ", "_") + ending
            for name in _COMMAND_NAMES
            for ending in ("", "_help")
        ),
    )
}

DESCRIPTIONS = {
    "rcon list": "列出在线玩家列表",
    "rcon whitelist list": "列出白名单列表",
    "rcon whitelist add": "将玩家加入白名单",
    "rcon whitelist remove": "将玩家移出白名单",
    "server status": "查看服务状态",
    "server logs": "查看最近 10 行服务日志，按时间正序显示",
    "server start": "启动服务",
    "server stop": "停止服务",
    "server restart": "重启服务",
    "server cleanup": "清理已停止服务的资源，未挂载的数据和本地日志可能丢失",
    "snapshot list": "默认列出最近 5 个快照，别名 `gtnhctl snapshots`、`gtnhctl snapshot ls`",
    "snapshot count": "查询可用快照总数",
    "snapshot inspect": "查看快照详情，省略参数查看最近恢复操作",
    "snapshot create": "创建快照",
    "snapshot restore": "按唯一显示名称或 ID 恢复快照，自动保存当前进度",
    "snapshot update": "更新快照的显示名称、标签或描述",
    "snapshot rename": "修改快照显示名称，等同于 snapshot update ID -n NAME",
    "snapshot remove": "永久删除一个或多个快照，别名 `gtnhctl snapshot rm`",
}

ARGUMENTS = {
    "snapshot restore": "SNAPSHOT_ID|NAME",
    "snapshot create": "[-n NAME] [--tags TAG1,TAG2] [-d DESC]",
    "snapshot update": "SNAPSHOT_ID [-n NAME] [--tags TAG1,TAG2] [-d DESC]",
    "server logs": "[-n N] [-s N] [-p PAGE]",
    "snapshot list": "[-n N] [-s N] [-p PAGE] | -a",
    "snapshot inspect": "[latest|SNAPSHOT_ID]",
    "snapshot rename": "SNAPSHOT_ID NAME",
    "snapshot remove": "SNAPSHOT_ID [SNAPSHOT_ID ...]",
}


def usage(name: str) -> str:
    argument = ARGUMENTS.get(name, COMMANDS[name].argument.upper())
    return f"{name} {argument}".rstrip()


OVERVIEW = """命令用法：

- `gtnhctl help`：打印当前帮助文档
- `gtnhctl COMMAND help`：打印指定的子命令帮助文档
- `gtnhctl COMMAND [ARGS]`：执行子命令


> 主命令为 `/gtnhctl`，可简写为 `/gc`
>
> 子命令缺省时默认使用`rcon`子命令
>
>
> 支持下划线命令书写风格，例如`gtnhctl_snapshot_list`
>

命令示例：

- `gtnhctl list`：列出在线玩家列表
- `gtnhctl whitelist`：列出白名单列表
- `gtnhctl server status`：查看服务状态
- `gtnhctl snapshot list`：列出快照及状态
- `gtnhctl help`：打印当前帮助文档


命令列表：

- `gtnhctl session`：查看当前会话标识（仅 AstrBot 管理员）
- `gtnhctl rcon`：通过RCON连接到服务器并执行指令
- `gtnhctl server`：查询服务状态和日志，启停、重启服务或清理已停止服务的资源
- `gtnhctl snapshot`：管理快照和恢复存档"""


def help_text(group: str = "") -> str:
    if not group:
        return OVERVIEW
    title = "管理白名单" if group == "rcon whitelist" else GROUPS[group]
    command = "[COMMAND]" if group == "rcon whitelist" else "COMMAND"
    entries = "\n".join(
        f"- `gtnhctl {usage(name)}`：{DESCRIPTIONS[name]}"
        for name in COMMANDS
        if name.startswith(group + " ")
    )
    return (
        f"命令用法：\n\n- `gtnhctl {group} {command} [ARGS]`\n\n"
        f"> {title}\n\n命令列表：\n\n{entries}"
    )


def command_help(name: str) -> str:
    text = f"命令用法：\n\n- `gtnhctl {usage(name)}`\n\n> {DESCRIPTIONS[name]}"
    if name in ("snapshot create", "snapshot update"):
        text += (
            "\n\n- `-n`、`--name`：显示名称，最多 80 字符，不能重名"
            '\n- `--tags "TAG1,TAG2"`：用逗号分隔，替换全部标签'
            "\n- `-d`、`--description`：描述，最多 500 字符"
        )
    if name == "snapshot restore":
        text += '\n\n名称含空格时加引号，例如 `gtnhctl snapshot restore "第一 周目"`。重名时请使用 ID。'
    if name == "snapshot list":
        text += (
            "\n\n选项：\n\n- `-n N`、`--lines N`：每页条数，默认 5"
            "\n- `-s N`、`--skip N`：先跳过 N 个快照，默认 0"
            "\n- `-p PAGE`、`--page PAGE`：从剩余快照中取第 PAGE 页，从 1 开始"
            "\n- `-a`、`--all`：列出全部快照"
        )
    if name == "server logs":
        text += (
            "\n\n选项：\n\n- `-n N`、`--lines N`：每页 1 至 100 行，默认 10"
            "\n- `-s N`、`--skip N`：跳过最新 N 行，默认 0"
            "\n- `-p PAGE`、`--page PAGE`：从新到旧翻页，从 1 开始，仅查询最近 10000 行"
        )
    example = {
        "server logs": "-n 5 -p 2",
        "snapshot create": '--name my_backup --tags "tag1,tag2"',
        "snapshot update": '52073e69 -d "第一次登月" --tags "月球,主线"',
        "snapshot list": "-p 2",
        "snapshot inspect": "52073e69",
        "snapshot restore": "52073e69",
        "snapshot rename": "52073e69 开荒第一天",
        "snapshot remove": "52073e69 a6cc7c8c",
        "rcon whitelist add": "Steve",
        "rcon whitelist remove": "Steve",
    }.get(name)
    if example:
        text += f"\n\n命令示例：\n\n- `gtnhctl {name} {example}`"
    return text


def _metadata(words):
    flags = {
        "-n": "display_name",
        "--name": "display_name",
        "-d": "description",
        "--description": "description",
        "--tags": "tags",
    }
    tokens = shlex.split(" ".join(words))
    result = {}
    i = 0
    while i < len(tokens):
        key = flags.get(tokens[i])
        if not key or key in result:
            raise ValueError
        i += 1
        start = i
        while i < len(tokens) and not tokens[i].startswith("-"):
            i += 1
        if start == i:
            raise ValueError
        value = " ".join(tokens[start:i]).strip()
        if key == "tags":
            tags = [tag.strip() for tag in value.split(",")] if value else []
            if "" in tags:
                raise ValueError
            result[key] = tags
        elif (
            key == "display_name"
            and not 1 <= len(value) <= 80
            or key == "description"
            and len(value) > 500
        ):
            raise ValueError
        else:
            result[key] = value
    return result


def parse_command(
    message: str,
) -> str | tuple[Command, dict[str, str | list[str]] | None]:
    parts = message.strip().removeprefix("/").split(maxsplit=1)
    if not parts or (parts[0] != "gtnhctl" and parts[0] not in ALIASES):
        return help_text()
    parts[0] = parts[0].replace("_", " ")
    message = " ".join(parts)
    words = message.split()[1:]
    if not words or words == ["help"]:
        return help_text()
    if words[0] == "update":
        words.insert(0, "snapshot")
    elif words[0] == "snapshots":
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
    if name in ("snapshot create", "snapshot update"):
        params = {}
        if name == "snapshot update":
            if len(words) < 2 or not re.fullmatch(r"[0-9A-Fa-f-]+", words[0]):
                return command_help(name)
            params["snapshot_id"] = words.pop(0)
        try:
            params.update(_metadata(words))
        except ValueError:
            return command_help(name)
        return command, params or None
    if name in ("snapshot list", "server logs"):
        if name == "snapshot list" and words in (["-a"], ["--all"]):
            return command, None
        if len(words) % 2:
            return command_help(name)
        flags = {
            "-n": "lines",
            "--lines": "lines",
            "-s": "skip",
            "--skip": "skip",
            "-p": "page",
            "--page": "page",
        }
        options = {}
        for flag, value in zip(words[::2], words[1::2]):
            key = flags.get(flag)
            if not key or key in options:
                return command_help(name)
            if not re.fullmatch(r"[1-9][0-9]*", value) and not (
                key == "skip" and value == "0"
            ):
                return command_help(name)
            options[key] = value
        if name == "server logs":
            if any(len(value) > 5 for value in options.values()):
                return command_help(name)
            lines = int(options.get("lines", "10"))
            skip = (
                int(options.get("skip", "0"))
                + (int(options.get("page", "1")) - 1) * lines
            )
            if lines > 100 or skip + lines > 10000:
                return command_help(name)
            return command, {"lines": str(lines), "skip": str(skip)}
        options.setdefault("lines", "5")
        return command, options
    if name == "snapshot inspect" and (
        not words or (len(words) == 1 and words[0].lower() == "latest")
    ):
        return SNAPSHOT_STATUS, None
    if name == "snapshot restore":
        if not words:
            return command_help(name)
        raw = message.split(maxsplit=3)[-1]
        if raw.startswith(('"', "'")):
            try:
                words = shlex.split(raw)
            except ValueError:
                return command_help(name)
        if len(words) != 1 or not words[0].strip():
            return command_help(name)
        return command, {"target": words[0].strip()}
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
