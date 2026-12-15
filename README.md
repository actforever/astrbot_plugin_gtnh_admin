# redstinger-astrbot-plugin

AstrBot 插件项目，源码目录名为 `redstinger-astrbot-plugin`。插件通过 HTTP 调用
[redstinger](../redstinger)，身份与权限治理全部留在 AstrBot 侧。

## 安装

手动安装时，将源码复制到以下目录，保留原插件标识。

```text
AstrBot/data/plugins/astrbot_plugin_redstinger/
```

在 WebUI 重载插件。`requirements.txt` 只声明 `aiohttp`。

默认后端地址为 `http://127.0.0.1:8000`。AstrBot 与 redstinger 分开运行在
Docker 时，应填写容器可访问的地址。AstrBot 不应公开 redstinger 端口，否则
可以绕过插件直接调用后端。

## 构建安装包

在项目根目录运行：

```powershell
.\scripts\build.ps1
```

脚本要求工作区已经提交，从 Git `HEAD` 构建
`dist/astrbot_plugin_redstinger-<version>.zip`，并检查元数据、入口、配置
Schema、必需文件及开发文件泄漏。AstrBot WebUI 可选择“从文件安装”上传该 ZIP。

仅需检查当前已提交版本时，可以传入 `-AllowUncommitted`；工作区中的未提交
源码仍不会进入安装包：

```powershell
.\scripts\build.ps1 -AllowUncommitted
```

## 权限

默认使用白名单并拒绝所有用户，安装后必须在插件配置中添加规则。

- `whitelist`：规则内列出的能力允许，其他能力拒绝。
- `blacklist`：规则内列出的能力拒绝，其他能力允许。
- 同一用户出现在多条规则中时，能力取并集。

能力标识：

| 能力 | 用途 |
| --- | --- |
| `gtnh.status` | 查询服务状态 |
| `gtnh.players` | 查询在线玩家 |
| `gtnh.whitelist.read` | 查询白名单 |
| `gtnh.whitelist.write` | 增删白名单 |
| `gtnh.control.start` | 启动服务 |
| `gtnh.control.stop` | 停止服务 |
| `gtnh.control.restart` | 重启服务 |
| `gtnh.backup.read` | 查询备份、任务和历史 |
| `gtnh.backup.start` | 触发备份 |
| `gtnh.backup.restore` | 恢复备份 |
| `gtnh.backup.rollback` | 回滚操作 |
| `gtnh.backup.delete` | 永久删除备份 |

## 指令

命令统一使用 `rs`，以下示例使用 `/` 作为 AstrBot 唤醒前缀，按实际配置调整。
命令各级可用下划线连接，参数仍用空格分隔。玩家名和文件名中的下划线保持原样。

| 空格写法 | 下划线写法 |
| --- | --- |
| `/rs help` | `/rs_help` |
| `/rs backup help` | `/rs_backup_help` |
| `/rs control status` | `/rs_control_status` |
| `/rs whitelist add Steve_01` | `/rs_whitelist_add Steve_01` |
| `/rs backup inspect World_1.zip` | `/rs_backup_inspect World_1.zip` |

输入 `/rs`、`/rs help` 或 `/rs_help` 查看总帮助，输入 `/rs backup help`、
`/rs control help`、`/rs rcon help` 或 `/rs whitelist help` 查看分组用法。
帮助由插件本地生成。`/rs COMMAND help` 查看分组或单条命令的用法，例如
`/rs backup restore help`。大写参数必填，方括号内的参数可选，`|` 表示任选其一。
直接输入 /rs rcon、/rs control 或 /rs backup 等同于查看相应分组帮助。总帮助、分组帮助和单条命令帮助均使用 Markdown。

### RCON（默认分组）

```text
/rs list
/rs whitelist
/rs whitelist add PLAYER_NAME
/rs whitelist remove PLAYER_NAME
```

`/rs list` 等同于 `/rs rcon list`，查询在线玩家。
`/rs whitelist`、`/rs whitelist list`、`/rs rcon whitelist` 和
`/rs_rcon_whitelist_list` 均查询白名单。

在线玩家和白名单为空时只显示人数。新版后端在增删白名单前先查询，插件直接显示本次修改成功或无需修改的提示。旧版后端只能显示最终成员状态。

### 服务控制

```text
/rs control status
/rs control start
/rs control stop
/rs control restart
```

### 备份

```text
/rs backup list
/rs backup inspect [latest|BACKUP_ID|OPERATION_ID|FILENAME]
/rs backup history [OPERATION_ID]
/rs backup start
/rs backup restore BACKUP_ID|FILENAME
/rs backup rollback OPERATION_ID
/rs backup delete BACKUP_ID
```

备份列表仅展示 `ready` 记录，以 Markdown 表格列出 ID、名称、文件大小（1 GB = 10 亿字节）和创建时间（ZIP 修改时间，北京时间）。显示名称由后端提供，默认与文件名相同。
列表和历史默认显示 UUID 前 8 位，前缀重复时自动延长。可输入至少 4 位十六进制前缀或完整 UUID，
不区分大小写，可省略连字符。匹配多条记录时不会执行操作。

- restore、delete 使用备份 ID。inspect 和 restore 也支持精确匹配完整文件名（含 .zip）。
- rs backup inspect 52073e69 展示完整 UUID、文件名、显示名称、创建时间（ZIP 修改时间）、大小、状态和描述。
- inspect 也接受任务 ID，展示完整任务 ID、创建时间、状态、回滚可用性和关联 ID。省略参数或传 latest 查询最近任务。
- 插件通过现有的列表、历史和任务状态接口实现 inspect。若 ID 同时匹配备份和任务，请输入更长的前缀。
- history、rollback 使用任务 ID。history 不带参数列出所有任务，带 ID 时只查看匹配的任务。

停止、重启、恢复、回滚和删除通过权限检查后立即提交，无需二次确认。

## LLM 工具

插件只向模型注册只读工具：

- `redstinger_status`
- `redstinger_players`
- `redstinger_whitelist`
- `redstinger_backups`
- `redstinger_backup_status`

写入接口不会作为 LLM 工具自动调用。权限通过后仍需由用户发送显式指令。

## 行为约定

- 指令和 LLM 工具只输出文字。服务状态直接使用后端消息，名单和备份查询保留必要信息及操作所需的 ID。

- HTTP 202 表示后台任务已提交，不表示完成；使用 `rs control status` 或
  `rs backup inspect` 查询结果。
- 写请求不会自动重试。`1007` 等结果未知错误必须先查询实际状态。
- 插件会生成 `X-Trace-ID`，错误回复中也会显示该值，便于对照后端日志。
- 后端目前没有 HTTP 鉴权，必须只允许 AstrBot 所在的可信网络访问。

## 验证

```powershell
python -m unittest discover -s tests
```

权限策略测试不依赖 AstrBot；插件加载、真实消息平台和 redstinger 联调仍需在
AstrBot 中完成。
