"""学生练习只读取随版本发布的静态内容，与校本题库隔离。"""

import json
from functools import cache
from pathlib import Path

SEEDS = Path(__file__).resolve().parents[1] / "alembic" / "seeds"
VOLUMES = ("7A", "7B", "8A", "8B", "9A", "9B")
LEVELS = ("基础", "提高", "拓展")


@cache
def examples(volume: str) -> dict:
    if volume not in (*VOLUMES, "integrated"):
        raise ValueError(volume)
    return json.loads((SEEDS / "0010" / f"{volume}.json").read_text(encoding="utf-8"))


@cache
def exercises(volume: str) -> dict:
    if volume not in VOLUMES:
        raise ValueError(volume)
    return json.loads((SEEDS / "0011" / f"{volume}.json").read_text(encoding="utf-8"))


@cache
def example_hints() -> dict[str, str]:
    return json.loads((SEEDS / "0011" / "hints.json").read_text(encoding="utf-8"))
