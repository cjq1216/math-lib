"""Cooperative local filesystem locks for service and offline maintenance processes."""

import errno
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import BinaryIO

from sqlalchemy.engine import make_url

if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class _Overlapped(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _lock_file = ctypes.WinDLL("kernel32", use_last_error=True).LockFileEx
    _lock_file.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(_Overlapped),
    )
    _lock_file.restype = wintypes.BOOL

    def _try_lock(file: BinaryIO, exclusive: bool) -> bool:
        # LOCKFILE_FAIL_IMMEDIATELY | optional LOCKFILE_EXCLUSIVE_LOCK.
        if _lock_file(msvcrt.get_osfhandle(file.fileno()), 1 | (2 if exclusive else 0),
                      0, 1, 0, ctypes.byref(_Overlapped())):
            return True
        error = ctypes.get_last_error()
        if error == 33:  # ERROR_LOCK_VIOLATION
            return False
        raise ctypes.WinError(error)

else:
    import fcntl

    def _try_lock(file: BinaryIO, exclusive: bool) -> bool:
        try:
            fcntl.flock(file.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                return False
            raise
        return True


class StorageBusyError(RuntimeError):
    """The configured storage is in use or awaits interrupted-restore recovery."""


def sqlite_database_path(database_url: str) -> Path | None:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    return Path(url.database).resolve()


def restore_state_path(path: Path) -> Path:
    return path.with_name(f".{path.name}.restore")


@contextmanager
def storage_lock(*paths: Path | None, exclusive: bool = False) -> Iterator[None]:
    """Keep stable sibling lock files; closing their handles releases the OS locks."""
    resources = sorted({path.resolve() for path in paths if path is not None})
    with ExitStack() as stack:
        for resource in resources:
            lock_path = resource.with_name(f".{resource.name}.lock")
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock = stack.enter_context(lock_path.open("a+b"))
            if not _try_lock(lock, exclusive):
                raise StorageBusyError("数据存储正在使用；请停止所有后端进程及其他数据操作后再恢复。")
        if not exclusive and any(
            state.exists() or state.is_symlink() for state in map(restore_state_path, resources)
        ):
            raise StorageBusyError("存在未完成的恢复；请保持服务停止并运行 python -m app.cli.backup recover。")
        yield
