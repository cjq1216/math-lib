"""学生录入、查询和 Excel 批量导入。"""

import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, ValidationError
from sqlalchemy import or_
from sqlmodel import Session, func, select

from app.core.database import get_session
from app.core.datetime_utils import utc_now
from app.core.dependencies import (
    can_access_class,
    can_access_student,
    get_current_user,
    require_student_access,
)
from app.models.class_ import Class, ClassStudent, ClassTeacher
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.common import ImportErrorItem, ImportSummary, OkResponse
from app.schemas.student import StudentCreate, StudentRead, StudentUpdate
from app.services.audit_service import add_audit_event

router = APIRouter()


def _student_to_dict(student: Student) -> dict:
    return {
        "id": student.id,
        "student_no": student.student_no,
        "name": student.name,
        "gender": student.gender,
        "grade": student.grade,
        "enrollment_year": student.enrollment_year,
        "phone": student.phone,
        "parent_phone": student.parent_phone,
        "average_score": student.average_score,
        "notes": student.notes,
        "is_active": student.is_active,
        "created_at": student.created_at,
    }


def _join_student_to_class(session: Session, student_id: int, class_id: int) -> None:
    relation = session.exec(
        select(ClassStudent).where(
            ClassStudent.class_id == class_id,
            ClassStudent.student_id == student_id,
        )
    ).first()
    if relation is None:
        session.add(ClassStudent(class_id=class_id, student_id=student_id))
    elif relation.left_at is not None:
        relation.left_at = None
        relation.joined_at = utc_now()
        session.add(relation)


@router.post("/", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """创建学生，可同时加入一个有权访问的班级。"""
    if session.exec(
        select(Student.id).where(Student.student_no == payload.student_no)
    ).first() is not None:
        raise HTTPException(status_code=400, detail="学号已存在")
    if payload.class_id is not None and not can_access_class(
        session, current_user, payload.class_id
    ):
        raise HTTPException(status_code=403, detail="无权向该班级添加学生")

    values = payload.model_dump(exclude={"class_id"})
    student = Student(**values, created_by=current_user.id)
    session.add(student)
    session.flush()
    if payload.class_id is not None:
        _join_student_to_class(session, student.id, payload.class_id)
    add_audit_event(
        session,
        action="create",
        resource_type="student",
        actor=current_user,
        resource_id=student.id,
        changes={"student_no": student.student_no, "class_id": payload.class_id},
        request=request,
    )
    session.commit()
    return _student_to_dict(student)


class _StudentPage(BaseModel):
    items: list[StudentRead]
    total: int


@router.get("/", response_model=list[StudentRead] | _StudentPage)
def list_students(
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    grade: int | None = Query(default=None, ge=7, le=9),
    is_active: bool | Literal["all"] = True,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    keyword: str | None = None,
    include_total: bool = False,
) -> list[dict] | dict:
    """管理员查看全部；教师仅查看任教班级的在班学生。"""
    statement = select(Student)
    if is_active != "all":
        statement = statement.where(Student.is_active == is_active)
    if current_user.role == UserRole.TEACHER:
        statement = (
            statement.join(ClassStudent, ClassStudent.student_id == Student.id)
            .join(Class, Class.id == ClassStudent.class_id)
            .outerjoin(ClassTeacher, ClassTeacher.class_id == Class.id)
            .where(ClassStudent.left_at.is_(None))
            .where(
                or_(
                    Class.head_teacher_id == current_user.id,
                    ClassTeacher.teacher_id == current_user.id,
                )
            )
            .distinct()
        )
    if grade:
        statement = statement.where(Student.grade == grade)
    if search := (keyword or "").strip():
        statement = statement.where(
            Student.name.contains(search, autoescape=True)
            | Student.student_no.contains(search, autoescape=True)
        )
    students = session.exec(
        statement.order_by(Student.grade, Student.student_no).offset(skip).limit(limit)
    ).all()
    items = [_student_to_dict(student) for student in students]
    if not include_total:
        return items
    total = session.exec(
        select(func.count()).select_from(statement.with_only_columns(Student.id).subquery())
    ).one()
    return {"items": items, "total": total}


@router.get("/template", response_class=StreamingResponse)
def download_student_template() -> StreamingResponse:
    """下载学生导入模板。"""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "学生信息"
    headers = ["学号", "姓名", "性别", "年级", "联系电话", "家长电话", "备注"]
    worksheet.append(headers)
    worksheet.append(["2024001", "张三", "男", 7, "138xxxx", "139xxxx", ""])
    worksheet.append(["2024002", "李四", "女", 7, "138xxxx", "", ""])
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=students_template.xlsx"},
    )


@router.get("/{student_id}", response_model=StudentRead)
def get_student(
    student: Annotated[Student, Depends(require_student_access)],
) -> dict:
    """读取有权访问的学生。"""
    return _student_to_dict(student)


