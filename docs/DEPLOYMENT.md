# 部署与运维手册 (DEPLOYMENT.md)

> 系统：初中数学题库与学情分析系统  
> **服务器 Agent 接手离线部署：直接执行第 7 节**。不需要源码、Python、Node.js，也不要执行第 5 节的源码构建命令。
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

### 本机共享入口

适用于 Linux、Docker Engine 25+ 和 Compose 2.24.4+。`local-gateway` 单独管理 Nginx，在 IPv4 和 IPv6 回环地址的 80 端口按域名分发。题库只有前端加入共享网络，后端和数据留在项目内部。Next.js 保留 `/api/v1/` 和 `/static/` 的同源代理。

首次使用时在项目根目录执行。已有网关时只安装 `math.localhost.conf`，保留已有站点和入口配置。

```bash
GATEWAY="$HOME/.config/docker-gateway"
docker network inspect local-gateway >/dev/null 2>&1 || docker network create local-gateway
install -d "$GATEWAY/conf.d"
test -e "$GATEWAY/compose.yaml" || install -m 644 deploy/gateway/compose.yaml "$GATEWAY/compose.yaml"
test -e "$GATEWAY/conf.d/00-default.conf" || install -m 644 deploy/gateway/conf.d/00-default.conf "$GATEWAY/conf.d/"
install -m 644 deploy/gateway/conf.d/math.localhost.conf "$GATEWAY/conf.d/"
docker compose -f "$GATEWAY/compose.yaml" up -d --wait
docker compose -f "$GATEWAY/compose.yaml" exec -T nginx nginx -t && docker compose -f "$GATEWAY/compose.yaml" exec -T nginx nginx -s reload
```

`backend/.env` 中的 `JWT_SECRET_KEY` 须为随机密钥。下面的命令只创建缺失的文件。已有根目录 `.env` 时合并 `COMPOSE_FILE`、`LOCAL_UID`、`LOCAL_GID`，确保容器用户能写入 `backend/data`。已有管理员或会话时须保留原密钥。

```bash
mkdir -p backend/data
(umask 077
test -e backend/.env || printf 'JWT_SECRET_KEY=%s\n' "$(openssl rand -hex 48)" > backend/.env
test -e .env || printf 'COMPOSE_FILE=docker-compose.yml:compose.gateway.yaml\nLOCAL_UID=%s\nLOCAL_GID=%s\n' "$(id -u)" "$(id -g)" > .env
)
docker compose up -d --build --wait
docker compose ps
curl --noproxy '*' -fsS http://math.localhost/api/v1/auth/bootstrap-status
```

打开 `http://math.localhost/` 注册首位管理员。`http://math.localhost/learn` 免登录浏览。日常更新仅需在题库目录执行 `docker compose up -d --build --wait`。停止题库可用 `docker compose down`，其他站点和网关继续运行。

新项目将其入口容器加入外部网络 `local-gateway`，设置唯一别名，在 `$GATEWAY/conf.d/` 增加对应的 `.conf`。参考 `math.localhost.conf` 替换 `server_name` 和上游别名、端口。使用上面的 `nginx -t` 和 `nginx -s reload` 命令检查并加载配置。容器重建后由 Docker DNS 更新上游地址。

### 同一局域网内访问题库

用 `ip -br -4 addr` 和 `ip -4 route` 查找实体网卡的 IPv4 地址与网段。在网关目录的 `.env` 中添加 `LAN_IP`，例如 `192.168.1.163`。下面以同一网段 `192.168.1.0/24` 为例。在项目根目录执行，已有网关覆盖文件时合并其中的端口条目。

```sh
GATEWAY="$HOME/.config/docker-gateway"
LAN_CIDR=192.168.1.0/24
install -m 644 deploy/gateway/compose.lan.yaml "$GATEWAY/compose.override.yaml"
sed "s|\${LAN_CIDR}|$LAN_CIDR|g" deploy/gateway/math-lan.conf.template > "$GATEWAY/conf.d/math-lan.conf"
docker compose --project-directory "$GATEWAY" run --rm --no-deps nginx nginx -t
docker compose --project-directory "$GATEWAY" up -d --wait
```

同一网络的设备用 `http://<LAN_IP>/learn` 浏览和分享学生图谱，教师通过 `http://<LAN_IP>/` 登录。独立监听端口只转发题库，已有本机域名照常使用。访客网络的设备隔离可能阻止访问。主机地址由 DHCP 分配时可在路由器上设置地址保留。此入口使用 HTTP，限可信局域网。公共或跨网访问应部署 HTTPS。

---

## 6. 生产安全基线自检清单

