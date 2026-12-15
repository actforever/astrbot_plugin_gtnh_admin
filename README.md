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

以下示例使用 `/` 作为 AstrBot 唤醒前缀，按实际配置调整。所有 `rs` 均可写作
`redstinger`。输入 `/rs help` 查看完整列表，输入 `/rs backup help`、
`/rs control help`、`/rs rcon help` 或 `/rs whitelist help` 查看分组用法。
帮助由插件本地生成。

### RCON（默认分组）

```text
/rs list
/rs whitelist
/rs whitelist add Steve
/rs whitelist remove Steve
```

`/rs list` 等同于 `/rs rcon list`，查询在线玩家。
`/rs whitelist`、`/rs whitelist list`、`/rs rcon whitelist` 和
`/redstinger rcon whitelist list` 均查询白名单。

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
/rs backup status [latest|操作ID]
/rs backup history
/rs backup start
/rs backup restore <backup_id>
/rs backup rollback <operation_id>
/rs backup delete <backup_id>
```

省略任务 ID 时查询最近一次任务。回滚使用恢复或回滚历史中的操作 UUID。
停止、重启、恢复、回滚和删除通过权限检查后立即提交，无需二次确认。
旧版平铺命令已改为分组形式，
例如 `/redstinger players` 改为 `/rs list`，`/redstinger status` 改为
`/rs control status`，`/redstinger backup_start` 改为 `/rs backup start`。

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
  `rs backup status` 查询结果。
- 写请求不会自动重试。`1007` 等结果未知错误必须先查询实际状态。
- 插件会生成 `X-Trace-ID`，错误回复中也会显示该值，便于对照后端日志。
- 后端目前没有 HTTP 鉴权，必须只允许 AstrBot 所在的可信网络访问。

## 验证

```powershell
python -m unittest discover -s tests
```

权限策略测试不依赖 AstrBot；插件加载、真实消息平台和 redstinger 联调仍需在
AstrBot 中完成。
