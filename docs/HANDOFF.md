# 项目 Handoff

> 项目：初中数学题库与学情分析系统  
> 交接日期：2026-10-07  
> 当前阶段：R0-R6 全部完成（系统里程碑最终验收通过，生产运维就绪）
> 默认运行方式：Windows 本地开发环境 + Linux/Docker 生产部署模式

---

## 初中数学题库优化方案

| 使用场景 | 现有问题 | 改动与验收标准 |
|---|---|---|
| 新建题库 | 空库需要教师自行导入目录 | Alembic 升级即获得六册知识树。已有编码、停用状态、题目关联保持原样，重复升级不增加节点。 |
| 在不同库间迁移目录 | 逐行查询并写入来源库父 ID，导入顺序影响结果 | 批量解析编码，按最终层级统一验证。乱序导入仍能还原父子关系，冲突、环路和跨年级关联整批拒绝。 |
| 教师维护 | 选中节点触发重复请求，已停用节点无法从树中找到 | 一次读取目录，在本地按年级、册次和关键词定位。展开和编辑独立，允许恢复停用项。 |
| 筛题、录题和组卷 | 目录选择逻辑分散，长列表难以定位同名项 | 共用可检索的路径选择器，保留主知识点、必含与排除约束。 |
| 首次登录与日常操作 | 首页重复说明流程，手机导航空间不足 | 首页直接进入录题、组卷、班级和分年级目录，统一控件、键盘焦点与移动布局。 |

### 目录口径与升级

