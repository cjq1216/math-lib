# 数学题库与学情分析系统

面向培训机构数学教研组的本地化题库、智能组卷与学情分析系统。

> 当前状态：**R0 至 R6 全量迭代修复已全部完成并通过端到端验收**，系统具备完整题库、智能组卷、作业下发、成绩导入、学情分析、Word/PDF 提取切题、纯线上向量检索、SQLite 安全热备份、分层健康探针与灾难恢复能力，进入生产运维就绪状态。
## 项目目标

系统围绕以下业务闭环建设：

```text
题目入库
  → 知识点与难度标注
  → 智能组卷
  → 下发班级作业
  → 录入每题成绩
  → 分析学生/班级学情
  → 根据薄弱知识点生成练习
```

目标用户：

- 机构管理员：管理教师、系统配置和全局数据；
- 教师：维护题库、班级、作业和学情；
- 学生：MVP 不登录，由教师维护信息和作答结果。

## 当前接管结论

已经具备：

- FastAPI、SQLModel、Alembic 后端结构；
- Next.js 15、React 19、Tailwind CSS 前端；
- 题目、知识点、试卷、班级、作业和学情领域模型；
- 主要前端页面和 API 路由骨架；
- KaTeX 公式渲染；
- 智能组卷、LLM 任务和学情聚合的初步实现；
- OAuth2 Bearer access token、HttpOnly refresh cookie 轮换与可撤销会话；
- 管理员/教师角色授权、班级教师关联以及班级/学生对象级隔离；
- 主要 API 的显式 Pydantic 契约、可信操作者注入和审计日志；
- 前端服务端会话验证、受保护页面守护和 401 自动刷新。

已完成全链路闭环能力：

- **R0（运行基线）**：统一同步 SQLModel 会话、解耦 sqlite-vec、平滑 Alembic 迁移、健全目录与启动机制；
- **R1（认证与授权）**：首管理员保护、双轨 Token 会话与轮换、后端对象级数据隔离、AuditLog 审计追踪；
- **R2（成绩与学情）**：正规每题成绩明细 (`homework_question_results`)、名单快照、双版本 Excel 导入与错误定位、加权选题与薄弱点闭环；
- **R3（题库与媒体）**：题目/小问/多空答案聚合写入、Checksum 防重、知识点层级与无环校验、媒体 MD5 去重与引用计数；
- **R4（组卷与导出）**：组卷四步拆分引擎 (`plan`→`generate`→`validate`→`persist`)、硬约束 100% 达标、Markdown 与 Word 快照级完整导出；
- **R5（LLM 与向量）**：Word/矢量 PDF 提取解析引擎、纯线上 LLM/向量架构、任务自愈状态机、双栏切题校对工作台 (`/questions/import`)；
- **R6（运维与灾备）**：SQLite 原生安全热备份 (`sqlite3.backup`)、媒体同步归档、保留策略、原子灾难恢复演练通过、分层健康探针 (`/health/live`, `/health/ready`)、全链路 Request-ID 追踪与敏感数据脱敏过滤器。
完整证据和修复顺序：

- [项目接管调研报告](docs/AUDIT_REPORT.md)
- [优化修复迭代计划](docs/REMEDIATION_PLAN.md)

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.11+、FastAPI、SQLModel、Alembic |
| 数据库 | SQLite（向量存 `question_embeddings` 表、在线余弦计算，ADR-006；可切换 PostgreSQL） |
| 认证 | OAuth2 Bearer access token、HttpOnly refresh cookie、可撤销会话与对象级授权 |
| LLM | MiniMax、Ollama |
| 前端 | Next.js 15、React 19、TypeScript、Tailwind CSS |
| 数学公式 | KaTeX |
| Excel | openpyxl |
| 部署 | Docker Compose |

## 目录结构

