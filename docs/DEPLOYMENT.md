# 部署与运维手册 (DEPLOYMENT.md)

> 系统：初中数学题库与学情分析系统  
> 版本：v1.3 (2026-12-01 复审修订：修正 Caddy `handle_path` 剥前缀导致 API 全量 404、systemd 多 worker 误杀后台任务、production 缺失启动前迁移三处配置错误)  
> 适用环境：Windows 10/11 本地开发、Linux (Ubuntu/Debian) 生产服务器、Docker 容器化部署

---

## 1. 架构与运行拓扑

```
                            [客户端浏览器 (教师/管理员)]
                                         │
                                         ▼ HTTPS / HTTP (端口 80/443 或 3000)
                     ┌───────────────────────────────────────┐
                     │     反向代理 (Caddy / Nginx / Next.js)  │
                     └───────────────────┬───────────────────┘
                                         │ 同源转发 /api/v1/ & /static/
                                         ▼
                     ┌───────────────────────────────────────┐
                     │          FastAPI 后端服务 (端口 8000)   │
                     │  - 同步 SQLModel Session (线程池调度)    │
                     │  - Request ID 链路追踪与脱敏日志         │
                     │  - MiniMax 线上 LLM 客户端              │
                     └──────────┬─────────────────┬──────────┘
                                │                 │
                                ▼                 ▼
                     ┌──────────────────┐ ┌──────────────────┐
                     │ SQLite 数据库     │ │ 本地媒体文件存储  │
                     │ data/math_bank.db│ │ data/images/     │
                     └──────────────────┘ └──────────────────┘
```

---

## 2. 软硬件环境要求

| 组件 | 最低配置 | 推荐配置 | 说明 |
|---|---|---|---|
| **操作系统** | Windows 10 / Ubuntu 22.04 LTS | Ubuntu 22.04 LTS / Windows 11 | 支持跨平台 |
| **CPU / 内存** | 2 核 CPU / 4GB RAM | 4 核 CPU / 8GB RAM | 零本地模型权重负担，轻量高效 |
| **磁盘空间** | 10 GB SSD 可用空间 | 50 GB SSD 可用空间 | 满足万道题目与媒体归档 |
| **Python** | Python >= 3.11 | Python 3.11 - 3.14 | 后端开发与运行环境 |
| **Node.js** | Node.js >= 18.18 | Node.js >= 20 LTS | 前端构建与 SSR 渲染 |

---

## 3. 本地开发与单机快速部署

### 3.1 后端服务部署

1. **进入后端目录并创建虚拟环境**：
   ```bash
   cd backend
   python -m venv .venv
   ```

2. **激活虚拟环境**：
   - Windows: `.venv\Scripts\activate`
   - Linux / macOS: `source .venv/bin/activate`

3. **安装依赖**：
   ```bash
   pip install -e ".[dev]"
   ```

4. **初始化环境配置**：
   ```bash
   # Windows
   copy .env.example .env
   # Linux / macOS
   cp .env.example .env
   ```
   *根据实际需要编辑 `.env` 中的 `MINIMAX_API_KEY`。*

5. **执行数据库平滑迁移**：
   ```bash
   alembic upgrade head
   ```

6. **启动后端服务**：
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   *服务健康检查*：`curl http://127.0.0.1:8000/health/ready`

---

### 3.2 前端服务部署

1. **进入前端目录并安装依赖**：
   ```bash
   cd frontend
   npm install
   ```

2. **配置反向代理目标**：
   ```bash
   # Windows
   copy .env.example .env.local
   # Linux / macOS
   cp .env.example .env.local
   ```
   确保 `.env.local` 包含：
   ```dotenv
   API_PROXY_TARGET=http://localhost:8000
   NEXT_PUBLIC_API_BASE=
   ```

3. **生产构建与启动**：
   ```bash
   npm run build
   npm run start
   ```
   *开发模式*：`npm run dev`（访问 `http://localhost:3000`）

---

## 4. 生产环境部署 (Linux + Systemd / PM2)

### 4.1 后端 Systemd 服务托管

创建 `/etc/systemd/system/math-bank-backend.service`：

```ini
[Unit]
Description=Math Bank Backend Service
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/math-bank/backend
# production 模式应用不会自动迁移，必须在启动前显式升级到 head
ExecStartPre=/opt/math-bank/backend/.venv/bin/alembic upgrade head
# 必须单 worker：切题/打标/向量等 BackgroundTasks 在进程内执行，
# 且每个进程启动时会把「运行中」的遗留任务自愈标记为失败；
# 多 worker 会误杀其他进程正在执行的任务。
ExecStart=/opt/math-bank/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=5
EnvironmentFile=/opt/math-bank/backend/.env

[Install]
WantedBy=multi-user.target
```

