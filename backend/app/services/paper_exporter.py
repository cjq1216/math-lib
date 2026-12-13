"""试卷真实导出引擎（Markdown 与 Word .docx 格式排版渲染）。

特性：
1. 仅读取试卷题目快照，不回查实时题库；
2. Markdown 导出包含题面、选项、参考答案速查表及详细解析页；
3. Word (.docx) 额外支持嵌入本地配图与分隔试题、答案区；
4. 导出直接输出字节流，支持直接通过 HTTP 文件附件下载（Content-Disposition）。
"""

from __future__ import annotations

import io
from base64 import b64encode
from collections.abc import Mapping, Sequence
from decimal import Decimal
from itertools import groupby
from pathlib import Path

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.image.exceptions import (
    InvalidImageStreamError,
    UnexpectedEndOfFileError,
    UnrecognizedImageError,
)
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from PIL import Image

from app.core.config import settings
from app.models.media import MediaUsageType
from app.models.paper import Paper, PaperQuestion, PaperQuestionMedia
from app.services.diagrams import diagram_caption, diagram_code, diagram_png
from app.services.paper_snapshot import MARKDOWN_IMAGE, media_storage_path, snapshot_media_markdown

SnapshotMedia = Mapping[int, Sequence[PaperQuestionMedia]]


def _score_text(score: float | Decimal) -> str:
    return format(Decimal(str(score)).normalize(), "f")


def _section_score(questions: list[PaperQuestion]) -> str:
    return _score_text(sum((Decimal(str(q.score)) for q in questions), Decimal(0)))


def _stem_parts(question: PaperQuestion) -> list[str]:
    parts = [question.stem_snapshot]
    for sub in (question.details_snapshot or {}).get("sub_questions", ()):
        score = f"（{_score_text(sub['score'])} 分）" if sub["score"] else ""
        parts.append(f"{sub['label']}{score} {sub['stem'] or ''}".rstrip())
    return parts


def _answer_parts(question: PaperQuestion) -> list[str]:
    parts = [question.answer_snapshot] if question.answer_snapshot else []
    details = question.details_snapshot or {}
    for blank, group in groupby(details.get("answers", ()), key=lambda row: row["blank_index"]):
        rows = list(group)
        answers = [row["answer_text"] for row in rows if row["is_primary"]]
        if not answers:
            answers = [row["answer_text"] for row in rows]
        parts.append(f"第 {blank} 空：{' / '.join(dict.fromkeys(answers))}")
    parts.extend(
        f"{sub['label']} {sub['answer']}"
        for sub in details.get("sub_questions", ()) if sub["answer"]
    )
    return parts


def _analysis_parts(question: PaperQuestion) -> list[str]:
    parts = [question.analysis_snapshot] if question.analysis_snapshot else []
    parts.extend(
        f"{sub['label']} {sub['analysis']}"
        for sub in (question.details_snapshot or {}).get("sub_questions", ()) if sub["analysis"]
    )
    return parts


def _related_images(
    media: Sequence[PaperQuestionMedia], *usages: MediaUsageType
) -> list[str]:
    return [snapshot_media_markdown(item) for item in media if item.usage_type in usages]


def _table_cell(text: str) -> str:
    return " ".join(text.splitlines()).replace("|", r"\|")


def _section_name(question: PaperQuestion) -> str:
    return question.section or "试题部分"


