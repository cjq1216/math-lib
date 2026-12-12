"""0009 的不可变课程快照。迁移与学生版共用，后续教材版本另建快照。"""

import json
from pathlib import Path


def curriculum_levels() -> list[list[dict]]:
    path = Path(__file__).resolve().parents[1] / "alembic" / "seeds" / "0009_junior_math.json"
    books = json.loads(path.read_text(encoding="utf-8"))
    levels: list[list[dict]] = [[], [], [], []]
    for order, (title, chapters) in enumerate(books.items(), 1):
        grade = 7 + "七八九".index(title[0])
        semester = title[3]
        prefix = f"CN-M{grade}{'A' if semester == '上' else 'B'}"
        book = dict(grade=grade, semester=semester, chapter=None, section=None)
        levels[0].append(dict(book, code=prefix, name=title, display_order=order))
        for i, (chapter, sections) in enumerate(chapters.items(), 1):
            chapter_code = f"{prefix}-{i:02}"
            group = dict(book, chapter=chapter)
            levels[1].append(dict(group, code=chapter_code, name=chapter, display_order=i))
            for j, (section, points) in enumerate(sections.items(), 1):
                section_code = f"{chapter_code}-{j:02}"
                unit = dict(group, section=section)
                levels[2].append(dict(unit, code=section_code, name=section, display_order=j))
                for k, name in enumerate(points, 1):
                    levels[3].append(dict(unit, code=f"{section_code}-{k:02}", name=name, display_order=k))
    return levels
