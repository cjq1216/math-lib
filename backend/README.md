# 后端开发说明

FastAPI 后端，负责认证、题库、知识点、媒体、组卷、班级学生、作业成绩、学情分析和 LLM 任务。

> 当前状态：**R0 至 R6 全量迭代修复已全部完成**，77 项自动化测试全部通过，具备完整认证授权、试卷切题、智能组卷、成绩录入、学情闭环、向量检索、安全热备份与灾难恢复能力。

## 技术栈

- Python 3.11+
- FastAPI
- SQLModel / SQLAlchemy
- Alembic
- SQLite 同步 Session
- openpyxl
- python-jose / passlib / bcrypt
- httpx
- loguru

## 目录结构

```text
backend/
├── app/
│   ├── main.py                 # FastAPI 入口和生命周期
│   ├── api/v1/                # API 路由
│   ├── core/
│   │   ├── config.py          # 环境配置
│   │   ├── database.py        # Engine 与 Session
│   │   └── security.py        # JWT 与密码哈希
│   ├── models/                # SQLModel 表模型
│   ├── schemas/               # Pydantic 请求/响应模型
│   └── services/
│       ├── paper_generator.py # 智能组卷
│       ├── analytics_service.py
│       ├── task_service.py
│       ├── llm_client.py
│       └── llm_service.py
├── alembic/
│   ├── env.py
│   └── versions/
├── alembic.ini
├── pyproject.toml
└── Dockerfile
```

## API 模块

| 模块 | 路径 | 当前说明 |
|---|---|---|
| 认证 | `/api/v1/auth` | 首个管理员初始化、登录、refresh 轮换、logout、当前用户 |
| 用户 | `/api/v1/users` | 管理员专用的用户创建、更新和禁用 |
| 题目 | `/api/v1/questions` | CRUD、筛选、知识点、小问、聚合写入校验 |
| 知识点 | `/api/v1/knowledge` | 树状与平铺列表、年级继承、循环校验 |
| 媒体 | `/api/v1/media` | MD5 去重上传、列表、删除与多对多题目关联 |
| 试卷 | `/api/v1/papers` | CRUD、组卷引擎、微调、Markdown/Word 快照导出 |
| 班级 | `/api/v1/classes` | 班级维护、教师关联与学生名单管理 |
| 学生 | `/api/v1/students` | 基础管理和 Excel 批量导入 |
| 作业 | `/api/v1/homework` | 下发名单快照、双版本 Excel 导入与每题成绩明细 |
| 学情 | `/api/v1/analytics` | 掌握度趋势、薄弱点 Top 5、针对性练习生成 |
| LLM | `/api/v1/llm` | Word/PDF 文档提取、切题、生成待确认的打标建议、向量生成与相似题检索 |
| 系统运维 | `/api/v1/system` | SQLite 热备份、清单校验与保留策略；恢复须停服后使用 CLI |

已有题目的 `POST /api/v1/llm/tag` 只生成建议，不修改题库。教师确认后调用 `POST /api/v1/questions/{id}/apply-suggestions`，仅提交选中的 `question_type`、`difficulty`、`tags`、`knowledge_point_ids`；标签与正式知识点去重追加，保留已有关系的主次和权重。

## 环境配置

配置类位于 `app/core/config.py`，通过环境变量或 `.env` 注入。

主要变量：

| 变量 | 默认值/说明 |
|---|---|
| `APP_ENV` | `development` |
| `APP_DEBUG` | `true` |
| `DATABASE_URL` | `sqlite:///./data/math_bank.db` |
| `JWT_SECRET_KEY` | 生产环境必须替换 |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | access token 生命周期 |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | refresh token 生命周期 |
| `AUTH_REFRESH_COOKIE_NAME` | HttpOnly refresh cookie 名称 |
| `AUTH_COOKIE_SAMESITE` | refresh cookie SameSite 策略 |
| `AUTH_COOKIE_SECURE` | 是否强制 refresh cookie 仅 HTTPS；production 始终启用 |
| `MEDIA_ROOT` | `./data/images` |
| `MEDIA_BASE_URL` | 媒体公开地址 |
| `MINIMAX_API_KEY` / `MINIMAX_BASE_URL` / `MINIMAX_MODEL` | 对话密钥、API 根地址和模型 ID（已实测 `MiniMax-M3.1-Flash`） |
| `EMBEDDING_PROTOCOL` / `EMBEDDING_MODEL` | 默认 `openai` / `bge-m3`；原生 MiniMax 设 `minimax_native` / `embo-01` |
| `MINIMAX_GROUP_ID` | 原生向量必填；与对话共用 `MINIMAX_API_KEY`，不读取独立的 `EMBEDDING_API_KEY` |
| `CORS_ORIGINS` | 允许的前端来源 |

`.env.example` 已在 R0 改为可直接复制的纯 dotenv 模板。

## 安装与运行

预期本地开发流程：