def export_markdown(
    paper: Paper,
    questions: list[PaperQuestion],
    *,
    media_by_question: SnapshotMedia | None = None,
) -> str:
    """导出试卷为标准 Markdown 文本格式。"""
    lines: list[str] = []

    # 1. 卷头信息
    lines.append(f"# {paper.title}")
    lines.append("")
    desc = f"> {paper.description}" if paper.description else ""
    if desc:
        lines.append(desc)
        lines.append("")
    lines.append(
        f"**满分**：{_score_text(paper.total_score)} 分 &nbsp;|&nbsp; **考试时间**：{paper.duration_minutes} 分钟"
    )
    lines.append("")
    lines.append("班级：__________________ &nbsp;&nbsp;&nbsp;&nbsp; 姓名：__________________ &nbsp;&nbsp;&nbsp;&nbsp; 考号：__________________")
    lines.append("")
    lines.append("---")
    lines.append("")

    media_by_question = media_by_question or {}
    for sec_name, group in groupby(questions, key=_section_name):
        sec_questions = list(group)
        lines.append(f"## {sec_name}（共 {len(sec_questions)} 题，共 {_section_score(sec_questions)} 分）")
        lines.append("")

        for q in sec_questions:
            media = media_by_question.get(q.id, ())
            stem, *sub_stems = _stem_parts(q)
            lines.extend((f"**{q.display_order}.** ({_score_text(q.score)}分) {stem}", ""))
            if code := diagram_code(q.stem_snapshot):
                encoded = b64encode(diagram_png(code)).decode("ascii")
                lines.extend((f"![{diagram_caption(code)}](data:image/png;base64,{encoded})", ""))
            for part in (*sub_stems, *_related_images(media, MediaUsageType.STEM)):
                lines.extend((part, ""))
            if q.options_snapshot:
                lines.extend(f"- {opt}" for opt in q.options_snapshot)
                lines.append("")
            for image in _related_images(media, MediaUsageType.OPTION, MediaUsageType.ATTACHMENT):
                lines.extend((image, ""))

    # 3. 答案与解析分割线
    lines.append("---")
    lines.append("")
    lines.append(f"# 《{paper.title}》参考答案与解析")
    lines.append("")

    # 4. 参考答案速查表
    lines.append("## 一、参考答案速查")
    lines.append("")
    lines.append("| 题号 | 大题归属 | 满分 | 参考答案 |")
    lines.append("|:---:|:---|:---:|:---|")
    for q in questions:
        ans_text = _table_cell("；".join(_answer_parts(q)) or "略")
        section = _table_cell(q.section or "-")
        lines.append(f"| {q.display_order} | {section} | {_score_text(q.score)} | {ans_text} |")
    lines.append("")

    # 5. 详细解析
    lines.append("## 二、试题详细解析")
    lines.append("")
    for q in questions:
        lines.append(f"### 第 {q.display_order} 题 ({_score_text(q.score)}分)")
        lines.extend(("**【参考答案】**：", "", "\n\n".join(_answer_parts(q)) or "略", ""))
        lines.extend(("**【解题思路与解析】**：", ""))
        analysis = _analysis_parts(q) + _related_images(
            media_by_question.get(q.id, ()), MediaUsageType.ANALYSIS
        )
        lines.extend(("\n\n".join(analysis) or "略", ""))

    return "\n".join(lines)


