# astrbot_plugin_gtnh_admin

AstrBot 插件项目，源码目录名为 `astrbot_plugin_gtnh_admin`。插件通过 HTTP 调用
[gtnh-admin](../gtnh-admin)，身份与权限治理全部留在 AstrBot 侧。

## 安装

本版需与使用 /api/v1/server、/api/v1/rcon 和 /api/v1/snapshot 的后端同步升级。升级前备份插件配置。首次加载时自动将 control 权限组迁至 server，将 gtnh.status 和 gtnh.control.* 权限迁至 gtnh.server.*，保留原有授权和拒绝规则。

手动安装时，将源码复制到以下目录。

```text
AstrBot/data/plugins/astrbot_plugin_gtnh_admin/
```

在 WebUI 重载插件。`requirements.txt` 只声明 `aiohttp`。

从旧插件迁移时，请先备份配置并停用旧插件，在新插件中恢复后端地址、权限和语义规则。工具前缀改为 gtnh_admin_，外部工具白名单也需更新。从 0.1.32 起使用 /gtnhctl 或 /gc，旧前缀 /ga 不再注册。

默认后端地址为 `http://127.0.0.1:8000`。AstrBot 与 gtnh-admin 分开运行在
Docker 时，应填写容器可访问的地址。AstrBot 不应公开 gtnh-admin 端口，否则
可以绕过插件直接调用后端。

## 构建安装包

在项目根目录运行：

```powershell
.\scripts\build.ps1
```

脚本要求工作区已经提交，从 Git `HEAD` 构建
`dist/astrbot_plugin_gtnh_admin-<version>.zip`，并检查元数据、入口、配置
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

每条用户规则分为「服务控制」「玩家与白名单」「快照管理」三组。首次加载旧配置时，插件自动将旧 `capabilities` 列表迁移到 `server`、`rcon`、`snapshot` 并保存。升级前请备份配置，若回退到旧版需恢复对应的配置备份。

| 分组 | 能力 | 用途 |
| --- | --- | --- |
| 服务控制 | `gtnh.server.logs` | 查询服务日志 |
| 服务控制 | `gtnh.server.status` | 查询服务状态 |
| 服务控制 | `gtnh.server.start` | 启动服务 |
| 服务控制 | `gtnh.server.stop` | 停止服务 |
| 服务控制 | `gtnh.server.restart` | 重启服务 |
| 服务控制 | `gtnh.server.cleanup` | 清理已停止服务的资源 |
| 玩家与白名单 | `gtnh.players` | 查询在线玩家 |
| 玩家与白名单 | `gtnh.whitelist.read` | 查询白名单 |
| 玩家与白名单 | `gtnh.whitelist.add` | 添加白名单 |
| 玩家与白名单 | `gtnh.whitelist.remove` | 移除白名单 |
| 快照管理 | `gtnh.snapshot.list` | 查询快照列表 |
| 快照管理 | `gtnh.snapshot.inspect` | 查询指定快照详情 |
| 快照管理 | `gtnh.snapshot.count` | 查询可用快照数量 |
| 快照管理 | `gtnh.snapshot.status` | 查询最近恢复操作（inspect 不带 ID 或传 latest） |
| 快照管理 | `gtnh.snapshot.create` | 创建快照 |
| 快照管理 | `gtnh.snapshot.restore` | 恢复快照 |
| 快照管理 | `gtnh.snapshot.update` | 更新快照名称、标签和描述 |
| 快照管理 | `gtnh.snapshot.delete` | 删除快照 |

0.1.25 首次加载会自动迁移旧规则，白名单和黑名单都保留原有效范围。`gtnh.whitelist.write` 拆为添加和移除，`gtnh.snapshot.read` 拆为列表、详情、数量和恢复状态。`gtnh.snapshot.rename` 迁移为 `gtnh.snapshot.update`，重命名和更新其他元数据沿用同一权限。升级后可分别取消勾选。

## 指令

主命令为 `gtnhctl`，简写为 `gc`。两者均支持下划线写法，如 `/gc_snapshot_list`，以下示例使用 `/` 作为 AstrBot 唤醒前缀，按实际配置调整。
命令各级可用下划线连接，参数仍用空格分隔。玩家名和快照显示名称中的下划线保持原样。

| 空格写法 | 下划线写法 |
| --- | --- |
| `/gtnhctl help` | `/gtnhctl_help` |
| `/gtnhctl snapshot help` | `/gtnhctl_snapshot_help` |
| `/gtnhctl server status` | `/gtnhctl_server_status` |
| `/gtnhctl whitelist add Steve_01` | `/gtnhctl_whitelist_add Steve_01` |
| `/gtnhctl snapshot inspect 52073e69` | `/gtnhctl_snapshot_inspect 52073e69` |