```bash
python -m venv .venv
```

Windows：

```bash
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Linux/macOS：

```bash
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

服务地址：

- API：`http://localhost:8000`
- OpenAPI：`http://localhost:8000/docs`
- 健康检查：`http://localhost:8000/health`

本地启动链路已通过空库迁移、实际服务启动和重启持久化验证。

## 数据库与迁移

### 迁移命令

```bash
alembic current
alembic upgrade head
alembic downgrade -1
```

生成迁移前必须：

1. 导入所有 SQLModel 表模型；
2. 检查生成脚本，不直接接受自动生成结果；
3. 从空数据库执行到 head；
4. 使用已有开发数据执行升级；
5. 验证必要唯一约束、索引和外键。

### R0 状态

已完成：

- 数据库统一为同步 SQLModel Session；
- Alembic 模型导入和空目录迁移修复；
- sqlite-vec 从基础迁移解耦；
- SQLite 外键和 busy timeout 启用；
- production 容器增加启动前迁移；
- 增加空库迁移及核心 API 回归测试。

后续迭代仍需处理：

- 关联表和聚合表的组合唯一约束；
- 认证授权和对象级数据隔离；
- 每题成绩正规化；
- API schema 和事务边界统一。

## 数据模型边界

当前主要聚合：

- 题目：`Question`、`SubQuestion`、`QuestionAnswer`、`QuestionKnowledge`
- 试卷：`Paper`、`PaperQuestion`，试卷题目保存快照
- 班级学生：`Class`、`ClassTeacher`、`ClassStudent`、`Student`
- 作业成绩：`Homework`、`HomeworkResult`
- 学情：`StudentKPStats`、`WeakPoint`
- 媒体：`MediaResource`、`QuestionMedia`
- 任务：`BackgroundTask`
- 认证会话：`AuthSession`，保存 refresh token 轮换与撤销状态

R2 将新增正规每题成绩明细，替换依赖 `result_detail JSON` 的核心统计路径。

## 认证与授权

R1 已实现统一依赖：

```text
get_current_user
require_admin
require_teacher_or_admin
require_class_access
require_student_access
```

浏览器会话使用短期 Bearer access token 与 HttpOnly refresh cookie。`auth_sessions` 保存当前 refresh `jti`，刷新时轮换，旧 token 重放会撤销该会话；logout 和用户禁用也会撤销会话。授权角色始终以数据库中的当前用户为准。

禁止：

- 从 payload 接受可信 `created_by` 或 `recorded_by`；
- 仅靠前端隐藏按钮实现权限；
- 公开注册第二个及后续用户；
- 教师访问非所属班级和学生；
- 使用客户端提供的知识点列表直接生成学情统计。

## API 开发约定

- 请求和响应必须使用 Pydantic schema；
- 禁止新接口使用裸 `payload: dict`；
- PATCH 只能更新白名单字段；
- 业务错误返回稳定错误码和字段结构；
- 事务边界由请求级工作单元或 application service 管理；
- service 不应无规则地自行 commit；
- 列表接口必须有分页上限；
- 导入接口返回 `{row, column, code, message}` 结构化错误；
- 所有写接口从认证上下文记录操作者。

## LLM 与后台任务

LLM 网络调用应保持异步，但数据库任务状态使用统一 Session 工厂。

任务状态规划：

```text
pending
running
success
partial_success
failed
cancelled
```

要求：

- 失败不能伪装为 success；
- 分段失败必须保留错误信息；
- MiniMax 到 Ollama 的兜底仅处理可重试错误；
- 输出必须通过 schema 校验；
- 进程重启后遗留任务必须恢复或明确失败；
- Embedding 能力不可阻断基础数据库迁移和启动。

## 验证

当前验证命令：

```bash
ruff check --select E9,F,I,W app tests alembic
pytest
alembic upgrade head
```
以上命令已在本地全部通过：Alembic 迁移至 head，pytest 77 项全量通过（0 失败，0 警告），基础 Ruff 检查通过（0 错误）。
核心 smoke：

```text
空数据库
  → 迁移
  → 初始化管理员并关闭公开注册
  → 登录并获取 access token / refresh cookie
  → /auth/me
  → refresh 轮换与浏览器刷新恢复
  → 管理员创建教师
  → 教师班级/学生对象权限隔离
  → 创建题目/作业并验证可信操作者和审计
```

后续高风险逻辑需要行为级测试：

- 组卷硬约束和不可满足诊断；
- 每题成绩汇总；
- 薄弱点生成和解除；
- Excel 得分版/对错版幂等导入；
- 多空答案等价匹配。

## 相关文档

- [项目 Handoff](../docs/HANDOFF.md)
- [产品需求](../docs/PRD.md)
- [架构设计](../docs/ARCHITECTURE.md)
- [接管调研报告](../docs/AUDIT_REPORT.md)
- [优化修复计划](../docs/REMEDIATION_PLAN.md)