启动并启用开机自启：
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now math-bank-backend
sudo systemctl status math-bank-backend
```

### 4.2 前端 PM2 托管

```bash
cd /opt/math-bank/frontend
npm run build
pm2 start npm --name "math-bank-frontend" -- start
pm2 save
pm2 startup
```

### 4.3 Caddy 反向代理与 HTTPS 配置

在 `/etc/caddy/Caddyfile` 中配置：

```caddy
exam.your-institution.com {
    encode gzip zstd

    # 全部流量交给前端：Next.js 已内置 /api/v1/* 与 /static/* 的同源代理
    # （next.config.ts，rewrite 保留尾斜杠），浏览器无需 CORS、Cookie 天然同源。
    reverse_proxy 127.0.0.1:3000

    log {
        output file /var/log/caddy/math_bank_access.log
    }
}
```

> **警告**：不要用 `handle_path /api/v1/*` 把 API 流量直转后端——`handle_path` 会剥掉 `/api/v1` 前缀，而后端路由全部挂载在 `/api/v1` 之下，将导致所有接口 404。如确需直转（例如独立域名），必须使用保留前缀的写法：
>
> ```caddy
> handle /api/v1/* {
>     reverse_proxy 127.0.0.1:8000
> }
> ```
>
> 同时保持 URL 尾斜杠原样透传（FastAPI 集合路由以 `/` 结尾，剥斜杠会触发 307 重定向），并把前端来源加入后端 `CORS_ORIGINS` 或继续依赖 Cookie 同源域。

---

## 5. Docker 容器化部署

项目根目录提供完整的容器编排能力：

1. **检查根目录配置**：
   - `docker-compose.yml`
   - `backend/Dockerfile`
   - `frontend/Dockerfile`

2. **启动命令**：
   ```bash
   docker compose up -d --build
   ```

3. **数据持久化卷**：
   - `backend/data/` 挂载于宿主机，保证 `math_bank.db`、`images/`、`logs/` 与 `backups/` 物理留存。

4. **健康探针配置**：
   容器内置 Python 健康检查：
   ```bash
   curl -f http://127.0.0.1:8000/health/ready || exit 1
   ```

---

## 6. 生产安全基线自检清单

- [ ] **密钥安全**：已将 `JWT_SECRET_KEY` 替换为至少 32 位的随机安全字符串；
- [ ] **运行环境**：生产环境已设置 `APP_ENV=production` 且 `APP_DEBUG=false`（自动关闭 `/docs` 与 `/redoc`）；
- [ ] **Cookie 安全**：HTTPS 域名部署时，将 `AUTH_COOKIE_SECURE=true`、`AUTH_COOKIE_SAMESITE=lax`；
- [ ] **首管理员保护**：首次启动后立即完成管理员注册，系统将永久锁定公开注册接口；
- [ ] **健康探针**：监控系统已配置对 `/health/ready`（每分钟轮询）和 `/health/live`（每 10 秒存活探测）；
- [ ] **灾备计划**：配置每日定时热备份任务（参考 `BACKUP_RESTORE.md`）。

---

## 7. 离线镜像包部署（推荐：服务器无需源码与外网）

开发机执行 `docker build` 后已产出标准部署包 `dist/math-bank-deploy-v1.3.0/`（该目录被 gitignore，属交付产物，随版本重新构建）：

```text
math-bank-deploy-v1.3.0/
├── images/math-bank-images-v1.3.0.tar   # 前后端镜像（docker save 导出，约 137 MB；解压后 backend 244MB + frontend 356MB）
├── docker-compose.yml                   # 镜像版编排：命名卷持久化、健康探针、依赖顺序
├── backend.env.production.example       # 生产环境配置模板（含必改项说明）
└── deploy.sh                            # 一键导入 + 配置校验 + 启动 + 就绪探测
```

### 7.1 服务器前置要求

| 项目 | 要求 | 自检命令 |
|---|---|---|
| Docker Engine | ≥ 24 | `docker --version` |
| Docker Compose | v2（子命令形式） | `docker compose version` |
| 端口 | 3000 对外开放；8000 仅绑 127.0.0.1 | `ss -ltnp \| grep -E '3000\|8000'` |
| 磁盘 | ≥ 5 GB 空闲（镜像解压约 600 MB + 数据卷增长） | `df -h` |

### 7.2 上传部署包

在开发机（Windows PowerShell 示例）：

```powershell
scp -r dist\math-bank-deploy-v1.3.0 user@server:/opt/math-bank/
```

### 7.3 服务器端配置

```bash
cd /opt/math-bank/math-bank-deploy-v1.3.0
cp backend.env.production.example backend.env
vi backend.env
```

必须处理的两项：

1. **`JWT_SECRET_KEY`**：替换占位值为随机密钥（服务器上也能生成）：
   ```bash
   docker run --rm math-bank-backend:v1.3.0 python -c "import secrets;print(secrets.token_urlsafe(48))"
   ```
2. **HTTPS 正式域名**：将 `AUTH_COOKIE_SECURE=true`；纯 IP/内网 HTTP 访问保持 `false`，否则登录会话 Cookie 不会下发。

按需补充 `MINIMAX_API_KEY` / `EMBEDDING_API_KEY`（不填则 AI 切题、自动打标、向量检索自动禁用，其余功能不受影响）。

### 7.4 启动

```bash
bash deploy.sh
```

脚本依次执行：`docker load` 导入镜像 → 校验 `backend.env` 存在且密钥非占位 → `docker compose up -d` → 轮询 `/health/ready` 直至就绪。后端容器启动时自动执行 `alembic upgrade head`（空卷即全新建库）。

### 7.5 部署后验证

```bash
curl http://127.0.0.1:8000/health/ready          # 期望 200
curl http://localhost:3000/api/v1/auth/bootstrap-status  # 期望 {"has_users":false}
```

浏览器打开 `http://<服务器IP>:3000`：

1. 自动进入登录页并显示「创建首个管理员账号」→ 注册（**该入口注册成功后永久关闭**）；
2. 跑通最小闭环：录 5～10 题 → 智能组卷 → 建班下发 → 录分 → 查看学情；
3. 确认 `docker compose ps` 两容器均为 `healthy/running`。

### 7.6 升级与回滚

```bash
# 升级：先热备份，再替换包并重启
docker compose exec backend python -m app.cli.backup create
# （上传新版本包后）
cd /opt/math-bank/math-bank-deploy-v<新版本>
bash deploy.sh          # docker load 新镜像 + up -d，迁移自动执行

# 回滚：加载旧版本镜像 tar 后指定旧 tag 重启
docker load -i images/math-bank-images-v<旧版本>.tar
docker compose up -d    # compose 文件写死的 tag 需与目标版本一致
```

> 数据库迁移只向前不回退：回滚代码版本前，若新版迁移已执行，请评估 `alembic downgrade -1` 或直接使用升级前的热备份包恢复（见 `BACKUP_RESTORE.md`）。

### 7.7 数据与备份位置

| 数据 | 位置 | 说明 |
|---|---|---|
| SQLite 数据库、媒体、日志、备份 | Docker 命名卷 `math_bank_data`（容器内 `/app/data`） | 删除容器不丢数据；`docker compose down` 不带 `-v` 即保留 |
| 查看卷 | `docker volume inspect math-bank-deploy-v130_math_bank_data` | 宿主机实际路径在 `/var/lib/docker/volumes/...` |

建议将 `docker compose exec backend python -m app.cli.backup create` 加入 crontab 每日执行，备份 ZIP（数据库 + 媒体 + SHA256 清单）落在卷内 `data/backups/`，并按 `BACKUP_RESTORE.md` 定期把备份复制到异地。

### 7.8 常见问题

| 症状 | 原因 | 处理 |
|---|---|---|
| 页面能开、接口全部 Failed to fetch | 反向代理用 `handle_path` 剥掉了 `/api/v1` 前缀 | 按 §4.3 全部流量转发前端 3000 |
| 登录后刷新掉线 | HTTPS 下 `AUTH_COOKIE_SECURE=false`，或 HTTP 下误设 `true` | 与访问协议保持一致 |
| 切题/打标任务一直中断失败 | 起了多个后端 worker 或多实例共用一库 | 本包默认单实例单 worker，勿改 |
| `deploy.sh` 报缺少 backend.env | 未复制模板 | 按 §7.3 操作 |
| 3000 被占用 | 端口冲突 | 修改 compose 中 frontend `ports` 映射宿主端口 |