@router.patch("/{student_id}", response_model=StudentRead)
def update_student(
    payload: StudentUpdate,
    request: Request,
    student: Annotated[Student, Depends(require_student_access)],
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """按白名单更新学生。"""
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(student, field, value)
    student.updated_at = utc_now()
    session.add(student)
    add_audit_event(
        session,
        action="update",
        resource_type="student",
        actor=current_user,
        resource_id=student.id,
        changes={"fields": sorted(updates)},
        request=request,
    )
    session.commit()
    return _student_to_dict(student)


@router.post("/import", response_model=ImportSummary)
async def import_students(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
    class_id: int | None = None,
) -> ImportSummary:
    """Excel 批量导入学生，错误返回稳定的行列结构。"""
    if class_id is not None and not can_access_class(session, current_user, class_id):
        raise HTTPException(status_code=403, detail="无权向该班级导入学生")

    content = await file.read()
    try:
        workbook = load_workbook(io.BytesIO(content))
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"无法读取 Excel: {error}") from error
    worksheet = workbook.active
    headers = [cell.value for cell in worksheet[1]]
    column_names = {
        "student_no": "学号",
        "name": "姓名",
        "gender": "性别",
        "grade": "年级",
        "phone": "联系电话",
        "parent_phone": "家长电话",
        "notes": "备注",
    }
    if not {"学号", "姓名", "年级"}.issubset(headers):
        raise HTTPException(status_code=400, detail="Excel 至少需要包含列：学号、姓名、年级")

    columns = {field: headers.index(label) for field, label in column_names.items() if label in headers}
    created = 0
    updated = 0
    errors: list[ImportErrorItem] = []
    for row_index, row in enumerate(
        worksheet.iter_rows(min_row=2, values_only=True), start=2
    ):
        values = {}
        for field, index in columns.items():
            value = row[index]
            if value is not None:
                values[field] = value if field == "grade" else str(value).strip()
        if not values:
            continue
        try:
            data = StudentCreate.model_validate(values)
        except ValidationError as error:
            for issue in error.errors():
                label = column_names[issue["loc"][0]]
                errors.append(ImportErrorItem(
                    row=row_index,
                    column=label,
                    code="invalid_row",
                    message="年级必须是 7、8 或 9" if label == "年级" else f"{label}为空或不符合格式要求",
                ))
            continue

        student = session.exec(
            select(Student).where(Student.student_no == data.student_no)
        ).first()
        if student is not None:
            if (
                current_user.role != UserRole.ADMIN
                and student.created_by != current_user.id
                and not can_access_student(session, current_user, student.id)
            ):
                errors.append(ImportErrorItem(
                    row=row_index, column="学号", code="student_forbidden",
                    message=f"无权更新学号 {data.student_no}",
                ))
                continue
            if class_id is not None and not student.is_active:
                errors.append(ImportErrorItem(
                    row=row_index, column="学号", code="student_inactive",
                    message="学生已停用，请先启用再加入班级",
                ))
                continue
            student.name = data.name
            student.grade = data.grade
            if data.gender:
                student.gender = data.gender
            student.updated_at = utc_now()
            session.add(student)
            updated += 1
        else:
            student = Student(**data.model_dump(exclude={"class_id"}), created_by=current_user.id)
            session.add(student)
            session.flush()
            created += 1
        if class_id is not None:
            _join_student_to_class(session, student.id, class_id)

    add_audit_event(
        session,
        action="import",
        resource_type="student",
        actor=current_user,
        changes={
            "class_id": class_id,
            "created": created,
            "updated": updated,
            "error_count": len(errors),
        },
        request=request,
    )
    session.commit()
    return ImportSummary(created=created, updated=updated, errors=errors)


@router.post("/{student_id}/enable", response_model=OkResponse)
def enable_student(
    student_id: int,
    request: Request,
    student: Annotated[Student, Depends(require_student_access)],
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OkResponse:
    """软启用学生（恢复 is_active=True）。"""
    if student.is_active:
        return OkResponse()
    student.is_active = True
    student.updated_at = utc_now()
    session.add(student)
    add_audit_event(
        session,
        action="enable",
        resource_type="student",
        actor=current_user,
        resource_id=student_id,
        changes={"is_active": True},
        request=request,
    )
    session.commit()
    return OkResponse()


@router.delete("/{student_id}", response_model=OkResponse)
def delete_student(
    request: Request,
    student: Annotated[Student, Depends(require_student_access)],
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OkResponse:
    """软删有权访问的学生。"""
    student.is_active = False
    student.updated_at = utc_now()
    session.add(student)
    add_audit_event(
        session,
        action="delete",
        resource_type="student",
        actor=current_user,
        resource_id=student.id,
        request=request,
    )
    session.commit()
    return OkResponse()
