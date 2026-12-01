# 备份、保留与灾难恢复手册 (BACKUP_RESTORE.md)

> 系统：初中数学题库与学情分析系统  
> 版本：v1.3
> 责任角色：系统管理员 / 运维工程师

---

## 1. 核心安全机制与设计原则

### 1.1 为什么禁止直接复制 SQLite 数据库文件？
传统直接拷贝文件（如 `cp math_bank.db backup.db` 或批处理 `copy`）在系统有并发读写或 WAL（Write-Ahead Logging）未合并时，极易造成**快照撕裂（Torn Page）**与数据库不可逆损坏。

本系统采用 SQLite 原生提供的 **`sqlite3.Connection.backup()` 在线热备份 API**：
- **一致性快照**：由 SQLite 引擎内核在事务安全边界内逐页复制；
- **零停机时间**：备份期间不阻断教师组卷、录入题目和批改作业；
- **自检防线**：备份完成后立即自动执行 `PRAGMA integrity_check` 完整性检验。

### 1.2 媒体与数据强一致性打包
数学试卷包含几何图形、函数图像与选项图片。备份以 SQLite 快照为准：媒体资源登记、冻结试卷的媒体关联，以及题目和历史快照中的本地 Markdown 图片都必须能在归档中找到。只要有引用的文件缺失，或打包时文件无法读取，备份就会失败，不会发布 ZIP，也不会清理已有备份。请根据报错检查媒体文件，修复后重新备份。

校验通过后，完整 ZIP 从备份目录所在文件系统的暂存位置一次性发布。热备份不要求停服；恢复覆盖则必须在维护窗口内离线执行。

---

## 2. 备份归档包规格

备份文件默认保存在 `backend/data/backups/` 目录下，文件命名规范为：
```text
math_bank_backup_{YYYYMMDD_HHMMSS}_{short_uuid}.zip
```

### 2.1 归档结构
```text
math_bank_backup_20261007_014045_1e8e364849b9.zip
├── manifest.json        # 备份元数据、数据库及各媒体文件校验信息
├── database.db          # SQLite 完整一致性数据库
└── media/               # 本地媒体文件完整副本
    ├── question_images/
    ├── option_images/
    └── formula_images/
```

### 2.2 清单文件 `manifest.json` 示例
```json
{
  "format_version": 2,
  "backup_id": "1e8e364849b9",
  "created_at": "2026-10-07T09:40:45.915000",
  "app_name": "math-bank-backend",
  "app_version": "0.1.0",
  "database_filename": "database.db",
  "database_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "database_size_bytes": 413696,
  "media_file_count": 1,
  "media_total_bytes": 27289,
  "media_files": {
    "question_images/example.png": {
      "size_bytes": 27289,
      "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    }
  },
  "description": "每日定时自动备份",
  "retention_days": 30
}
```

历史版本未记录逐文件 SHA256 的备份仍可恢复，但必须具备数据库 SHA256 与大小、媒体数量与总字节数；恢复时仍校验 ZIP CRC、SQLite 完整性和数据库引用。旧包无法检测重新压缩后被替换的同大小媒体，宜尽快创建新版备份。清单校验不证明备份来源可信；只恢复来自可信运维渠道的归档。

---

## 3. 定时自动备份配置

### 3.1 Linux 环境 (Crontab)

使用系统 cron 每天凌晨 02:00 自动执行热备份并清理过期文件：

```bash
# 打开定时任务编辑
crontab -e

# 添加如下任务（以 /opt/math-bank 为安装目录为例）：
0 2 * * * cd /opt/math-bank/backend && .venv/bin/python -m app.cli.backup create --description "每日定时自动备份" >> /var/log/math_bank_backup.log 2>&1
```

### 3.2 Windows 环境 (任务计划程序)

编写批处理脚本 `C:\math-bank\backend\scripts\cron_backup.bat`：
```bat
@echo off
cd /d E:\work\math-lib\backend
.venv\Scripts\python.exe -m app.cli.backup create --description "每日计划任务自动备份"
```
在 Windows 任务计划程序中配置每日 02:00 触发执行该批处理。

---

## 4. 运维 CLI 工具操作指南

在 `backend` 目录下通过命令行直接调度运维功能：

### 4.1 手动创建备份
```bash
python -m app.cli.backup create --description "考前题库封盘备份"
```
输出示例：
```text
正在创建系统数据与媒体完整备份...
备份成功！
文件名: math_bank_backup_20261007_094045_1e8e364849b9.zip
ID: 1e8e364849b9
大小: 35840 字节
数据库 SHA256: 4a1f879b...
媒体文件数: 60
```