输入 `/gtnhctl`、`/gtnhctl help` 或 `/gtnhctl_help` 查看总帮助，输入 `/gtnhctl snapshot help`、
`/gtnhctl server help`、`/gtnhctl rcon help` 或 `/gtnhctl whitelist help` 查看分组用法。
帮助由插件本地生成。`/gtnhctl COMMAND help` 查看分组或单条命令的用法，例如
`/gtnhctl snapshot restore help`。大写参数必填，方括号内的参数可选，`|` 表示任选其一。
直接输入 `/gtnhctl rcon`、`/gtnhctl server` 或 `/gtnhctl snapshot` 等同于查看相应分组帮助。未识别的命令显示已匹配的最深一级帮助。例如 `/gtnhctl status` 返回总帮助，`/gtnhctl snapshot status` 返回 `/gtnhctl snapshot help`。已知命令参数错误时显示该命令的用法。

### 当前会话

AstrBot 管理员可用 /gtnhctl session 或 /gtnhctl_session 查询当前会话的 unified_msg_origin。结果在当前会话可见。此命令只读取会话标识，不保存订阅、不发送测试消息，也不调用后端。切换平台实例或隔离会话设置后请重新确认。

### RCON（默认分组）

```text
/gtnhctl list
/gtnhctl whitelist
/gtnhctl whitelist add PLAYER_NAME
/gtnhctl whitelist remove PLAYER_NAME
```

`/gtnhctl list` 等同于 `/gtnhctl rcon list`，查询在线玩家。
`/gtnhctl whitelist`、`/gtnhctl whitelist list`、`/gtnhctl rcon whitelist` 和
`/gtnhctl_rcon_whitelist_list` 均查询白名单。

在线玩家和白名单为空时只显示人数。新版后端在增删白名单前先查询，插件直接显示本次修改成功或无需修改的提示。旧版后端只能显示最终成员状态。

### 服务控制

```text
/gtnhctl server status
/gtnhctl server logs [-n N] [-s N] [-p PAGE]
/gtnhctl server start
/gtnhctl server stop
/gtnhctl server restart
/gtnhctl server cleanup
```

`/gtnhctl server cleanup`（或 `/gtnhctl_server_cleanup`）直接调用 `POST /api/v1/server/cleanup`，不接受参数。请先确认服务已停止、存档已挂载。清理会删除容器可写层和本地容器日志，保留镜像、卷和挂载目录。服务仍在运行或维护中时会拒绝清理。资源不存在时返回“无需清理服务资源”。

请单独管理 `gtnh.server.cleanup` 权限。黑名单模式下未禁止的用户默认可以清理，升级前请核对授权。

`/gtnhctl server logs`（或 `/gtnhctl_server_logs`）默认以 Markdown `txt` 代码块显示最近 10 行。`-n/--lines` 指定每页 1 至 100 行，`-s/--skip` 跳过最新的若干行，`-p/--page` 从第 1 页向前翻。`/gtnhctl server logs -n 5 -s 2 -p 2` 跳过最新 7 行，再按时间正序显示之前的 5 行。日志增长会改变分页位置。

需要支持 `GET /api/v1/server/logs` 的后端。仅查询最近 10000 行，日志文本超过 8 KiB 时保留末尾。日志可能包含玩家 IP 和聊天信息，请谨慎授予 `gtnh.server.logs`，黑名单模式默认允许未禁止的用户查询。

### 快照

```text
/gtnhctl snapshot create [-n NAME] [--tags "TAG1,TAG2"] [-d DESC]
/gtnhctl snapshot update SNAPSHOT_ID [-n NAME] [--tags "TAG1,TAG2"] [-d DESC]
/gtnhctl snapshot list [-n N] [-s N] [-p PAGE] | -a
/gtnhctl snapshot count
/gtnhctl snapshot inspect [latest|SNAPSHOT_ID]
/gtnhctl snapshot rename SNAPSHOT_ID NAME
/gtnhctl snapshot restore SNAPSHOT_ID|NAME
/gtnhctl snapshot restore "第一 周目"
/gtnhctl snapshot remove SNAPSHOT_ID [SNAPSHOT_ID ...]
/gtnhctl snapshot rm SNAPSHOT_ID [SNAPSHOT_ID ...]
```