- [ ] **密钥安全**：已将 `JWT_SECRET_KEY` 替换为至少 32 位的随机安全字符串；
- [ ] **运行环境**：生产环境已设置 `APP_ENV=production` 且 `APP_DEBUG=false`（自动关闭 `/docs` 与 `/redoc`）；
- [ ] **Cookie 安全**：HTTPS 域名部署时，将 `AUTH_COOKIE_SECURE=true`、`AUTH_COOKIE_SAMESITE=lax`；
- [ ] **首管理员保护**：首次启动后立即完成管理员注册，系统将永久锁定公开注册接口；
- [ ] **健康探针**：监控系统已配置对 `/health/ready`（每分钟轮询）和 `/health/live`（每 10 秒存活探测）；
- [ ] **灾备计划**：配置每日定时热备份任务（参考 `BACKUP_RESTORE.md`）。

---

## 7. 从离线 tar 包部署到 Docker 服务器

### 7.1 上传交付物（开发机）

从 `dist/` 选定本次发布的 **`math-bank-deploy-*.tar` 和同名 `.tar.sha256`**，保持原文件名。它是完整部署包，不是可直接 `docker load` 的镜像。把本指南也交给服务器 Agent（指南不在包内）。

在服务器准备仅部署账号可写的 `/opt/math-bank/incoming`，每次上传使用一个**新空目录**。以下为开发机 Bash 示例，替换实际文件名和 SSH 目标：

```bash
PACKAGE='dist/本次部署包的完整文件名.tar'
HOST='部署用户@服务器'
DEST="/opt/math-bank/incoming/$(basename "$PACKAGE" .tar)"
ssh "$HOST" "mkdir -p /opt/math-bank/incoming && mkdir '$DEST'" &&
scp "$PACKAGE" "$PACKAGE.sha256" docs/DEPLOYMENT.md "$HOST:$DEST/"
```

### 7.2 校验并解包（以下均在服务器 Bash 执行）

先进入本次上传目录。后续命令在同一个 shell 执行；任一步失败即停止。需要 Linux/amd64、可访问 Docker Engine 的账号、Compose v2、`curl` 和 GNU `sha256sum`。首次部署确认 3000 和 127.0.0.1:8000 可用；升级时应由旧实例占用，不要终止不明服务。

```bash
set -euo pipefail
docker info --format '{{.OSType}}/{{.Architecture}}'
docker compose version
shopt -s nullglob
packages=(math-bank-deploy-*.tar)
[[ ${#packages[@]} == 1 ]] || { echo '需要且仅能有一个外层部署 tar'; exit 1; }
pkg=${packages[0]}
sha256sum -c "$pkg.sha256"
release=${pkg%.tar}
[[ ! -e "$release" ]] || { echo '发布目录已存在，勿覆盖旧配置'; exit 1; }
tar -xf "$pkg"
cd "$release"
test -f deploy.sh && test -f docker-compose.yml && test -f backend.env.production.example
```

### 7.3 先区分首次部署和升级

**首次部署**：确认没有历史实例或待复用的数据卷，再创建配置。固定项目名，使以后升级不受目录名变化影响。

```bash
export COMPOSE_PROJECT_NAME=math-bank
umask 077
install -m 600 backend.env.production.example backend.env
```

**升级现有离线部署**：不要执行上面的首次部署命令。在旧实例运行时取得真实项目名、挂载卷与配置目录，先备份，再复制原环境文件。无法确认旧卷、旧配置或备份成功时停止，不要改按首次部署处理。

```bash
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' math-bank-backend)
old_dir=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' math-bank-backend)
old_volume=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}' math-bank-backend)
[[ -n "$project" && -n "$old_volume" && -f "$old_dir/backend.env" ]]
export COMPOSE_PROJECT_NAME="$project"
docker exec math-bank-backend python -m app.cli.backup create
install -m 600 "$old_dir/backend.env" backend.env
```

将刚生成的备份 ZIP 另存到卷外，保留旧包和旧配置。若旧部署自定义了卷名、绑定目录或端口，先让新编排匹配原配置，再继续。

### 7.4 配置 `backend.env`

使用受控编辑器或密钥管理工具写入，**不要将密钥、完整环境文件或展开后的 Compose 配置输出到日志或对话**。升级只补缺失项，不重新生成已有密钥。

| 配置项 | 操作 |
|---|---|
| `JWT_SECRET_KEY` | 首次部署必须替换 `CHANGE_ME…`，使用密钥管理器生成并保存至少 32 字节的随机密钥。升级保留原值，否则已有会话失效。 |
| `APP_DEBUG` | 显式添加或设置 `APP_DEBUG=false`。`APP_ENV=production` 已由 Compose 注入。 |
| `AUTH_COOKIE_SECURE` | 浏览器使用正式 HTTPS 域名时设 `true`；受信内网临时 HTTP 验收设 `false`。`AUTH_COOKIE_SAMESITE=lax`。 |
| `MINIMAX_API_KEY` | AI 切题、自动打标和生成题目向量共用此密钥。配置位置与生效步骤见下方；不使用 AI 可留空。 |
| `DATABASE_URL` / `MEDIA_ROOT` / `BACKUP_DIR` | 首次沿用模板，数据均在 `/app/data` 卷内；升级保留原路径。前端通过同源代理访问后端，无需额外配置前端 `.env`。 |