```text
math-lib/
├── backend/                    # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/            # HTTP 路由
│   │   ├── core/              # 配置、数据库、安全
│   │   ├── models/            # SQLModel 数据模型
│   │   ├── schemas/           # Pydantic 请求/响应模型
│   │   └── services/          # 组卷、学情、LLM、任务服务
│   ├── alembic/               # 数据库迁移
│   ├── pyproject.toml
│   └── README.md
├── frontend/                   # Next.js 前端
│   ├── src/app/               # App Router 页面
│   ├── src/components/        # 共享组件
│   ├── src/lib/               # API 客户端和共享类型
│   └── README.md
├── docs/
│   ├── HANDOFF.md             # 当前交接状态（最高优先级）
│   ├── PRD.md                 # 产品需求
│   ├── ARCHITECTURE.md        # 原架构设计
│   ├── ROADMAP.md             # 原功能路线图
│   ├── AUDIT_REPORT.md        # 接管调研结论
│   ├── REMEDIATION_PLAN.md    # 修复执行计划
│   ├── DEPLOYMENT.md          # 部署与运维手册
│   └── BACKUP_RESTORE.md      # 备份与灾难恢复手册
├── docker-compose.yml
├── start.bat
└── start.sh
```

## 页面与 API

主要前端页面：

| 页面 | 路径 |
|---|---|
| 登录 | `/login` |
| 题库 | `/questions` |
| 新建/编辑题目 | `/questions/new`、`/questions/[id]/edit` |
| 知识点 | `/knowledge` |
| 学生只读图谱 | `/learn`，无需登录。打开末级考点可做例题和三层练习，按需查看提示、解析及答案。教师可在图谱中复制当前主题的分享链接。 |
| 知识图谱 | `/knowledge/map`，升级至 `0009_junior_math` 自动初始化六册目录，见[方案与使用说明](docs/HANDOFF.md#初中数学题库优化方案) |
| 初始题库 | 升级至 `0011_tiered_practice` 后，空库预置 529 道例题、36 道综合题和 1,587 道分层练习。教师可在 `/questions` 按考点筛选和校对，详见[题库说明](docs/HANDOFF.md#初始例题库)。 |
| 试卷与智能组卷 | `/papers`、`/papers/generate` |
| 班级与学生 | `/classes`、`/classes/[id]` |
| 作业 | `/homework`、`/homework/[id]` |
| 学情分析 | `/analytics`、`/analytics/students/[id]` |

主要 API 前缀：

| 模块 | 前缀 |
|---|---|
| 认证 | `/api/v1/auth` |
| 用户 | `/api/v1/users` |
| 题目 | `/api/v1/questions` |
| 知识点 | `/api/v1/knowledge` |
| 媒体 | `/api/v1/media` |
| 试卷 | `/api/v1/papers` |
| 班级 | `/api/v1/classes` |
| 学生 | `/api/v1/students` |
| 作业 | `/api/v1/homework` |
| 学情 | `/api/v1/analytics` |
| LLM 任务 | `/api/v1/llm` |

## 本地开发

### 前端

当前前端可以独立完成类型检查和生产构建：

```bash
cd frontend
npm install
copy .env.example .env.local   # Linux/macOS 用 cp；推荐只设 API_PROXY_TARGET
npm run type-check
npm run build
npm run dev
```

默认访问：`http://localhost:3000`。

### 后端

后端依赖 Python 3.11+。预期开发命令如下：

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Linux/macOS 激活虚拟环境：

```bash
source .venv/bin/activate
```

默认访问：

- API：`http://localhost:8000`
- OpenAPI：`http://localhost:8000/docs`
- 健康检查：`http://localhost:8000/health`

本地后端已通过空库迁移、实际启动、注册、登录、题目创建/读取和重启持久化验证。

## 生产部署

> 完整运维手册：[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)；备份与灾备：[docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md)。本节给出部署拓扑、两条标准路径与环境配置速查。

### 部署拓扑

```text
浏览器（教师/管理员）
  └─ HTTPS 反向代理（Nginx/Caddy，可选）
       └─ Next.js 前端 :3000
            ├─ /api/v1/*  同源代理 → FastAPI 后端 :8000
            └─ /static/*  同源代理 → 媒体文件
                              ├─ SQLite：data/math_bank.db
                              └─ 媒体目录：data/images/
```

API 与静态文件代理由前端 `next.config.ts` 完成，浏览器只访问前端端口，**无需配置 CORS**。若反向代理直转后端，务必保留 `/api/v1` 前缀与 URL 尾斜杠（后端路由以斜杠结尾）。

### 路径 A：Docker Compose（推荐）

本机多项目共用 Nginx 时，按[本机共享入口](docs/DEPLOYMENT.md#本机共享入口)部署。教师工作台使用 `http://math.localhost/`，学生只读图谱使用 `http://math.localhost/learn`。下面是直接发布前后端端口的独立部署方式。

```bash
# 1. 准备后端环境文件（.env 不入库）
cd backend
cp .env.example .env
# 必改：JWT_SECRET_KEY（≥32 位随机串）；使用 AI 切题/打标时补 MINIMAX_API_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"

# 2. 根目录一键起
cd ..
docker compose up -d --build

# 3. 验证
curl http://localhost:8000/health/ready   # 期望 200
# 浏览器打开 http://localhost:3000 → 注册首个管理员
```

数据全部持久化在 `backend/data/` 绑定挂载（数据库、媒体、日志、备份）；镜像启动命令自动执行 `alembic upgrade head`，升级镜像即完成迁移。

### 路径 B：Linux 裸进程（systemd + PM2）

1. 后端：venv 安装依赖 → 配置 `.env` → systemd 托管。注意两点硬性要求：
   - **启动前必须手动 `alembic upgrade head`**（`APP_ENV=production` 时应用不会自动迁移）；
   - **`--workers 1` 单进程**：切题/打标/向量等后台任务在进程内执行，且每个进程启动时会把「运行中」任务自愈标记为失败——多 worker 会误杀其他进程正在跑的任务。
2. 前端：`npm ci && npm run build` → `pm2 start npm --name math-bank-frontend -- start`。
3. 反向代理：全部流量转发到前端 3000 端口即可（见 DEPLOYMENT.md §4 的单元文件与 Caddyfile）。

### 路径 C：离线镜像包（服务器无源码、无外网时推荐）

上传本次的 `math-bank-deploy-*.tar`、同名 `.tar.sha256` 和 `docs/DEPLOYMENT.md`。在服务器上先验证 SHA256 校验和、解外层包，再配置 `backend.env` 并运行 `deploy.sh` 导入内层镜像。升级必须先备份，保留原 Compose 项目名和数据卷。

完整操作见 [DEPLOYMENT.md §7](docs/DEPLOYMENT.md#7-从离线-tar-包部署到-docker-服务器)。

### 环境变量速查

后端（`backend/.env`，全量清单见 `backend/.env.example`）：

| 变量 | 默认 | 生产必改 | 说明 |
|---|---|---|---|
| `APP_ENV` | `development` | ✅ `production` | production 关闭启动自动迁移，需自行执行 Alembic |
| `APP_DEBUG` | `true` | ✅ `false` | `false` 时自动关闭 `/docs`、`/redoc` |
| `JWT_SECRET_KEY` | dev 占位 | ✅ 必须 | ≥32 位随机串；泄露等于可伪造任意登录态 |
| `AUTH_COOKIE_SECURE` | `false` | ✅ HTTPS 部署时 `true` | refresh cookie 仅经 HTTPS 传输 |
| `AUTH_COOKIE_SAMESITE` | `lax` | 一般不改 | 同源部署 `lax` 即可 |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | 可选 | access token 有效期 |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `30` | 可选 | 登录会话有效期 |
| `DATABASE_URL` | `sqlite:///./data/math_bank.db` | 可选 | 切 PostgreSQL 需安装 `psycopg` |
| `MEDIA_ROOT` | `./data/images` | 可选 | 媒体落盘目录，必须持久化并纳入备份 |
| `MEDIA_BASE_URL` | `http://localhost:8000/static` | ✅ 反代场景 | 同源代理部署建议改为 `/static` |
| `MINIMAX_API_KEY` / `MINIMAX_BASE_URL` / `MINIMAX_MODEL` | 空 / MiniMax 官方地址 / 后端默认模型 | 使用 AI 时按供应商配置 | 切题和自动打标；官方接口已验证 `MiniMax-M3.1-Flash` |
| `EMBEDDING_PROTOCOL` / `EMBEDDING_MODEL` / `MINIMAX_GROUP_ID` | `openai` / `bge-m3` / 空 | 官方原生模式改为 `minimax_native` / `embo-01` / 账号组 ID | 原生模式和对话共用 `MINIMAX_API_KEY`，生成 1536 维向量 |
| `LOG_LEVEL` / `LOG_FILE` | `INFO` / `./data/logs/app.log` | 可选 | 文件日志仅 production 写入 |
| `BACKUP_DIR` / `BACKUP_RETENTION_DAYS` / `BACKUP_MAX_COUNT` | `./data/backups` / `30` / `20` | 可选 | 热备份目录与保留策略 |
| `CORS_ORIGINS` | localhost:3000 | 仅直连时 | 走同源代理不需要；前端设了 `NEXT_PUBLIC_API_BASE` 直连时必须包含该来源 |

前端（`frontend/.env.local` 开发 / `.env.production` 生产）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `API_PROXY_TARGET` | `http://localhost:8000` | 服务端代理目标（next.config 读取，不暴露给浏览器）；Docker 内网为 `http://backend:8000`，compose 已注入 |
| `NEXT_PUBLIC_API_BASE` | 空 | 建议留空走同源代理；填写则浏览器直连后端，须同步配置后端 `CORS_ORIGINS` 并处理 Cookie 域 |

### 首次启动清单

1. `GET /health/ready` 返回 200（校验数据库连接与数据/媒体/日志/备份目录可写）；
2. 打开 `/login`：空库时自动显示「创建首个管理员账号」表单；注册成功后公开注册接口**永久关闭**，后续账号由管理员在「用户管理」创建；
3. 登录跑通最小闭环：录 5～10 题 → 智能组卷 → 建班下发 → 录分 → 查看学情；
4. 配置每日热备份计划任务（`python -m app.cli.backup create`，见 BACKUP_RESTORE.md）；
5. 监控系统接入 `/health/live`（存活，10s 级）与 `/health/ready`（就绪，分钟级）。

### 升级与回滚

- 升级前：执行一次热备份（严禁直接 cp 运行中的 SQLite 文件）；
- 升级后：先跑 `alembic upgrade head` 再启动新版本（Docker 镜像自动执行）；
- 回滚：代码回退 + `alembic downgrade -1`（先确认迁移可逆）；数据损坏时，按[灾备手册](docs/BACKUP_RESTORE.md)停写并恢复配套的数据库和媒体，不要在线覆盖 SQLite。

## 验证状态

已验证：

```bash
cd backend
alembic upgrade head
pytest

cd ../frontend
npm run type-check
npm run lint
npm run build
```

上一轮全量验收基线（以下版本与数量为当时记录，不代表当前迁移 head）：

- Alembic 迁移执行到 head（`0007_paper_question_snapshots`），空库升级实测通过；
- 后端测试全量通过：`pytest` 101 项测试 100% 通过（0 失败），覆盖全链路业务端到端 (`test_e2e_full_cycle.py`) 与灾备运维演练 (`test_r6_operations_and_backup.py`)；
- 依赖版本已在 `pyproject.toml` 封顶（sqlmodel <0.0.45、sqlalchemy <2.1），全新环境安装即可复现全绿；
- 代码规范检查：Ruff 基础检查通过（0 错误）；
- 前端质量：TypeScript 类型检查通过（0 错误）、ESLint 检查通过（0 警告）、生产构建全部 22 个页面成功；
- Chrome 自动化实测：登录/工作台/题库分页筛选/班级名单/按题录分/学情分析全链路通过（含移动端视口）；
- 生产运维手册：已交付 [部署与运维手册](docs/DEPLOYMENT.md) 与 [备份、保留与灾难恢复手册](docs/BACKUP_RESTORE.md)。
## 文档优先级

发生冲突时按以下顺序执行：

1. [项目 Handoff](docs/HANDOFF.md)
2. [优化修复迭代计划](docs/REMEDIATION_PLAN.md)
3. [项目接管调研报告](docs/AUDIT_REPORT.md)
4. [产品需求文档](docs/PRD.md)
5. [架构设计文档](docs/ARCHITECTURE.md)
6. [原 Roadmap](docs/ROADMAP.md)

Roadmap 中已勾选的项目目前只表示“已有实现痕迹”，必须通过修复计划定义的验收后才视为真正完成。

## 开发原则

- 正确性和数据完整性优先于功能数量；
- 先打通真实业务闭环，再增加 AI、OCR 和看板；
- 不保留占位接口、假成功消息和误导性按钮；
- 数据库变更必须有 Alembic 迁移；
- 认证用户、审计字段和统计字段由服务端产生；
- 每个迭代必须以实际运行场景作为完成证据；
- 题目与已生成试卷继续使用快照隔离历史内容。

## License

MIT