`/gtnhctl snapshot create -n 开荒纪念` 或 `/gtnhctl_snapshot_create --name helloqqa` 指定显示名称（1 至 80 个字符，可含空格，不能重名）。名称不会用于文件路径。需要支持 `display_name` 的新版后端，沿用 `gtnh.snapshot.create` 权限。后端使用随机 ID 创建 ZIP，按 UUID 绑定名称，完成日志缺失时也可通过文件校验登记。省略名称时显示去掉 `.zip` 后的随机 ID。重命名、更新名称和创建都检查重名，包括创建中的快照。

创建和更新都支持 `-n/--name`、`--tags` 和 `-d/--description`，选项顺序不限。描述最多 500 个字符。标签用逗号分隔，自动去重。更新至少提供一项，未指定的字段保持不变，指定标签会替换整组。`--tags ""` 清空标签，`-d ""` 清空描述。

```text
/gtnhctl snapshot create --name my_backup --tags "tag1,tag2"
/gtnhctl snapshot update 52073e69 --tags "主线,月球" --description "建好基地"
/gtnhctl snapshot inspect 52073e69
```

`gtnhctl snapshot rename ID NAME` 等同于 `gtnhctl snapshot update ID -n NAME`，也可使用 `gtnhctl update ID --name NAME`。两者沿用 `gtnh.snapshot.update` 权限。指定 ID 查询详情时，所有属性以两列 Markdown 表格展示，前两行依次为完整快照 ID 和显示名称。创建时间按北京时间显示，来源为 `auto`（定时备份）、`manual`（手动创建）或 `checkpoint`（恢复前还原点）。旧后端不支持标签和来源，请先更新后端。

查询快照列表可用 `/gtnhctl snapshot list`、`/gtnhctl snapshots` 或 `/gtnhctl snapshot ls`，对应下划线写法为 `/gtnhctl_snapshot_list`、`/gtnhctl_snapshots` 和 `/gtnhctl_snapshot_ls`。

例如 `/gtnhctl_snapshot_rm 52073e69 a6cc7c8c`。批量删除需要后端支持重复的 `snapshot_id` 查询参数。所有 ID 必须对应不同的可用快照，校验通过后依次删除。遇到执行错误或超时，请先查列表核对结果。

使用 `/gtnhctl snapshot count` 或 `/gtnhctl_snapshot_count` 单独查询可用快照总数，只统计状态为 `ready` 的 ZIP 和目录快照。列表包含 ready、creating、failed，状态列位于文件大小之前。创建成功提交时返回短 ID，例如「开始创建快照（ID：eef4693a）」。

列表按创建时间从新到旧展示最近 5 个快照，时间为北京时间。所有列表别名都支持以下选项，短选项和长选项可以混用，顺序不限。

| 选项 | 示例 | 显示范围 |
| --- | --- | --- |
| `-n` / `--lines` 每页条数 | `/gtnhctl snapshots -n 3` | 第 1～3 条 |
| `-p` / `--page` 页码 | `/gtnhctl snapshot ls -p 2` | 第 6～10 条 |
| `-s` / `--skip` 跳过条数 | `/gtnhctl_snapshot_list --skip 3` | 第 4～8 条 |
| 先跳过，再分页 | `/gtnhctl snapshots -s 2 -p 2 -n 5` | 第 8～12 条 |
| `-a` / `--all` 单独使用 | `/gtnhctl_snapshot_ls --all` | 全部快照 |

页码和每页条数为正整数，跳过条数为非负整数。每次查询都按最新列表计算，新增或删除快照可能改变页内位置。恢复和删除前请核对快照 ID。

文件大小以 GB 计。快照操作接受唯一的短 ID（至少 4 位）或完整 UUID。restore 还可传唯一显示名称，含空格时用引号包裹。历史重名或名称和短 ID 匹配不同快照时请使用完整 UUID。请同步更新后端以支持 target 参数。使用 `/gtnhctl snapshot inspect SNAPSHOT_ID` 查看 ZIP 原始文件名等元数据，inspect 仍只按 ID 定位快照。省略 ID 或使用 `latest` 时，以表格显示最近恢复操作的 ID、创建时间（北京时间）、状态、目标快照 ID 和错误信息。rename 仅修改显示名称，可包含空格。

