# uv 官方镜像仅取二进制，经 bind mount 注入构建步骤，不进最终层
FROM ghcr.io/astral-sh/uv:latest AS uvtool

FROM python:3.11-alpine

WORKDIR /app

# pydantic-core / watchfiles 等 musllinux 轮子的 Rust 扩展需要 libstdc++
RUN apk add --no-cache libstdc++

COPY pyproject.toml ./
COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic

# uv 经 BuildKit bind mount 注入，仅构建期存在、不落镜像层；
# 同层删除 pip/setuptools（运行时无用，slim 基座自带约 19MB）
RUN --mount=type=bind,from=uvtool,source=/uv,target=/usr/local/bin/uv \
    uv pip install --system --no-cache . \
    && rm -rf \
        /usr/local/lib/python3.11/site-packages/pip \
        /usr/local/lib/python3.11/site-packages/pip-*.dist-info \
        /usr/local/lib/python3.11/site-packages/setuptools \
        /usr/local/lib/python3.11/site-packages/setuptools-*.dist-info \
        /usr/local/lib/python3.11/site-packages/_distutils_hack \
        /usr/local/lib/python3.11/site-packages/distutils-precedence.pth \
        /usr/local/bin/pip*

RUN mkdir -p \
    ./data/images/question_images \
    ./data/images/option_images \
    ./data/images/analysis_images \
    ./data/images/formula_images \
    ./data/logs \
    ./data/exports

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