### 4.2 查询历史备份
```bash
python -m app.cli.backup list
```
输出示例：
```text
共发现 3 个备份：
文件名                                        | 大小(KB)   | 时间                 | 状态
------------------------------------------------------------------------------------------
math_bank_backup_20261007_094045_1e8e.zip     | 35.0       | 2026-10-07T09:40:45  | valid
math_bank_backup_20261006_020000_8ab1.zip     | 34.8       | 2026-10-06T02:00:00  | valid
math_bank_backup_20261005_020000_92c3.zip     | 34.5       | 2026-10-05T02:00:00  | valid
```

`valid` 表示归档目录和清单结构一致；数据库和媒体正文的完整性在离线恢复时完整校验。

### 4.3 强制保留策略清理
系统在每次生成备份时会自动执行清理；亦可手动触发：
```bash
python -m app.cli.backup cleanup
```
*保留策略规则*：
- 保留最长天数：由 `.env` 的 `BACKUP_RETENTION_DAYS` 配置（默认 30 天）；
- 最大备份数量：由 `.env` 的 `BACKUP_MAX_COUNT` 配置（默认 20 个）；
- 核心保底：**无论任何情况下，始终保留最新的 1 个完整备份**。

### 4.4 从备份执行数据恢复
```bash
python -m app.cli.backup restore math_bank_backup_20261007_094045_1e8e.zip --confirm
```

在运行该命令前，必须按第 6 节停止所有读写该数据库或媒体目录的后端进程及运维任务。`--confirm` 只确认覆盖，不会绕过进程锁。若上一次恢复进程被强制终止，请先运行 `python -m app.cli.backup recover`。

---

## 5. 管理端系统 API 接口说明

所有系统备份 API 仅限管理员；成功创建和删除备份写入 `AuditLog`。实际恢复由离线 CLI 执行，请在维护记录中记下操作者、归档文件名与恢复结果。

| 方法 | 接口路径 | 说明 | 权限 |
|---|---|---|---|
| `POST` | `/api/v1/system/backup` | 创建新备份归档包 | 管理员 |
| `GET` | `/api/v1/system/backups` | 获取历史备份清单列表 | 管理员 |
| `GET` | `/api/v1/system/backups/{filename}/download` | 下载指定的备份 ZIP 包 | 管理员 |
| `POST` | `/api/v1/system/restore` | 保留恢复请求入口；确认及文件名校验通过后返回 `409`，提示离线操作，不覆盖数据 | 管理员 |
| `DELETE` | `/api/v1/system/backups/{filename}` | 安全删除指定备份归档 | 管理员 |

---

## 6. 灾难恢复标准作业程序 (SOP)

### 场景：人为误删题目 / 硬件故障需要还原数据

1. **第 1 步：确认待恢复的目标备份**
   ```bash
   python -m app.cli.backup list
   ```
   定位到发生故障前的最后一个有效备份文件名。

2. **第 2 步：进入维护窗口**
   - 停止所有 Uvicorn 实例、热重载子进程、后台任务及可能写入数据库或媒体的脚本，暂停定时备份、迁移和自动重启。不要关闭 Uvicorn 的 lifespan 功能，也不要删除数据目录旁的 `.lock` 文件。
   - 命令与后端必须使用相同的环境配置及工作目录。SQLite 文件与媒体目录应分别有可写的父目录，数据库、备份目录不可放在媒体目录内，且媒体目录本身不可作为独立挂载点。确保各目标文件系统都能暂存解压后的数据。
   - 进程锁可阻止使用本项目的后端、迁移和备份进程与离线恢复同时访问同一存储；外部 SQLite 客户端、文件同步服务等也必须手工停止。

3. **第 3 步：执行离线恢复**
   ```bash
   python -m app.cli.backup restore math_bank_backup_xxxx.zip --confirm
   ```
   系统在数据库和媒体各自的目标盘上暂存数据，校验归档条目、数据库哈希和完整性、媒体清单及数据库引用。全部通过后才切换 SQLite 文件和整个媒体目录，因此恢复后不会保留归档之外的旧媒体。原库保留在数据库目录下，文件名形如 `math_bank_prerestore_{时间}_{短ID}.db`；如果存在对应的 SQLite 日志文件，也会一同保留。此快照不包含原媒体，需要保留原媒体时应提前单独备份。

4. **第 4 步：处理中断**
   - 正常恢复失败或被 Ctrl+C 中断时，系统会撤销已完成的切换，恢复原数据库和原媒体。
   - 进程被强制终止时，后端拒绝启动以免读到不一致的数据。保持所有服务停止，使用同一配置运行：
     ```bash
     python -m app.cli.backup recover
     ```
     命令会回滚未完成的切换；若切换已经提交，则只清理暂存目录。若命令报错，请保持停服并保留原文件和暂存目录，不要手动混用不同版本的数据库与媒体。

5. **第 5 步：启动服务并验收**
   ```bash
   curl http://127.0.0.1:8000/health/ready
   ```
   确认返回 `{"status": "ready"}` 且数据库和存储检查通过。登录管理端，打开含配图的题目和历史试卷，核对题干、选项配图及试卷导出是否与恢复点一致。