#### 大模型 API Key 配在哪里？

编辑服务器上**解包后的发布目录**中的 `backend.env`，它与 `docker-compose.yml`、`deploy.sh` 同级。找到 `MINIMAX_API_KEY=`，在等号后填入供应商签发的真实密钥。不要改 `.example` 模板，不要写到前端，也不要把密钥发给 Agent。当前后端生成向量也使用 `MINIMAX_API_KEY`；只填写模板里的 `EMBEDDING_API_KEY` 不会生效。

#### 如何配置 API 根地址、对话模型和向量模型？

在同一个 `backend.env` 中添加或修改以下三行。示例是后端默认值；使用其他 OpenAI 兼容服务时，请改成供应商提供的根地址和模型 ID。

```dotenv
MINIMAX_BASE_URL=https://api.minimaxi.com/v1
MINIMAX_MODEL=MiniMax-Text-01
EMBEDDING_MODEL=bge-m3
```

- `MINIMAX_BASE_URL`：对话和向量请求共用的 API 根地址。保留供应商要求的路径前缀（如 `/v1`），不要填完整端点；后端会分别追加 `/chat/completions` 和 `/embeddings`。
- `MINIMAX_MODEL`：切题、自动打标使用的对话模型 ID。
- `EMBEDDING_MODEL`：生成题目向量使用的模型 ID。变更后，新旧模型的向量不会互相比对；需要跨题库查重时，应为旧题补算新模型的向量。

默认 `EMBEDDING_PROTOCOL=openai` 保留上述兼容网关行为。如果聊天和向量都要直连 MiniMax，聊天地址使用官方 `MINIMAX_BASE_URL`，聊天模型使用账户已开通的型号；在**包含原生向量适配的后端镜像**中另设：

```dotenv
EMBEDDING_PROTOCOL=minimax_native
EMBEDDING_MODEL=embo-01
MINIMAX_GROUP_ID=填写同一账号的平台组ID
```

原生模式使用同一个 `MINIMAX_API_KEY`，按[官方向量协议](https://platform.minimaxi.com/document/embeddings?key=66718fbfa427f0c8a5701627)请求 `https://api.minimax.chat/v1/embeddings`，不使用聊天网关地址。题库保存 `db` 类型的 1536 维向量，用于题与题之间的比较。两种模式均不另读 `EMBEDDING_API_KEY`。已使用官方 `MiniMax-M3.1-Flash` 验证切题、打标与 `embo-01` 向量生成；部署时仍需确认自己的账号权限。已有题目的打标只生成建议，须由教师在编辑页确认应用。

若交付包的 `backend.env.production.example` 已预填 `MiniMax-M3.1-Flash`、`minimax_native` 和 `embo-01`，首次部署使用 MiniMax 官方服务只需填入 API Key 和 Group ID。升级保留原环境文件；只有在明确切换供应商时才修改模型配置。

首次部署直接继续 §7.5。若服务已经运行，在当前发布目录、沿用运行中实例的 Compose 项目名，重建后端容器以重新读取环境文件（单纯 `restart` 不会加载新值）：

```bash
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' math-bank-backend)
test -n "$project" && docker compose -p "$project" up -d --no-deps --force-recreate backend
```

### 7.5 导入镜像、启动并验收

```bash
docker compose config --quiet
bash deploy.sh
docker compose ps
curl -fsS http://127.0.0.1:8000/health/ready
curl -fsS http://127.0.0.1:3000/api/v1/auth/bootstrap-status
```

`deploy.sh` 导入 **`images/` 内层镜像 tar** 并执行 `docker compose up -d`；后端启动前自动执行数据库迁移。不需要 `docker pull` 或 `--build`。

- **首次部署**：预期 `has_users=false`。先限制外部访问，打开前端完成首个管理员注册，确认 `has_users=true` 后再对用户开放。正式 HTTPS 反代见 §4.3。
- **升级**：预期 `has_users=true`（旧库已有用户）。核对下面命令输出与升级前的 `$old_volume` 相同，并登录确认能看到原班级或作业。如果出现注册页，**不要注册**；先停止新实例并排查项目名及挂载卷。

```bash
docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}' math-bank-backend
```

启动失败先看 `docker compose logs --tail=100 backend frontend`，分享前脱敏。不要执行 `docker compose down -v`、删除卷或反复初始化。迁移后的数据库不保证兼容旧镜像；需回退时，按[灾备手册](BACKUP_RESTORE.md)在维护窗口恢复升级前的数据库和媒体。

**交接结果**：只记录部署包名、校验结果、Compose 项目名、数据卷名、访问地址和两项探针结果；不要记录密钥。
