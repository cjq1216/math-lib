"""Consistent SQLite and media archives, with offline transactional recovery."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import uuid
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Any, BinaryIO

from loguru import logger

from app.core.config import settings
from app.core.database import engine
from app.core.datetime_utils import utc_now
from app.core.storage_lock import restore_state_path, sqlite_database_path, storage_lock
from app.schemas.system import BackupItem, RestoreResponse
from app.services.paper_snapshot import MARKDOWN_IMAGE, media_storage_path

_SHA256 = re.compile(r"[0-9a-f]{64}")
_WINDOWS_DEVICE = re.compile(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³])")
_MEDIA_TEXT_COLUMNS = {
    "questions": ("stem", "options", "answer", "analysis", "solution_steps"),
    "sub_questions": ("stem", "answer", "analysis"),
    "question_answers": ("answer_text",),
    "paper_questions": ("stem_snapshot", "answer_snapshot", "analysis_snapshot",
                        "options_snapshot", "details_snapshot"),
}
_JSON_COLUMNS = {"options", "solution_steps", "options_snapshot", "details_snapshot"}
_DB_SIDECARS = ("-wal", "-shm", "-journal")


def get_sqlite_db_path() -> Path | None:
    """解析当前数据库的 SQLite 文件绝对路径。若是内存库或非 SQLite 则返回 None。"""
    return sqlite_database_path(settings.sync_database_url)


def safe_sqlite_backup_to_file(target_file: Path, source_path: Path | None = None) -> None:
    """使用 SQLite 原生在线备份 API (sqlite3.Connection.backup) 导出一致性数据库快照。

    绝不直接进行原始文件热复制，避免并发写事务导致的快照撕裂或损坏。
    """
    src_path = source_path or get_sqlite_db_path()
    if src_path is not None:
        src_path = src_path.resolve()
        source = sqlite3.connect(f"{src_path.as_uri()}?mode=ro", uri=True, timeout=30)
    elif engine.dialect.name == "sqlite":
        source = engine.raw_connection()
    else:
        raise ValueError("备份仅支持 SQLite 数据库")

    with closing(source), closing(sqlite3.connect(target_file)) as dest:
        source.backup(dest)
        dest.execute("PRAGMA journal_mode=DELETE")


def _media_path(path: str) -> tuple[str, ...]:
    parts = tuple(path.split("/"))
    for part in parts:
        if (
            not part or part in {".", ".."} or part.endswith((" ", "."))
            or _WINDOWS_DEVICE.fullmatch(part.split(".", 1)[0].rstrip())
            or any(char in '\\<>:"|?*' or ord(char) < 32 for char in part)
        ):
            raise ValueError(f"非法的媒体路径: {path!r}")
    return parts


def _mark_file(
    parts: tuple[str, ...], seen: set[tuple[str, ...]], parents: set[tuple[str, ...]]
) -> None:
    key = tuple(part.casefold() for part in parts)
    if key in seen or key in parents:
        raise ValueError(f"重复或冲突的媒体路径: {'/'.join(parts)}")
    for i in range(1, len(key)):
        parent = key[:i]
        if parent in seen:
            raise ValueError(f"冲突的媒体目录: {'/'.join(parts)}")
        parents.add(parent)
    seen.add(key)


def _snapshot_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _snapshot_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _snapshot_strings(item)


def _referenced_media(db: Path) -> set[str]:
    references: set[str] = set()
    with closing(sqlite3.connect(f"{db.as_uri()}?immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("备份数据库完整性检查未通过")
        tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        for table in ("media_resource", "paper_question_media"):
            if table in tables:
                references.update(path for (path,) in conn.execute(f"SELECT storage_path FROM {table}"))
        for table, fields in _MEDIA_TEXT_COLUMNS.items():
            if table not in tables:
                continue
            columns = {column[1] for column in conn.execute(f"PRAGMA table_info({table})")}
            available = [name for name in fields if name in columns]
            if not available:
                continue
            for row in conn.execute(f"SELECT {', '.join(available)} FROM {table}"):
                for name, value in zip(available, row, strict=True):
                    if value is None:
                        continue
                    if name in _JSON_COLUMNS:
                        value = json.loads(value)
                    for text in _snapshot_strings(value):
                        for match in MARKDOWN_IMAGE.finditer(text):
                            if (path := media_storage_path(match[2])) is not None:
                                references.add(path)
    return references


def _require_media(references: set[str], members: Iterable[str]) -> None:
    missing = references.difference(members)
    if missing:
        raise ValueError(f"备份缺少数据库引用的媒体文件（{len(missing)} 个）: {min(missing)}")


def _copy_and_hash(source: BinaryIO, dest: BinaryIO) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    while chunk := source.read(65536):
        dest.write(chunk)
        digest.update(chunk)
        size += len(chunk)
    return size, digest.hexdigest()


def _raise_walk_error(error: OSError) -> None:
    raise error


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _archive_media(zf: zipfile.ZipFile, root: Path) -> dict[str, dict[str, int | str]]:
    media: dict[str, dict[str, int | str]] = {}
    seen: set[tuple[str, ...]] = set()
    parents: set[tuple[str, ...]] = set()
    if not _present(root):
        return media
    for directory, children, files in os.walk(root, onerror=_raise_walk_error):
        base = Path(directory)
        for child in children:
            if _is_link((base / child).lstat()):
                raise ValueError(f"媒体目录不能包含文件系统链接: {base / child}")
        for filename in files:
            file = base / filename
            relative = file.relative_to(root).as_posix()
            _mark_file(_media_path(relative), seen, parents)
            info = file.lstat()
            if _is_link(info) or not stat.S_ISREG(info.st_mode):
                raise ValueError(f"媒体文件不是普通文件: {relative}")
            with file.open("rb") as source, zf.open(f"media/{relative}", "w", force_zip64=True) as dest:
                size, sha256 = _copy_and_hash(source, dest)
            media[relative] = {"size_bytes": size, "sha256": sha256}
    return media


def create_backup(
    description: str | None = None,
    backup_dir: Path | None = None,
    media_root: Path | None = None,
    custom_db_path: Path | None = None,
) -> BackupItem:
    """创建包含数据库热快照、媒体文件与清单 Manifest 的完整备份归档包。"""
    b_dir = (backup_dir or Path(settings.backup_dir)).resolve()
    m_root = (media_root or Path(settings.media_root)).resolve()
    source_db = custom_db_path.resolve() if custom_db_path else get_sqlite_db_path()
    if b_dir.is_relative_to(m_root) or (source_db and source_db.is_relative_to(m_root)):
        raise ValueError("数据库和备份目录不能位于媒体目录内")

    backup_id = uuid.uuid4().hex[:12]
    created_at = utc_now()
    zip_filename = f"math_bank_backup_{created_at:%Y%m%d_%H%M%S}_{backup_id}.zip"
    final_zip_path = b_dir / zip_filename

    with storage_lock(source_db, m_root):
        b_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".backup-", dir=b_dir) as staging:
            tmp_db = Path(staging) / "database.db"
            safe_sqlite_backup_to_file(tmp_db, source_path=source_db)
            references = _referenced_media(tmp_db)
            tmp_zip = tmp_db.with_name("archive.tmp")
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                with tmp_db.open("rb") as source, zf.open("database.db", "w", force_zip64=True) as dest:
                    db_size, db_sha256 = _copy_and_hash(source, dest)
                media = _archive_media(zf, m_root)
                _require_media(references, media)
                media_total_bytes = sum(int(item["size_bytes"]) for item in media.values())
                manifest = {
                    "format_version": 2,
                    "backup_id": backup_id,
                    "created_at": created_at.isoformat(),
                    "app_name": settings.app_name,
                    "app_version": "0.1.0",
                    "database_filename": "database.db",
                    "database_sha256": db_sha256,
                    "database_size_bytes": db_size,
                    "media_file_count": len(media),
                    "media_total_bytes": media_total_bytes,
                    "media_files": media,
                    "description": description or "",
                    "retention_days": settings.backup_retention_days,
                }
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            zip_size = tmp_zip.stat().st_size
            os.replace(tmp_zip, final_zip_path)
        cleanup_old_backups(b_dir)

    logger.info(f"成功生成备份包 {zip_filename}（{len(media)} 个媒体文件，{zip_size} 字节）")

    return BackupItem(
        backup_id=backup_id,
        filename=zip_filename,
        size_bytes=zip_size,
        created_at=created_at.isoformat(),
        database_sha256=db_sha256,
        database_size_bytes=db_size,
        media_file_count=len(media),
        media_total_bytes=media_total_bytes,
        status="valid",
        description=description,
    )


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _matches_size(value: Any, expected: int) -> bool:
    return type(value) is int and value == expected


def _archive_inventory(zf: zipfile.ZipFile) -> tuple[dict[str, Any], dict[str, zipfile.ZipInfo]]:
    members: dict[str, zipfile.ZipInfo] = {}
    media: dict[str, zipfile.ZipInfo] = {}
    seen: set[tuple[str, ...]] = set()
    parents: set[tuple[str, ...]] = set()
    for entry in zf.infolist():
        name = entry.filename
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (name != entry.orig_filename or name in members or entry.is_dir()
                or mode not in (0, stat.S_IFREG) or entry.flag_bits & 1):
            raise ValueError(f"非法或重复的归档条目: {name!r}")
        if name.startswith("media/"):
            path = name[len("media/"):]
            _mark_file(_media_path(path), seen, parents)
            media[path] = entry
        elif name not in {"database.db", "manifest.json"}:
            raise ValueError(f"未知的归档条目: {name!r}")
        members[name] = entry

    if "manifest.json" not in members or "database.db" not in members:
        raise ValueError("备份包必须包含 manifest.json 和 database.db")
    manifest = json.loads(zf.read(members["manifest.json"]))
    if not isinstance(manifest, dict):
        raise ValueError("无效的备份清单")
    if (manifest.get("database_filename") != "database.db"
            or not _is_sha256(manifest.get("database_sha256"))
            or not _matches_size(manifest.get("database_size_bytes"), members["database.db"].file_size)):
        raise ValueError("数据库清单缺失或与归档不一致")
    if (not _matches_size(manifest.get("media_file_count"), len(media))
            or not _matches_size(manifest.get("media_total_bytes"), sum(f.file_size for f in media.values()))):
        raise ValueError("媒体数量或总字节数与清单不一致")

    version = manifest.get("format_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("不支持的备份格式版本")
    if version == 2 or "media_files" in manifest:
        records = manifest.get("media_files")
        if not isinstance(records, dict) or records.keys() != media.keys():
            raise ValueError("媒体文件列表与清单不一致")
        for path, entry in media.items():
            record = records[path]
            if (not isinstance(record, dict) or not _is_sha256(record.get("sha256"))
                    or not _matches_size(record.get("size_bytes"), entry.file_size)):
                raise ValueError(f"媒体清单记录无效: {path}")
    return manifest, media


def _extract_member(zf: zipfile.ZipFile, entry: str | zipfile.ZipInfo, path: Path) -> tuple[int, str]:
    with zf.open(entry) as source, path.open("xb") as dest:
        return _copy_and_hash(source, dest)


def list_backups(backup_dir: Path | None = None) -> list[BackupItem]:
    """列出指定目录下所有备份包，解析其 Manifest 并校验基本格式。"""
    b_dir = backup_dir or Path(settings.backup_dir)
    if not b_dir.exists():
        return []

    items: list[BackupItem] = []
    for file in sorted(b_dir.glob("math_bank_backup_*.zip"), reverse=True):
        size = file.stat().st_size
        try:
            with zipfile.ZipFile(file, "r") as zf:
                if "manifest.json" not in zf.namelist():
                    items.append(
                        BackupItem(
                            backup_id="unknown",
                            filename=file.name,
                            size_bytes=size,
                            created_at=utc_now().isoformat(),
                            database_sha256="",
                            database_size_bytes=0,
                            media_file_count=0,
                            media_total_bytes=0,
                            status="corrupt_missing_manifest",
                            description="清单文件缺失",
                        )
                    )
                    continue
                manifest_data, _ = _archive_inventory(zf)
                items.append(
                    BackupItem(
                        backup_id=manifest_data.get("backup_id", "unknown"),
                        filename=file.name,
                        size_bytes=size,
                        created_at=manifest_data.get("created_at", ""),
                        database_sha256=manifest_data.get("database_sha256", ""),
                        database_size_bytes=manifest_data.get("database_size_bytes", 0),
                        media_file_count=manifest_data.get("media_file_count", 0),
                        media_total_bytes=manifest_data.get("media_total_bytes", 0),
                        status="valid",
                        description=manifest_data.get("description"),
                    )
                )
        except Exception as err:
            logger.warning(f"读取备份包失败 {file.name}: {err}")
            items.append(
                BackupItem(
                    backup_id="unknown",
                    filename=file.name,
                    size_bytes=size,
                    created_at=utc_now().isoformat(),
                    database_sha256="",
                    database_size_bytes=0,
                    media_file_count=0,
                    media_total_bytes=0,
                    status="unreadable",
                    description=str(err),
                )
            )

    items.sort(key=lambda x: x.created_at, reverse=True)
    return items


def cleanup_old_backups(
    backup_dir: Path | None = None,
    max_count: int | None = None,
    retention_days: int | None = None,
) -> list[str]:
    """清理超出最大保留数量或保留天数的历史备份，始终保留至少最新的 1 个完整备份。"""
    b_dir = backup_dir or Path(settings.backup_dir)
    if not b_dir.exists():
        return []

    limit_count = max_count if max_count is not None else settings.backup_max_count
    limit_days = retention_days if retention_days is not None else settings.backup_retention_days

    all_backups = sorted(b_dir.glob("math_bank_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not all_backups:
        return []

    deleted_names: list[str] = []
    now = utc_now().timestamp()
    max_age_seconds = limit_days * 86400

    for idx, backup_file in enumerate(all_backups):
        # 始终保留最新 1 个备份
        if idx == 0:
            continue

        file_age = now - backup_file.stat().st_mtime
        should_delete = False

        if idx >= limit_count:
            should_delete = True
        elif file_age > max_age_seconds:
            should_delete = True

        if should_delete:
            try:
                backup_file.unlink()
                deleted_names.append(backup_file.name)
                logger.info(f"保留策略清理过期备份: {backup_file.name}")
            except Exception as err:
                logger.error(f"删除过期备份失败 {backup_file.name}: {err}")

    return deleted_names


def get_safe_backup_path(filename: str, backup_dir: Path | None = None) -> Path:
    """安全解析备份文件路径，防止路径遍历攻击 (Path Traversal)。"""
    b_dir = (backup_dir or Path(settings.backup_dir)).resolve()
    base_name = filename.strip()
    if (
        not base_name.endswith(".zip") or not base_name.startswith("math_bank_backup_")
        or "/" in base_name or "\\" in base_name
    ):
        raise ValueError("非法的备份文件名格式")
    _media_path(base_name)
    target_path = (b_dir / base_name).resolve()
    if target_path.parent != b_dir or not target_path.is_file():
        raise FileNotFoundError(f"备份文件不存在: {base_name}")
    return target_path


def delete_backup_file(filename: str, backup_dir: Path | None = None) -> bool:
    """安全删除指定名称的备份包。"""
    path = get_safe_backup_path(filename, backup_dir)
    path.unlink()
    logger.info(f"备份包已被删除: {filename}")
    return True


def _restore_targets(db_path: Path | None, media_root: Path | None) -> tuple[Path, Path]:
    db = db_path.resolve() if db_path else get_sqlite_db_path()
    media = (media_root or Path(settings.media_root)).resolve()
    if db is None:
        raise ValueError("无法获取有效的目标 SQLite 数据库路径")
    if (
        db.is_relative_to(media) or media.is_relative_to(db) or media.parent == media
        or media.is_relative_to(restore_state_path(db))
        or db.is_relative_to(restore_state_path(media))
    ):
        raise ValueError("数据库、媒体目录及其恢复暂存目录不能重叠；媒体目录不能是根目录")
    return db, media


def _present(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _write_state(file: Path, value: Any) -> None:
    temp = file.with_suffix(".tmp")
    with temp.open("x", encoding="utf-8") as handle:
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, file)


def _rollback_or_clean(db: Path, media: Path) -> bool:
    db_stage = restore_state_path(db)
    media_stage = restore_state_path(media)
    if not _present(db_stage) and not _present(media_stage):
        return False
    for stage, allowed in (
        (db_stage, {"switch.json", "switch.tmp", "new.db", "old.db", *(f"old.db{s}" for s in _DB_SIDECARS)}),
        (media_stage, {"database.json", "database.tmp", "new", "old"}),
    ):
        if _present(stage) and (
            _is_link(stage.lstat()) or not stage.is_dir() or any(p.name not in allowed for p in stage.iterdir())
        ):
            raise ValueError(f"无效的恢复暂存目录: {stage}")
    owner = media_stage / "database.json"
    if owner.exists() and Path(json.loads(owner.read_text(encoding="utf-8"))) != db:
        raise ValueError("媒体目录属于另一项未完成的恢复；请使用原配置处理")

    journal = db_stage / "switch.json"
    if journal.exists():
        state = json.loads(journal.read_text(encoding="utf-8"))
        if Path(state["media"]) != media:
            raise ValueError("发现未完成恢复；请使用发起恢复时的媒体目录")
        for original, moved in reversed(state["moves"]):
            source, dest = Path(original), Path(moved)
            # The journal precedes all moves; source absence also makes rollback resumable.
            if not _present(source) and _present(dest):
                os.replace(dest, source)
        journal.unlink()
    for stage in (media_stage, db_stage):
        if stage.exists():
            shutil.rmtree(stage)
    return True


def recover_interrupted_restore() -> bool:
    """Finish rollback (or cleanup after commit) without requiring the archive again."""
    db, media = _restore_targets(None, None)
    with storage_lock(db, media, exclusive=True):
        return _rollback_or_clean(db, media)


def _switch_storage(db: Path, media: Path, staged_db: Path, staged_media: Path) -> str | None:
    timestamp = utc_now().strftime("%Y%m%d_%H%M%S")
    previous_db = (
        db.with_name(f"{db.stem}_prerestore_{timestamp}_{uuid.uuid4().hex[:12]}.db")
        if db.exists() else None
    )
    old_db = previous_db or staged_db.with_name("old.db")
    moves = [(db.with_name(db.name + suffix), old_db.with_name(old_db.name + suffix))
             for suffix in ("", *_DB_SIDECARS) if _present(db.with_name(db.name + suffix))]
    if _present(media):
        moves.append((media, staged_media.with_name("old")))
    moves.extend(((staged_db, db), (staged_media, media)))
    journal = staged_db.with_name("switch.json")
    _write_state(journal, {"media": str(media), "moves": [[str(a), str(b)] for a, b in moves]})
    for source, dest in moves:
        os.replace(source, dest)
    # All moves completed: no future invocation may roll the old pair back.
    journal.unlink()
    return previous_db.name if previous_db else None


def _stage_archive(zip_path: Path, db: Path, media: Path) -> tuple[str, int]:
    try:
        with zipfile.ZipFile(zip_path) as zf:
            manifest, files = _archive_inventory(zf)
            size, sha256 = _extract_member(zf, "database.db", db)
            if size != manifest["database_size_bytes"] or sha256 != manifest["database_sha256"]:
                raise ValueError("数据库大小或 SHA256 与清单不一致")
            _require_media(_referenced_media(db), files)
            records = manifest.get("media_files")
            for relative, entry in files.items():
                destination = media.joinpath(*relative.split("/"))
                destination.parent.mkdir(parents=True, exist_ok=True)
                size, checksum = _extract_member(zf, entry, destination)
                if size != entry.file_size or (records is not None and checksum != records[relative]["sha256"]):
                    raise ValueError(f"媒体大小或 SHA256 与清单不一致: {relative}")
    except (zipfile.BadZipFile, NotImplementedError, sqlite3.DatabaseError) as error:
        raise ValueError(f"备份包检验失败: {error}") from error
    return sha256, len(files)


def restore_from_backup(
    backup_file: Path | str,
    target_db_path: Path | None = None,
    target_media_root: Path | None = None,
) -> RestoreResponse:
    """Restore a validated data/media pair while service and maintenance writers are stopped."""
    db, media = _restore_targets(target_db_path, target_media_root)
    with storage_lock(db, media, exclusive=True):
        if (db.exists() and not db.is_file()) or (media.exists() and not media.is_dir()):
            raise ValueError("恢复目标必须分别为 SQLite 文件和媒体目录")
        _rollback_or_clean(db, media)
        zip_path = get_safe_backup_path(backup_file) if isinstance(backup_file, str) else backup_file.resolve()
        if zip_path.is_relative_to(media) or zip_path == db:
            raise ValueError("备份包不能位于待恢复的媒体目录内或使用目标数据库路径")

        db_stage = restore_state_path(db)
        media_stage = restore_state_path(media)
        staged_db = db_stage / "new.db"
        staged_media = media_stage / "new"
        try:
            db_stage.mkdir(mode=0o700)
            media_stage.mkdir(mode=0o700)
            _write_state(media_stage / "database.json", str(db))
            staged_media.mkdir()
            actual_sha256, restored_media_count = _stage_archive(zip_path, staged_db, staged_media)
            pre_restore_bak_name = _switch_storage(db, media, staged_db, staged_media)
        finally:
            # Covers both successful cleanup and exceptions, including Ctrl+C during a move.
            _rollback_or_clean(db, media)

    logger.info(
        f"成功从备份 {zip_path.name} 恢复系统数据 (媒体文件: {restored_media_count} 个)"
    )

    return RestoreResponse(
        status="success",
        message="数据恢复成功完成",
        restored_at=utc_now().isoformat(),
        backup_filename=zip_path.name,
        pre_restore_backup=pre_restore_bak_name,
        database_sha256=actual_sha256,
        media_file_count=restored_media_count,
    )