def export_docx(
    paper: Paper,
    questions: list[PaperQuestion],
    media_root: str | Path | None = None,
    *,
    media_by_question: SnapshotMedia | None = None,
) -> bytes:
    """导出试卷为高质量排版的 Word (.docx) 文档。"""
    doc = docx.Document()

    # 页面边距设为标准 2cm
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # 1. 试卷主标题
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(6)
    title_p.paragraph_format.space_before = Pt(0)
    title_run = title_p.add_run(paper.title)
    title_run.font.size = Pt(18)
    title_run.font.bold = True

    # 2. 副标题与考生信息
    info_p = doc.add_paragraph()
    info_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info_p.paragraph_format.space_after = Pt(14)
    info_run = info_p.add_run(
        f"满分：{_score_text(paper.total_score)}分   考试时长：{paper.duration_minutes}分钟   "
        "班级：___________   姓名：___________   考号：___________"
    )
    info_run.font.size = Pt(10.5)

    if paper.description:
        doc.add_paragraph(paper.description)

    media_by_question = media_by_question or {}
    m_root = Path(media_root or settings.media_root).resolve()
    for sec_name, group in groupby(questions, key=_section_name):
        sec_questions = list(group)
        sec_p = doc.add_paragraph()
        sec_p.paragraph_format.space_before = Pt(10)
        sec_p.paragraph_format.space_after = Pt(4)
        sec_run = sec_p.add_run(f"{sec_name}（共 {len(sec_questions)} 题，共 {_section_score(sec_questions)} 分）")
        sec_run.font.size = Pt(13)
        sec_run.font.bold = True
        sec_run.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

        for q in sec_questions:
            # 题干段落
            qp = doc.add_paragraph()
            qp.paragraph_format.space_before = Pt(4)
            qp.paragraph_format.space_after = Pt(2)
            qp.paragraph_format.line_spacing = 1.25

            order_run = qp.add_run(f"{q.display_order}. ({_score_text(q.score)}分) ")
            order_run.font.bold = True
            order_run.font.size = Pt(11)

            stem, *sub_stems = _stem_parts(q)
            _add_rich_text(qp, stem, m_root, 11)
            if code := diagram_code(q.stem_snapshot):
                figure = doc.add_paragraph()
                figure.alignment = WD_ALIGN_PARAGRAPH.CENTER
                figure.add_run().add_picture(io.BytesIO(diagram_png(code)), width=Inches(3.2))
            for sub_stem in sub_stems:
                _add_rich_text(doc.add_paragraph(), sub_stem, m_root, 11)

            media = media_by_question.get(q.id, ())
            for image in _related_images(media, MediaUsageType.STEM):
                _add_rich_text(doc.add_paragraph(), image, m_root, 10.5)

            for opt in q.options_snapshot or ():
                opt_p = doc.add_paragraph()
                opt_p.paragraph_format.left_indent = Inches(0.25)
                opt_p.paragraph_format.space_before = Pt(1)
                opt_p.paragraph_format.space_after = Pt(1)
                _add_rich_text(opt_p, opt, m_root, 10.5)

            for image in _related_images(media, MediaUsageType.OPTION, MediaUsageType.ATTACHMENT):
                _add_rich_text(doc.add_paragraph(), image, m_root, 10.5)

    # 4. 插入分页符，隔离答案与解析
    doc.add_page_break()

    # 5. 参考答案与解析标题
    ans_title_p = doc.add_paragraph()
    ans_title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ans_title_p.paragraph_format.space_before = Pt(8)
    ans_title_p.paragraph_format.space_after = Pt(12)
    ans_title_run = ans_title_p.add_run(f"《{paper.title}》参考答案与解析")
    ans_title_run.font.size = Pt(16)
    ans_title_run.font.bold = True

    # 6. 参考答案速查表
    table_sec_p = doc.add_paragraph()
    table_sec_run = table_sec_p.add_run("一、参考答案速查表")
    table_sec_run.font.size = Pt(12)
    table_sec_run.font.bold = True

    table = doc.add_table(rows=1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_cells = table.rows[0].cells
    headers = ["题号", "所属大题", "分值", "参考答案"]
    for i, h in enumerate(headers):
        hdr_cells[i].text = h
        hdr_cells[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        for p in hdr_cells[i].paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                r.font.bold = True
                r.font.size = Pt(10)

    for q in questions:
        row_cells = table.add_row().cells
        row_cells[0].text = str(q.display_order)
        row_cells[1].text = q.section or "-"
        row_cells[2].text = _score_text(q.score)
        row_cells[3].text = "；".join(
            MARKDOWN_IMAGE.sub(lambda match: f"[配图：{match[1] or match[2]}]", answer)
            for answer in _answer_parts(q)
        ) or "略"
        for i in range(4):
            row_cells[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            for p in row_cells[i].paragraphs:
                if i < 3:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.font.size = Pt(9.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # 7. 详细解析列表
    detail_sec_p = doc.add_paragraph()
    detail_sec_run = detail_sec_p.add_run("二、试题详细解析与步骤")
    detail_sec_run.font.size = Pt(12)
    detail_sec_run.font.bold = True

    for q in questions:
        qp = doc.add_paragraph()
        qp.paragraph_format.space_before = Pt(6)
        qp.paragraph_format.space_after = Pt(2)
        q_run = qp.add_run(f"第 {q.display_order} 题 ({_score_text(q.score)}分)")
        q_run.font.bold = True
        q_run.font.size = Pt(10.5)

        ap = doc.add_paragraph()
        ap.paragraph_format.left_indent = Inches(0.2)
        ap.paragraph_format.space_before = Pt(1)
        ap.paragraph_format.space_after = Pt(1)
        a_lbl = ap.add_run("【参考答案】 ")
        a_lbl.font.bold = True
        a_lbl.font.size = Pt(10)
        _add_rich_text(ap, "\n".join(_answer_parts(q)) or "略", m_root, 10)

        exp_p = doc.add_paragraph()
        exp_p.paragraph_format.left_indent = Inches(0.2)
        exp_p.paragraph_format.space_before = Pt(1)
        exp_p.paragraph_format.space_after = Pt(4)
        exp_lbl = exp_p.add_run("【解题思路】 ")
        exp_lbl.font.bold = True
        exp_lbl.font.size = Pt(10)
        analysis = _analysis_parts(q) + _related_images(
            media_by_question.get(q.id, ()), MediaUsageType.ANALYSIS
        )
        _add_rich_text(exp_p, "\n".join(analysis) or "略", m_root, 10)

    # 保存文档到内存流
    file_stream = io.BytesIO()
    doc.save(file_stream)
    return file_stream.getvalue()


def _add_rich_text(paragraph: Paragraph, text: str, media_root: Path, font_size: float) -> None:
    last = 0
    for match in MARKDOWN_IMAGE.finditer(text):
        if match.start() > last:
            paragraph.add_run(text[last:match.start()]).font.size = Pt(font_size)
        alt, url = match.groups()
        relative = media_storage_path(url)
        path = (media_root / relative).resolve() if relative else None
        run = paragraph.add_run()
        run.font.size = Pt(font_size)
        if path and path.is_relative_to(media_root) and path.is_file():
            try:
                _add_picture(run, path)
                if alt:
                    run.add_text(f"（{alt}）")
                last = match.end()
                continue
            except (OSError, InvalidImageStreamError, UnexpectedEndOfFileError):
                pass
        run.add_text(f"[配图：{alt or url}]")
        last = match.end()
    if last < len(text):
        paragraph.add_run(text[last:]).font.size = Pt(font_size)


def _add_picture(run: Run, path: Path) -> None:
    try:
        run.add_picture(str(path), width=Inches(3.2))
    except UnrecognizedImageError:
        # WebP 等由 Pillow 解码为 Word 支持的 PNG。
        converted = io.BytesIO()
        with Image.open(path) as image:
            image.save(converted, format="PNG")
        converted.seek(0)
        run.add_picture(converted, width=Inches(3.2))