按教育部[《义务教育数学课程标准（2022 年版）》](http://www.moe.gov.cn/srcsite/A26/s8001/202204/W020220510531636118932.pdf)第四学段组织数与代数、图形与几何、统计与概率、综合与实践。册次采用常见人教版教学顺序，供教研组调整。课标按学段规定内容，各地区教材的章序、选学内容与教学进度会有差异。录题优先关联具体考点，筛题与组卷按所选节点精确匹配。

在 `backend` 中运行 `alembic upgrade head`，开发模式启动也会自动升级。`0009_junior_math` 按册、章、节、考点分层初始化。回退到上一版时保留目录及教师修改，避免删除已被题目或学情记录引用的数据。日常改名、调整排序或停用均从知识点页完成。

在 `/knowledge/map` 查看使用中的知识图谱。点册次、章、节进入下一级，点击考点查看路径或筛选关联题目。可按名称和编码定位，通过面包屑回到任意上级。图中连线表示目录归属，不表示先修关系。

进入任一主题后，全局定位图会标出当前层级。每行左侧显示名称与同级序号，右侧高亮从册次到考点的分支。点名称返回该层，点同排其他节点切换到相邻主题。每排最多显示当前位置附近的七项。窄屏可收起定位图。

在分支卡片上向上滚轮或双指张开进入该分支，在原始比例下向下滚轮或捏合返回上一级。对准空白处放大可查看细节。点击「复位」恢复当前层的比例和位置。键盘可用 Tab 和回车选择主题，方向键平移，`+`、`-` 缩放，`0` 复位。

### 初始例题库

在 `backend` 执行 `alembic upgrade head`，Docker 后端启动时会执行同一升级。`0010_junior_examples` 提供 529 道考点例题和 36 道综合题。综合题关联多个考点，主考点权重为 60%，其余考点平分 40%。`0011_tiered_practice` 为每个末级考点各增加一道基础、提高、拓展练习，分别对应难度 2、3、4，并在题目上标记层次。空库共预置 2,152 道。

教师可在知识图谱中选中具体考点，点击「查看直接关联题目」，或在题库按题型、难度和知识点筛选。综合题也能从次要考点查到。部分几何、函数和统计题附 SVG 图，教师题目预览与试卷预览均可查看。Word 和支持内嵌图片的 Markdown 阅读器可离线显示这些题图。题库种子标记为 AI 生成、待校对，正式发卷前请核对答案和解析。

已有库升级按知识点编码和层级匹配。考点缺失、改名、移位、停用或上级路径不匹配时，跳过依赖它的整题。已存在的相同题面与选项、已导入的题号均不重复写入。与目录迁移一样，回退版本保留题目、教师修改和既有引用。

### 分享给学生

教师打开图谱选中章节或考点，点击「分享给学生」可预览和复制链接。学生用 `/learn` 免登录浏览全部标准课程，带 `?code=CN-M8B-01` 的链接会直接定位到八年级下册的二次根式。分享链接用于定位，不限制学生浏览其他章节。请使用学生可访问的站点地址，`localhost` 仅在本机有效。

打开末级考点即可查看发行版例题并切换练习层次。学生可先作答，再依次展开提示、过程和答案。公开接口提供随版本发布的标准目录、例题、练习和配图。校本目录、教师编辑后的题库及学情数据由教师版读取。局域网共享方式见[部署文档](DEPLOYMENT.md#同一局域网内访问题库)。

## 1. 当前结论

R0“恢复可运行基线”、R1“认证、授权与 API 契约”、R2“成绩明细与学情闭环”、R3“题库、知识点与媒体完整性”、R4“智能组卷与导出”、R5“LLM、文档导入与向量检索能力”以及 R6“运维、可观测性与灾备收口”已经全部完成，并通过全量自动化测试、端到端全业务闭环测试以及生产构建验收。

R6 落地并验证了工业级本地化系统的运维自愈与数据安全防线：
- **SQLite 原生安全热备份 (`backup_service.py`)**：采用 `sqlite3.Connection.backup()` 在线热导出 API，并发读写时不产生锁冲突或撕裂，严禁直接 cp 规避损坏风险；
- **媒体目录强一致同步归档**：将本地媒体图片与数据库热快照整合归档进单一 ZIP 包，并写入包含 SHA256 校验和与媒体清单的 `manifest.json`；
- **保留策略与自动巡检**：支持保留天数 (`BACKUP_RETENTION_DAYS`) 与最大备份数 (`BACKUP_MAX_COUNT`)，自动巡检清理历史备份，始终保底保留最新 1 个备份；
- **灾难恢复演练通过**：提供 CLI 命令行 (`python -m app.cli.backup`) 与管理端 API；在单元测试中完成真实数据篡改与媒体删除后的无损原子还原演练，并自动生成恢复前快照 `pre_restore_backup` 兜底；
- **分层健康探针**：存活探针 `/health/live`（极轻量进程自检）与就绪探针 `/health/ready`（检查数据库连接、数据/媒体/日志/备份目录可写状态与延迟，故障时返回 503）；保持 `/health` 综合兼容；
- **全链路追踪与耗时**：挂载 `RequestLoggingMiddleware`，透传或生成 `X-Request-ID`，并在响应头返回 `X-Response-Time-Ms` 毫秒耗时；
- **敏感隐私脱敏**：实现 `sanitize_sensitive_data` 过滤器，严格脱敏 Authorization、Token、Cookie、密码及学生身份证等隐私字段。

后端全量 77 项测试全部通过（0 失败，0 警告），Ruff 规范检查零错误；前端 TypeScript 类型检查通过、ESLint 零警告，Next.js 生产构建（21 个页面全部成功）。
系统全阶段 R0-R6 修复与构建任务全部交付收口，具备完整生产部署手册 (`DEPLOYMENT.md`) 与灾备手册 (`BACKUP_RESTORE.md`)。

## 2. 文档优先级

发生冲突时按以下顺序执行：

1. [HANDOFF.md](HANDOFF.md) — 当前交接状态和下一步；
2. [REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) — 修复顺序与验收；
3. [AUDIT_REPORT.md](AUDIT_REPORT.md) — 接管时发现的问题；
4. [PRD.md](PRD.md) — 产品需求；
5. [ARCHITECTURE.md](ARCHITECTURE.md) — 架构决策；
6. [ROADMAP.md](ROADMAP.md) — 原功能规划，仅用于需求追溯。

开发入口：

- [根目录 README](../README.md)
- [后端 README](../backend/README.md)
- [前端 README](../frontend/README.md)

---

## 3. R0 已完成内容

### 3.1 数据库会话

- `backend/app/core/database.py` 已统一为同步 SQLModel Session；
- 普通数据库路由已改为同步 `def`，由 FastAPI 线程池执行；
- 文件上传和 LLM 工作函数保留异步；
- SQLite 连接启用 `foreign_keys=ON` 和 5 秒 busy timeout；
- 旧环境中的 `sqlite+aiosqlite://` URL 会由配置兼容转换为同步 URL。

### 3.2 Alembic

- `backend/alembic/env.py` 不再导入不存在的模型模块；
- 迁移通过 `app.models` 注册完整 metadata；
- SQLite 数据目录不存在时会自动创建；
- `alembic.ini` 已改为兼容 Windows locale 的 ASCII 配置；
- development 模式启动时自动执行 `upgrade head`；
- production 容器启动命令在 Uvicorn 前执行迁移。

### 3.3 Embedding

- 基础迁移不再依赖 sqlite-vec/`vec0`；
- 新增 `backend/app/models/question_embedding.py`；
- `0002_vec_questions` 迁移现在创建 `question_embeddings`；
- 保存向量、维度、模型和更新时间；
- 写入前校验向量维度；
- sqlite-vec 或 pgvector 索引推迟到 R5。

### 3.4 应用启动

- 数据、媒体、日志和导出目录在 `StaticFiles` 挂载前创建；
- 媒体目录使用 `MEDIA_ROOT` 配置，而不是固定路径；
- `.env.example` 已改为可直接复制的纯 dotenv 文件；
- `email-validator` 已加入依赖，认证 schema 可以正常加载。

### 3.5 容器配置

虽然本地不使用 Docker，以下配置已经修正并保留：

- 后端镜像复制应用和 Alembic 后再安装项目；
- 后端容器启动前迁移；
- 前端使用 `npm ci`；
- 前端不再复制不存在的 `public/`；
- 构建阶段注入 `API_PROXY_TARGET=http://backend:8000`；
- Compose 使用 `backend/.env`；
- Compose 健康检查使用 Python 标准库；
- 前后端均有 `.dockerignore`。

这些配置只做过静态/YAML/前端构建验证，没有 Docker Engine 实际构建证据。

### 3.6 回归验证

新增 `backend/tests/test_smoke.py`：

1. 空数据库执行全部 Alembic 迁移；
2. 注册首个管理员；
3. 登录并获得 token；
4. 创建题目；
5. 读取题目。

---

## 4. 已执行验证

### 后端

通过：

```bash
cd backend
.venv\Scripts\alembic.exe -c alembic.ini upgrade head
.venv\Scripts\pytest.exe -q
.venv\Scripts\ruff.exe check --select E9,F,I,W app tests alembic
```

结果：

- 迁移通过：`0001_initial → 0002_vec_questions → 0003_background_tasks → 0004_auth_and_class_access`（当前 head）；
- `pytest`：18 项测试全部通过（涵盖迁移回填、无鉴权 401、首个管理员初始化与二次注册关闭、登录与 `/auth/me`、refresh 轮换与重放防御、禁用用户会话立即失效、管理员专用用户管理、班级/学生/作业对象级权限隔离、伪造操作者字段拒绝、审计日志与 OpenAPI Bearer 契约声明）；
- 基础 Ruff 检查通过（零错误）；
- 实际 Uvicorn 启动通过，`/health` 返回 200；
- 首个管理员注册、二次注册 403 拒绝、登录、刷新轮换及各业务接口鉴权拦截均实际运行验证通过；
- development 模式空库自动迁移通过。

现有警告状态：

- 统一迁移为 `app.core.datetime_utils.utc_now`，Python 3.14 下 1981 项 `datetime.utcnow()` 弃用警告已彻底清零；
- 全量测试套件执行 0 警告、0 失败。
### 前端

通过：

```bash
cd frontend
npm run type-check
npm run lint
npm run build
```

结果：

- `type-check`：通过；
- `lint`：通过（ESLint 9 Flat Config，`--max-warnings=0` 零警告）；
- `build`：生产构建生成 14 个页面全部通过；
- 实际 Chrome 自动化驱动验证：通过（登录表单提交、跳转主页、受保护页面守护拦截、页面刷新后通过 HttpOnly refresh cookie 自动恢复会话，控制台零异常）。

### Docker

未执行。原因是本地没有 Docker Engine，不是当前迭代阻塞项。

---

## 5. 本地启动方式

### 5.1 后端环境

后端已有虚拟环境：

```text
backend/.venv
```

当前检测到的解释器为 Python 3.14.5，满足项目 `>=3.11` 要求。

首次或依赖更新后：

```bat
cd backend
.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

不要覆盖已有 `.env`。如果 `.env` 已经存在，只补充缺失配置。

### 5.2 启动后端

```bat
cd backend
.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

开发模式会自动执行 Alembic 迁移。

验证：

```text
http://127.0.0.1:8000/health
http://127.0.0.1:8000/docs
```

### 5.3 启动前端

另开终端：

```bat
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

前端地址：

```text
http://localhost:3000
```

`.env.local` 推荐只配置：

```dotenv
API_PROXY_TARGET=http://localhost:8000
```

保持 `NEXT_PUBLIC_API_BASE` 为空，浏览器通过 Next.js 同源代理访问后端。

---

## 6. 当前关键文件

| 文件 | 作用 |
|---|---|
| `backend/app/core/database.py` | 同步 Engine、Session、SQLite pragma 和开发迁移 |
| `backend/app/core/security.py` | 密码策略及 access/refresh JWT 签发校验 |
| `backend/app/core/dependencies.py` | 当前用户、角色、班级/学生/作业权限依赖 |
| `backend/app/api/v1/auth.py` | 初始化管理员、登录、refresh 轮换、logout、`/me` |
| `backend/app/models/auth_session.py` | 可撤销、可轮换的登录会话 |
| `backend/app/models/class_.py` | 班级、班级教师和班级学生关联 |
| `backend/alembic/versions/0004_auth_and_class_access.py` | R1 会话与班级教师迁移 |
| `backend/app/schemas/` | 各领域显式 Pydantic 请求/响应契约 |
| `backend/app/services/audit_service.py` | 与业务事务共同提交的显式审计事件 |
| `backend/tests/test_r1_auth_and_authorization.py` | R1 认证、授权、审计和 OpenAPI 回归 |
| `frontend/src/lib/api.ts` | 内存 access token、401 refresh 和统一文件请求 |
| `frontend/src/components/AuthProvider.tsx` | 服务端验证的前端会话状态 |
| `frontend/src/components/AppShell.tsx` | 页面守护、导航和退出 |
| `docs/REMEDIATION_PLAN.md` | R0-R6 修复顺序与验收标准 |

---

## 7. 不可破坏的当前决策

1. MVP 数据库继续使用 SQLite；
2. 数据库 ORM 使用同步 SQLModel Session；
3. LLM 网络调用和耗时工作保持 async；
4. 基础迁移不得依赖 sqlite-vec；
5. 试卷题目继续使用快照；
6. 学生不登录，由教师维护；
7. 不允许客户端提供可信的 `created_by`、`recorded_by`；
8. 班级、学生、作业和任务的数据范围必须由后端权限依赖校验，不能依赖前端隐藏；
9. 不以 Docker 可用性阻塞本地开发；
10. 每个迭代必须以实际运行场景验收。

---

## 8. R0-R6 核心闭环与能力矩阵

| 阶段 | 模块 | 核心能力 | 验收状态 |
|---|---|---|---|
| **R0** | 基础架构 | 同步 SQLModel 会话、Alembic 平滑迁移（空库到 head）、可移植 Embedding 持久化、媒体目录保护 | 已通过 |
| **R1** | 认证与契约 | OAuth2 Bearer + HttpOnly Cookie 会话轮换、首管理员保护、对象级权限隔离、严格 Pydantic 契约与 AuditLog | 已通过 |
| **R2** | 成绩与学情 | 正规每题成绩明细 (`homework_question_results`)、名单快照、Excel 双版本导入、掌握度趋势与薄弱点闭环、针对性练习转作业 | 已通过 |
| **R3** | 题库与媒体 | 题目/小问/多空答案聚合事务写入、Checksum 防重、等价匹配规则、知识点树层级与循环校验、媒体 MD5 去重与引用计数 | 已通过 |
| **R4** | 组卷与导出 | 智能组卷四步拆分引擎 (`plan`→`generate`→`validate`→`persist`)、硬约束与必含知识点 100% 达标、题目微调、Word/Markdown 快照级导出 | 已通过 |
| **R5** | LLM与向量 | 试卷文档提取（Word/PDF/纯文本）、MiniMax 客户端重试与 JSON 容错、长任务自愈状态机、余弦相似度检索平滑降级、双栏切题校对工作台 | 已通过 |
| **R6** | 运维与灾备 | SQLite 安全在线热备份、媒体同步归档、保留策略、原子灾难恢复演练、分层健康探针与请求追踪脱敏 | 已通过 |
| **交付** | 文档与手册 | 修订 PRD、更新 ADR-008/009、校准 Roadmap、发布 DEPLOYMENT.md 与 BACKUP_RESTORE.md | 已通过 |

验证结果（2026-12-01 复审后刷新）：

```text
Alembic: 0007_paper_question_snapshots (head)
pytest: 101 passed（含 2026-12-01 复审新增回归）
Ruff 基础规则: passed (0 errors)
frontend type-check / lint / build: passed（22 个页面全部成功）
端到端闭环: tests/test_e2e_full_cycle.py 全流程通过
灾备恢复演练: tests/test_r6_operations_and_backup.py 验证通过
浏览器实测: 登录/工作台/题库分页筛选/班级名单/按题录分/学情 全链路通过
```

## 9. 2026-12-01 全面复审与修复

### 9.1 依赖与构建（阻断级）

- **sqlmodel 封顶 `<0.0.45`、sqlalchemy 封顶 `<2.1`**：sqlmodel 0.0.45 起 `datetime` 字段默认强制时区感知（UTCDateTime），与本项目 naive UTC（`utc_now()`）存储约定冲突，全新环境 `pip install` 直接打挂 63 项测试。已在 `pyproject.toml` 注明升级前提（全量改 `NaiveDatetime` 注解）。
- **Next 代理尾斜杠死循环**：Next 15.5 默认把 `/api/v1/questions/` 308 到无斜杠，FastAPI 又 307 回带斜杠且 Location 指向后端端口，浏览器全部列表接口 Failed to fetch。修复：`skipTrailingSlashRedirect: true` + 重写规则先匹配带斜杠形式并在 destination 原样补回。
- **测试会话隔离**：`conftest.py` 将 `SessionLocal`（含 `llm.py` 模块级引用）一并指向测试引擎，BackgroundTasks 工作函数不再误连真实文件库。

### 9.2 后端业务修复

- 试卷导出改为读取逐题结构化快照（`details_snapshot`：小问/多空答案/题型/知识点）+ `paper_question_media` 媒体引用表（迁移 0007，媒体删除保护扩展到试卷引用；旧卷不回填、按历史文本快照导出）；
- 录分与 Excel 导入统一「本次明细全集替换」语义，杜绝漏题残留旧明细、空提交静默写零分；`teacher_comment` 省略时保留；
- 学情重算清理失效聚合与薄弱点、班级统计口径修正、针对性出题保底 80% 命中；
- 组卷约束校验（题型/难度/分值合法性、必含知识点在替换时保持达标）、题目列表稳定排序（created_at, id）；
- 停用学生禁止加入班级（422）、Excel 学生导入逐列结构化报错并尊重 `class_id`。

### 9.3 前端 UI/易用性

- 全局视觉重构：青绿主色、侧栏工作台布局（移动端网格导航降级）、登录页卡片化 + 标签/自动填充、可访问性（focus-visible、aria-current、role=status/alert、跳转链接）；
- 题库页：真实分页（20/页，此前固定 limit=50 且无翻页入口）、筛选带标签与清空、知识点加载失败可见可重试；
- 班级名单：班主任此前误显示「教师列表第一项」，改为读取 `head_teacher_id` 真实渲染，可选教师列表过滤停用账号并支持重试；
- 录分页：草稿脏标记 + 撤销、按题明细自动汇总只读总分、批量保存逐行报错不再吞失败报成功、Excel 导入前提示丢弃未保存草稿；
- 会话：logout 期间不再被守护重定向弹回、`next` 回跳做同源校验。

## 日常使用与运维变更

- **升级**：先做备份，在后端执行 `alembic upgrade head`；`0008_import_embedding_tasks` 用于持久化批次幂等信息。仅升级前端不足以启用新版入库流程。
- **试卷与作业**：首次下发后，原卷作为该次作业的评分依据保留。需要调题或改分时，从试卷详情复制为新草稿，不覆盖原卷。
- **学生与作业下发**：学生列表支持翻页；下发时可搜索试卷并翻页选择旧卷。
- **批量入库与查重**：校对入库与向量计算分开，题目先可用，相似题须等对应模型的向量生成。不同模型的历史向量不互相比对；更换模型后应按需补算。
- **已有题目重新打标**：在编辑页生成 AI 建议后，教师选择要应用的题型、难度、标签和知识点。只生成建议不会改题；标签与正式知识点按需追加，不会清除人工标注，也不会新建知识点或重设已有权重。
- **备份与恢复**：先校验媒体清单，再发布备份。恢复须进入维护窗口；当前操作步骤及旧版本备份的适用条件以 [BACKUP_RESTORE.md](BACKUP_RESTORE.md) 为准。上文 R0–R6 的测试数量和版本号是历史验收记录。

## 10. 接手后的第一条命令

```bat
cd backend
.venv\Scripts\python.exe -m pytest -q
```

前端生产验证：

```bat
cd frontend
npm run type-check && npm run lint && npm run build
```