恢复会额外保留切换前的存档作为目录快照，可再次 restore 返回该进度。删除立即执行，无法撤销。创建仅提交请求，请用 list 确认入库。0.1.11 需要支持 /api/v1/snapshot/* 的后端。旧 gtnh.backup.* 权限自动映射到新权限，start 对应 create，所有快照的恢复统一检查 gtnh.snapshot.restore，旧黑名单中的 rollback 会阻止恢复。请核对权限并按需授予 update。

## 语义触发与 LLM 工具

在插件配置的「语义触发」中勾选允许模型调用的操作，再在「访问控制 → 用户权限规则」中配置对应用户的权限。两处选项一一对应，显式命令只校验用户权限。插件按当前消息发送者过滤本轮模型工具，并在实际调用时再次校验。只会移除工具，不会强制开启 AstrBot 已禁用的工具。模型需支持工具调用。

例如，输入 `/gc list` 直接得到在线人数和名单。询问“服务器里有哪些玩家？”时，工具把人数、上限和玩家数组返回给模型，由模型结合上下文回答。工具结果中的 `outcome` 区分 success、submitted、not_submitted 和 error。submitted 仅表示已提交，完成情况仍以状态查询或独立事件回执为准。业务错误保留 code，插件本地错误的 code 为 null。语义调用会将选定的业务字段发送给模型提供商。日志会尝试遮盖常见凭据和路径，仍可能含有敏感内容，请按需授权。

默认开启服务状态、在线玩家、白名单查询、快照列表、详情、数量及最近恢复状态。日志和全部写操作默认关闭。缺少语义配置时拒绝语义调用。黑名单模式下未禁止的用户默认有执行权限。打开写操作后，模型可直接执行，无额外确认步骤，请特别谨慎授权清理、恢复和删除。

例如，只勾选语义「添加白名单」并在白名单模式授予指定用户 `gtnh.whitelist.add`，该用户可说“把 Steve 加入白名单”。移除白名单必须单独授权。已获执行权限但未开放语义操作的用户仍可使用显式命令。

| 分组 | 工具（均以 `gtnh_admin_` 开头） |
| --- | --- |
| 服务控制 | `status`、`logs`、`server_start`、`server_stop`、`server_restart`、`server_cleanup` |
| 玩家与白名单 | `players`、`whitelist`、`whitelist_add`、`whitelist_remove` |
| 快照管理 | `snapshots`、`snapshot_inspect`、`snapshot_count`、`snapshot_status`、`snapshot_create`、`snapshot_restore`、`snapshot_update`、`snapshot_delete` |

列表与日志支持 `lines`、`skip`、`page`，默认分别为 5 和 10 行。创建和更新支持 `name`、`tags`（逗号分隔）、`description`。快照详情、更新和删除需要提供唯一 ID 前缀或 UUID，恢复也可使用唯一显示名称。语义删除一次处理一个快照。

## 行为约定

- 显式命令直接输出文字。`gtnhctl server status` 表格显示服务阶段、运行和就绪状态，省略检查时间。`running` 表示容器处于运行状态，`ready` 表示已从本次启动日志确认启动完成且当前处于 started 阶段，不保证 RCON 可用。名单和快照查询保留必要信息及操作所需的 ID。

- HTTP 202 表示任务已提交或正在进行，是否新提交请检查 data.accepted。使用 `gtnhctl server status` 或
  `gtnhctl snapshot inspect` 查询结果。
- 写请求不会自动重试。`1007` 等结果未知错误必须先查询实际状态。
- 插件会生成 `X-Trace-ID`，后端返回业务错误时默认显示 message，命中模板时按配置回复。
- 后端目前没有 HTTP 鉴权，必须只允许 AstrBot 所在的可信网络访问。

## 验证

```powershell
python -m unittest discover -s tests
```

权限策略测试不依赖 AstrBot；插件加载、真实消息平台和 gtnh-admin 联调仍需在
AstrBot 中完成。

## 消息通知（0.1.29）

需使用提供 GET /api/v1/events 的后端。默认关闭。在 AstrBot 插件配置中打开「消息通知」，保存并重载。默认每 5 秒读取一页，首次从最新位置开始。

- 打开「向操作发起会话反馈结果」后，启动、停止、重启、创建和恢复快照会按操作 ID 向原会话反馈。普通查询不会订阅会话。关闭该选项后仅按固定订阅发送。
- AstrBot 管理员在目标群或私聊发送 /gtnhctl session，将完整会话标识填入固定订阅的目标列表。选择事件并保存。订阅本身不授予命令权限，订阅者可以看到快照名称等信息，请确认接收范围。QQ 平台需允许机器人主动发言。
- 在线恢复等待就绪超时时，gtnh.snapshot.restore_failed 携带 succeeded_start_timeout。原会话继续等待同一次启动的 gtnh.snapshot.restored 补确认。固定目标若需两条通知，请同时订阅这两类事件。
- 游戏群可订阅 gtnh.server.started 和 gtnh.server.stopping，管理群可订阅 gtnh.server.crashed、gtnh.server.unconfirmed、gtnh.snapshot.failed 和 gtnh.snapshot.restore_failed。备份来源默认只选 manual，需接收自动备份时勾选 auto。该筛选仅用于固定备份通知。
- 同一事件的相同目标合并，按会话顺序每轮最多一条，全局每轮最多处理 10 个目标。单次发送超时 15 秒，失败后按 10、20、40、80 秒退避重试。发送成功表示平台适配器接受请求，不保证最终送达。投递后进程在保存前异常退出可能重复发送。
- 插件 KV 按后端地址保存游标、队列和最多 7 天的操作关联。仅发送最近一小时的消息，队列达到 200 条暂停入队。数据库重建或游标过期会记录告警并跳至最新游标。快照超时后仍保留关联，迟到文件可补充确认。历史 ZIP 和直接导入的文件不推送。

## 全局消息模板

在 AstrBot 插件配置中编辑「全局命令回复模板」和「全局主动通知模板」，保存并重载。每项均可填写多行 Markdown。命令回复模板仅用于显式命令，语义工具向模型返回 JSON。固定订阅和操作回执共用事件模板，入队后按已渲染内容重试。模板不改变命令权限、订阅范围或推送开关。

留空使用内置回复。用 `{default}` 在原回复前后加文字，用 `{{` 和 `}}` 输出花括号。占位符只能读取提供的 JSON 键、从 0 开始的数组下标和提示中列出的派生值。布尔值显示为 `true` / `false`，空值及空数组显示为“无”，普通数组以顿号连接，`{data.lines}` 逐行显示。动态文本中的 Markdown 特殊字符会被转义。不会执行表达式、函数或二次替换。字段不存在、下标越界或语法错误时，记录警告并回退到内置文字。

### 命令回复

选择命令，添加一条规则，填写整数业务码和多行回复模板。只对 HTTP 2xx 的 JSON 按命令和业务码精确匹配，同码取第一条。未配置的业务错误显示后端消息，成功沿用内置格式。别名共用主命令规则，重命名和更新可以分别配置。需要先查询快照的命令若在预查阶段遇到业务错误，按用户发出的命令匹配并终止写入。

例如在「在线玩家」下为业务码 0 添加以下模板。

```text
在线 {data.online_count}/{data.max_players} 人
{data.players}
```

「提交快照创建」可配置多条规则。业务错误的 {data} 可能为空，建议优先使用 {message}。

| 业务码 | 回复模板 |
| --- | --- |
| 0 | 开始创建快照（ID：{short_id}） |
| 1103 | 暂时不能创建快照，{message} |
| 1007 | 提交结果未确认，请先查看快照列表 |

服务启停的业务码 0 也可能表示无需重复提交，可引用 {message} 和 {data.accepted}。HTTP 非 2xx、响应格式错误、本地帮助、权限拒绝、参数校验、会话标识和网络错误保留内置回复。

快照命令使用插件解析后的结果。详情的 `{data.display_name}` 指向匹配到的单条快照。计数的 `{data.count}` 只统计 ready。列表中 `{data.count}` 是全部可展示条数，`{page_count}` 是本页条数。列表只能访问当前页的 ID、显示名称、状态、大小和创建时间。空列表和页码越界保留内置提示。

列表的两项配置配合使用。先在「快照列表」的业务码 0 规则中填写

```text
最近快照（本页 {page_count} 条）
{rows}
```

再在「快照列表每行」中填写

```text
{index}. {data.display_name}（{short_id}） · {data.status} · {size_gb} GB
```

`{index}` 从 1 开始并计入跳过的条数。列表短 ID 会按全局冲突自动加长。原始时间字段保留后端格式，`{local_time}` 为北京时间。

### 主动通知

例如在「快照创建完成」中填写

```text
✅ **{display_name}** 已备份
ID：{short_id} · {source_name} · {size_gb} GB
完成时间：{created_at}
```

事件支持 `{event_type}`、`{event_id}`、`{resource_id}`、`{created_at}`（北京时间）及 `{payload.display_name}` 等载荷字段。恢复事件的 `{id}` 指向目标快照，`{resource_id}` 指向恢复操作。提交时预留的 ID 在存档切换成功后也用作临时还原点（checkpoint）的 ID，可用 `/gtnhctl snapshot inspect ID` 查看。若在切换前失败，则不会生成还原点。迟到补登、恢复后启动失败和需要人工检查分别使用单独的模板，留空保留原警示。
