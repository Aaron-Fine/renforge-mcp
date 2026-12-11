"""Launch a Ren'Py project with the RenForge bridge injected.

Injects ``bridge.rpy`` into ``<project>/game/``, starts the game, waits for the
bridge to publish ready metadata under ``<project state>/control/bridge.json``,
and returns a connected :class:`~renforge.bridge.client.BridgeClient`. Closing the
session force-kills the game and removes owned control metadata and injected files.
"""

from __future__ import annotations

import errno
import json
import logging
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys  # retained for tests that patch renforge.bridge.launcher.sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final, Iterator

from .guard import guard_block, guard_rpy
from ..launch_env import (
    LaunchError,
    detect_environment,
    resolve_audio_strategy,
    resolve_display_strategy,
)
from ..project import RenpyProject
from ..save_isolation import LaunchIsolation, classify_savedir, resolve_launch_isolation
from ..sdk import RenpySdk, require_supported_runtime
from .artifacts import (
    ArtifactOwnershipError,
    allocate_and_materialize,
    bridge_basename,
    editor_basename,
    remove_owned_artifacts,
    session_init_basename,
)
from .client import BridgeClient, BridgeConfig, BridgeProtocolError
from .control import read_bridge_info, write_starting_bridge_info
from ..editor import BridgeRuntimeProbe, EditorCoordinator, EditorEndpoint
from ..util.files import PrivatePathError, ensure_nofollow_directory, ensure_private_directory, is_link
from ..session_registry import canonical_project_path
from ..state import control_dir, state_root

_BRIDGE_RESOURCE: Path = Path(__file__).parent / "bridge.rpy"
_EDITOR_RESOURCE: Path = Path(__file__).parent / "editor.rpy"
_EDITOR_SCREENS_RESOURCE: Path = Path(__file__).parent / "screens"
_EDITOR_ASSETS_RESOURCE: Path = Path(__file__).parent / "editor_assets"
_EDITOR_DEFAULT_LANGUAGE: str = "en"
_EDITOR_SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "zh-CN")
# Languages Ren'Py's bundled font cannot draw: its own documentation says it
# omits Chinese, Japanese and Korean for size reasons.
_EDITOR_CJK_LANGUAGES: frozenset[str] = frozenset({"zh-CN"})

_BRIDGE_STARTUP_ERROR_PREFIX: str = "RENFORGE_BRIDGE_STARTUP_ERROR="
STARTUP_TIMEOUT_ENV: str = "RENFORGE_STARTUP_TIMEOUT"
TRANSITIONS_ENV: str = "RENFORGE_TRANSITIONS"
VSYNC_ENV: str = "RENFORGE_VSYNC"
# Launch runs in the background and a process that exits fails at once, so
# this only bounds a game that hangs. The first run of a large game can spend
# well over a minute building caches.
DEFAULT_STARTUP_TIMEOUT: float = 180.0

_BRIDGE_STARTUP_ERROR_CODES: frozenset[str] = frozenset(
    {
        "BRIDGE_MANIFEST_PUBLICATION_FAILED",
        "BRIDGE_INFO_CONFLICT",
        "BRIDGE_MANIFEST_IDENTITY_MISMATCH",
    }
)


def default_startup_timeout() -> float:
    """Server-wide startup deadline: ``RENFORGE_STARTUP_TIMEOUT`` seconds, or 180."""
    raw = os.environ.get(STARTUP_TIMEOUT_ENV, "").strip()
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_STARTUP_TIMEOUT
    return value if math.isfinite(value) and value > 0 else DEFAULT_STARTUP_TIMEOUT


class _LockPathUnsafe(Exception):
    """Lock path failed private-path validation; never repair."""


class ProjectBridgeLock:
    """A non-blocking, process-wide lock for one project's bridge artifacts.

    Owns ``<project state>/control/bridge.lock``. ``acquire()``
    validates/creates the private control directory before touching the lock.
    """

    def __init__(self, project_root: Path):
        self.project_root = Path(project_root)
        self.path = control_dir(self.project_root) / "bridge.lock"
        self._file: Any | None = None
        self.is_deferred = False
        self.owned_session_id: str | None = None

    def acquire(self) -> None:
        if self._file is not None:
            return
        try:
            ensure_private_directory(self.path.parent)
        except PrivatePathError as exc:
            raise LaunchError(
                "BRIDGE_CONTROL_DIRECTORY_UNSAFE",
                exc.message,
                phase="preparing_control_directory",
                suggested_fix="Remove unsafe paths in the project's RenForge control folder and retry.",
            ) from exc

        try:
            lock_file = self._open_lock_file()
        except _LockPathUnsafe as exc:
            raise LaunchError(
                "BRIDGE_CONTROL_DIRECTORY_UNSAFE",
                str(exc),
                phase="preparing_control_directory",
                suggested_fix="Remove unsafe paths in the project's RenForge control folder and retry.",
            ) from exc
        except OSError as exc:
            raise LaunchError(
                "BRIDGE_PROJECT_LOCK_FAILED",
                f"Could not open the project bridge lock: {exc}",
                phase="acquiring_project_lock",
                suggested_fix="Check write permissions in the project's RenForge control folder.",
            ) from exc

        try:
            self._lock_file(lock_file)
        except OSError as exc:
            try:
                lock_file.close()
            except OSError:
                pass
            if self._is_lock_contention(exc):
                raise LaunchError(
                    "BRIDGE_PROJECT_LOCKED",
                    f"Another RenForge bridge session is active for {self.project_root}.",
                    phase="acquiring_project_lock",
                    suggested_fix=(
                        "Stop the existing session before launching another for this project."
                    ),
                ) from exc
            raise LaunchError(
                "BRIDGE_PROJECT_LOCK_FAILED",
                f"Could not lock the project bridge: {exc}",
                phase="acquiring_project_lock",
                suggested_fix="Check write permissions in the project's RenForge control folder.",
            ) from exc
        self._file = lock_file

    def release(self) -> None:
        if self._file is None:
            return
        lock_file, self._file = self._file, None
        try:
            self._unlock_file(lock_file)
        finally:
            lock_file.close()

    def _open_lock_file(self) -> Any:
        if os.name == "nt":
            return self._open_lock_file_windows()
        return self._open_lock_file_posix()

    def _open_lock_file_posix(self) -> Any:
        import stat as stat_mod

        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        try:
            fd = os.open(str(self.path), flags, 0o600)
        except OSError as exc:
            if self._posix_open_is_unsafe(exc):
                raise _LockPathUnsafe(f"bridge lock path is unsafe: {self.path}") from exc
            raise

        try:
            st = os.fstat(fd)
            if not stat_mod.S_ISREG(st.st_mode):
                raise _LockPathUnsafe(f"bridge lock is not a regular file: {self.path}")
            if st.st_uid != os.geteuid():
                raise _LockPathUnsafe(
                    f"bridge lock is not owned by the current user: {self.path}"
                )
            if (st.st_mode & 0o777) != 0o600:
                raise _LockPathUnsafe(f"bridge lock mode must be 0600: {self.path}")
            try:
                path_st = os.lstat(str(self.path))
            except OSError as exc:
                raise _LockPathUnsafe(f"bridge lock path is unsafe: {self.path}") from exc
            if stat_mod.S_ISLNK(path_st.st_mode):
                raise _LockPathUnsafe(f"bridge lock must not be a symlink: {self.path}")
            if path_st.st_dev != st.st_dev or path_st.st_ino != st.st_ino:
                raise _LockPathUnsafe(
                    f"bridge lock identity changed during open: {self.path}"
                )
            return os.fdopen(fd, "r+b", closefd=True)
        except _LockPathUnsafe:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        except OSError as exc:
            try:
                os.close(fd)
            except OSError:
                pass
            raise _LockPathUnsafe(f"bridge lock path is unsafe: {self.path}") from exc

    def _posix_open_is_unsafe(self, exc: OSError) -> bool:
        if exc.errno in {errno.ELOOP, getattr(errno, "EMLINK", -1)}:
            return True
        if exc.errno in {errno.EPERM, errno.EACCES} and self.path.is_symlink():
            return True
        message = str(exc).lower()
        if "symbolic link" in message or "symlink" in message:
            return True
        try:
            if self.path.is_symlink():
                return True
        except OSError:
            pass
        return False

    def _open_lock_file_windows(self) -> Any:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        from ..util import files as private_files

        # Any reparse point, as for every RenForge control file: is_link
        # passes the ones that do not redirect (cloud placeholders).
        try:
            unsafe = private_files.is_link_or_reparse_point(self.path)
        except private_files.PrivatePathError as exc:
            raise _LockPathUnsafe(f"bridge lock path is unsafe: {self.path}") from exc
        if unsafe:
            raise _LockPathUnsafe(f"bridge lock must not be a reparse point: {self.path}")

        GENERIC_READ = 0x80000000
        GENERIC_WRITE = 0x40000000
        FILE_SHARE_READ = 0x00000001
        FILE_SHARE_WRITE = 0x00000002
        OPEN_ALWAYS = 4
        FILE_ATTRIBUTE_NORMAL = 0x00000080
        FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
        FILE_TYPE_DISK = 0x0001
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        ERROR_ALREADY_EXISTS = 183

        create_file = ctypes.windll.kernel32.CreateFileW  # type: ignore[attr-defined]
        create_file.restype = wintypes.HANDLE
        handle = create_file(
            str(self.path),
            GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_ALWAYS,
            FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT,
            None,
        )
        if handle == INVALID_HANDLE_VALUE:
            error = ctypes.GetLastError()
            raise OSError(error, f"CreateFileW failed for {self.path}")

        created_new = ctypes.GetLastError() != ERROR_ALREADY_EXISTS
        try:
            file_type = ctypes.windll.kernel32.GetFileType(handle)  # type: ignore[attr-defined]
            if file_type != FILE_TYPE_DISK:
                raise _LockPathUnsafe(f"bridge lock is not a regular file: {self.path}")

            class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("dwFileAttributes", wintypes.DWORD),
                    ("ftCreationTime", wintypes.FILETIME),
                    ("ftLastAccessTime", wintypes.FILETIME),
                    ("ftLastWriteTime", wintypes.FILETIME),
                    ("dwVolumeSerialNumber", wintypes.DWORD),
                    ("nFileSizeHigh", wintypes.DWORD),
                    ("nFileSizeLow", wintypes.DWORD),
                    ("nNumberOfLinks", wintypes.DWORD),
                    ("nFileIndexHigh", wintypes.DWORD),
                    ("nFileIndexLow", wintypes.DWORD),
                ]

            info = BY_HANDLE_FILE_INFORMATION()
            # Prefer c_void_p for the out-struct (POINTER identity is flaky when
            # the Structure class is defined inside the function). Skip binding
            # when tests inject a plain Python method without .argtypes.
            get_info = ctypes.windll.kernel32.GetFileInformationByHandle  # type: ignore[attr-defined]
            if hasattr(get_info, "argtypes"):
                get_info.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
                get_info.restype = wintypes.BOOL
            if not get_info(handle, ctypes.byref(info)):
                raise OSError(
                    ctypes.GetLastError(),
                    f"GetFileInformationByHandle failed for {self.path}",
                )
            FILE_ATTRIBUTE_REPARSE_POINT = 0x400
            FILE_ATTRIBUTE_DIRECTORY = 0x10
            if info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT:
                raise _LockPathUnsafe(
                    f"bridge lock must not be a reparse point: {self.path}"
                )
            if info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY:
                raise _LockPathUnsafe(f"bridge lock is not a regular file: {self.path}")

            # CRT owns the HANDLE after open_osfhandle; do not CloseHandle it.
            fd = msvcrt.open_osfhandle(int(handle), os.O_RDWR)
            handle = None
            try:
                lock_file = os.fdopen(fd, "r+b", closefd=True)
            except BaseException:
                os.close(fd)
                raise
            try:
                if created_new:
                    private_files._win_set_protected_dacl(self.path)
                private_files._win_validate_protected_dacl(self.path)
            except BaseException as exc:
                try:
                    lock_file.close()
                except OSError:
                    pass
                if isinstance(exc, _LockPathUnsafe):
                    raise
                raise _LockPathUnsafe(
                    f"bridge lock DACL is unsafe: {self.path}"
                ) from exc
            return lock_file
        finally:
            if handle is not None:
                ctypes.windll.kernel32.CloseHandle(handle)  # type: ignore[attr-defined]

    @staticmethod
    def _is_lock_contention(exc: OSError) -> bool:
        if exc.errno in {errno.EACCES, errno.EAGAIN, getattr(errno, "EWOULDBLOCK", errno.EAGAIN)}:
            return True
        winerror = getattr(exc, "winerror", None)
        if winerror in {33, 32}:  # ERROR_LOCK_VIOLATION / ERROR_SHARING_VIOLATION
            return True
        return False

    @staticmethod
    def _lock_file(lock_file: Any) -> None:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            if not lock_file.read(1):
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            return

        import fcntl

        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    @staticmethod
    def _unlock_file(lock_file: Any) -> None:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            return

        import fcntl

        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)



_DEFERRED_LOCKS: set[ProjectBridgeLock] = set()
_LOG = logging.getLogger(__name__)

def bridge_payload() -> bytes:
    """Build one owned bridge artifact with the canonical gameplay contract."""
    source = (Path(__file__).parent.parent / "interaction.py").read_text(encoding="utf-8")
    template = _BRIDGE_RESOURCE.read_text(encoding="utf-8")
    marker = '"__RENFORGE_INTERACTION_SOURCE__"'
    if template.count(marker) != 1:
        raise ValueError("bridge must contain exactly one gameplay contract marker")
    return guard_block(template.replace(marker, repr(source))).encode("utf-8")


def _editor_screen_sources() -> list[Path]:
    """The region screens, in a stable order.

    One file per panel is what makes the UI work parallel: six authors touch six
    files instead of queueing on one. Ren'Py does not care how the source was
    organised, so they are concatenated at injection time.
    """
    if not _EDITOR_SCREENS_RESOURCE.is_dir():
        return []
    return sorted(_EDITOR_SCREENS_RESOURCE.glob("*.rpy"))


def _editor_payload() -> bytes:
    """The single artifact injected into the game, built from every source file.

    Keeping one injected file keeps one manifest entry, one digest, one cleanup
    path — the whole ownership contract stays as narrow as it was — while the
    sources stay split for the people writing them.
    """
    parts = [_EDITOR_RESOURCE.read_text(encoding="utf-8")]
    for path in _editor_screen_sources():
        parts.append("\n\n" + path.read_text(encoding="utf-8"))
    # The editor's screens and later blocks use the imports of its earlier
    # blocks as store names, so only builtins are made private.
    return guard_rpy("".join(parts), imports=False).encode("utf-8")


def _editor_asset_sources() -> list[tuple[str, Path]]:
    """Every shipped editor asset, as ``(relative posix path, absolute source)``.

    The editor used to be a lone ``.rpy``. Rounded frames, icons and the locale
    catalogues cannot be expressed in screen language, so they travel beside it
    as real files. An absent or empty resource directory is normal and yields no
    assets, which keeps the whole asset path inert until something ships in it.
    """
    if not _EDITOR_ASSETS_RESOURCE.is_dir():
        return []
    return [
        (path.relative_to(_EDITOR_ASSETS_RESOURCE).as_posix(), path)
        for path in sorted(_EDITOR_ASSETS_RESOURCE.rglob("*"))
        if path.is_file()
    ]


def _editor_font_candidates() -> tuple[Path, ...]:
    """System fonts that cover Chinese, most likely first, by platform."""
    if sys.platform == "darwin":
        names = (
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/System/Library/Fonts/Supplemental/Songti.ttc",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        )
    elif os.name == "nt":
        names = (
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
        )
    else:
        names = (
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/arphic/uming.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        )
    return tuple(Path(name) for name in names)


def _prepare_editor_asset_payloads() -> tuple[list[tuple[str, bytes]], str]:
    """Ship editor assets (and optional CJK font) as ``(relative path, bytes)``."""
    files: list[tuple[str, bytes]] = []
    for relative, source in _editor_asset_sources():
        files.append((relative, source.read_bytes()))
    font_relative = ""
    if _editor_language() in _EDITOR_CJK_LANGUAGES:
        for candidate in _editor_font_candidates():
            try:
                if not candidate.is_file():
                    continue
                payload = candidate.read_bytes()
            except OSError:
                continue
            font_relative = "fonts/cjk%s" % (candidate.suffix.lower() or ".ttf")
            files.append((font_relative, payload))
            break
    files.sort(key=lambda item: item[0])
    return files, font_relative


def _editor_language() -> str:
    """The editor's interface language, which follows RenForge — never the game.

    Changing the host game's language would rebuild its styles and replay its
    translation blocks, so the overlay carries its own catalogue instead.
    """
    requested = os.environ.get("RENFORGE_LANG", "").strip()
    return requested if requested in _EDITOR_SUPPORTED_LANGUAGES else _EDITOR_DEFAULT_LANGUAGE


def _editor_environment(
    endpoint: EditorEndpoint, *, assets_dirname: str, font_relative: str = ""
) -> dict[str, str]:
    language = _editor_language()
    # A language with no font to draw it renders as empty boxes. Readable
    # English is a better answer than an interface the user cannot read at all.
    if language in _EDITOR_CJK_LANGUAGES and not font_relative:
        language = _EDITOR_DEFAULT_LANGUAGE
    return {
        "RENFORGE_EDITOR_HOST": endpoint.host,
        "RENFORGE_EDITOR_PORT": str(endpoint.port),
        "RENFORGE_EDITOR_TOKEN": endpoint.token,
        "RENFORGE_EDITOR_PROTOCOL": str(endpoint.protocol_version),
        "RENFORGE_EDITOR_ASSETS": assets_dirname,
        "RENFORGE_EDITOR_LANG": language,
        "RENFORGE_EDITOR_FONT": font_relative,
    }


def _existing_paths(root: Path) -> list[Path]:
    """Every existing path under ``root``, so a partial delete can be reported.

    A linked folder is listed but never walked: rmtree removes the link, not
    what it points to. That includes a Windows junction, which os.walk would
    otherwise descend into (a whole user profile, say) on every stop.
    """
    if not root.exists():
        return []
    paths: list[Path] = []
    for current, directories, filenames in os.walk(root):
        base = Path(current)
        paths.append(base)
        paths.extend(base / name for name in filenames)
        linked = [name for name in directories if _is_link_or_unreadable(base / name)]
        paths.extend(base / name for name in linked)
        directories[:] = [name for name in directories if name not in linked]
    return paths


def _is_link_or_unreadable(path: Path) -> bool:
    """A link or junction, or a path whose attributes cannot be read: not walked."""
    try:
        return is_link(path)
    except (PrivatePathError, OSError):
        # is_link raises the lstat error itself (a folder listed without
        # search permission, unreadable attributes on Windows).
        return True


def _entry_gone(path: Path) -> bool:
    """Whether the entry itself is gone; a dangling link left behind is not."""
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _deletion_receipt(project_root: Path, path: Path) -> str:
    """Render a removed path for ``files_deleted``.

    Paths inside the project stay project-relative POSIX; a temporary savedir
    usually lives outside the project and stays absolute.
    """
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except (OSError, ValueError):
        return path.as_posix()


def remove_bridge_artifacts(
    project_root: Path,
    *,
    expected_session_id: str | None = None,
    remove_bridge_info: bool = True,
    removed: list[str] | None = None,
) -> bool:
    """Remove schema-3 owned session artifacts after full ownership validation.

    Returns ``False`` when no ownership manifest exists and ``True`` after a
    complete proven removal. Legacy fixed names, ``traceback.txt``,
    ``errors.txt``, and unowned pre-migration metadata are never touched.
    ``remove_bridge_info=False`` removes only source and asset artifacts.
    When ``removed`` is given, deleted project-relative POSIX paths are
    appended to it.
    """
    try:
        return remove_owned_artifacts(
            Path(project_root),
            expected_session_id=expected_session_id,
            remove_bridge_info=remove_bridge_info,
            removed=removed,
        )
    except ArtifactOwnershipError as exc:
        # Preserve fail-closed cleanup for BridgeSession retries.
        raise RuntimeError(exc.message) from exc


class BridgeSession:
    """A running game plus a connected bridge client. Use as a context manager."""

    def __init__(
        self,
        process: subprocess.Popen,
        client: BridgeClient,
        project_root: Path,
        headless: bool = False,
        *,
        display_mode: str = "native",
        temporary_savedir: Path | None = None,
        temporary_home: Path | None = None,
        session_root: Path | None = None,
        cleanup_savedir: bool = False,
        environment: dict[str, Any] | None = None,
        startup_ms: int | None = None,
        phases: list[dict[str, Any]] | None = None,
        project_lock: ProjectBridgeLock | None = None,
        editor_coordinator: EditorCoordinator | None = None,
        isolation: LaunchIsolation | None = None,
        session_id: str | None = None,
    ):
        self.process = process
        self.client = client
        self.headless = headless
        self.display_mode = display_mode
        self.temporary_savedir = temporary_savedir
        self.temporary_home = temporary_home
        self.session_root = session_root
        self.cleanup_savedir = cleanup_savedir
        self.environment = environment or {}
        self.startup_ms = startup_ms
        self.startup_warning: str | None = None
        self.phases = phases or []
        self.editor = editor_coordinator is not None
        self.isolation = isolation
        self.session_id = session_id
        self._project_root = project_root
        self._cleaned: dict[str, Any] = {}
        self._project_lock = project_lock
        self._editor_coordinator = editor_coordinator
        self._close_lock = threading.Lock()
        self._closed = False
        self._close_result: dict[str, Any] | None = None

    @property
    def project_root(self) -> Path:
        return self._project_root

    def __enter__(self) -> "BridgeSession":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    @property
    def closed(self) -> bool:
        """Whether teardown completed and project ownership was released."""
        return self._closed

    @contextmanager
    def holding_open(self) -> Iterator[bool]:
        """Keep :meth:`close` waiting while the caller writes into this session.

        Yields ``False`` when the session is closed or its game has exited:
        no game would read what the caller writes, and the next stop removes
        it. Copying into the session root while a stop removes it would leave
        files nothing cleans up, or make the removal fail and leave the
        session half-closed.
        """
        with self._close_lock:
            yield not self._closed and self.process.poll() is None

    def close(self, timeout: float = 10.0) -> dict[str, Any]:
        """Stop the game, Xvfb group if any, and temporary session files."""
        with self._close_lock:
            if self._closed:
                result = dict(
                    self._close_result
                    or {"cleaned": self._cleaned, "failed": ["close"]}
                )
                # A receipt belongs to the call that performed the deletion.
                # This call deleted nothing, so it must not claim the paths an
                # earlier close already removed.
                result["files_deleted"] = []
                return result
            self._close_result = self._close_resources(timeout)
            ownership_failures = {
                "process_alive",
                "bridge_artifacts",
                "temporary_savedir",
                "session_root",
                "editor_coordinator",
            }
            if ownership_failures.intersection(self._close_result.get("failed", [])):
                return self._close_result
            if self._project_lock is not None:
                self._project_lock.release()
                self._project_lock = None
            self._closed = True
            return self._close_result

    def _close_resources(self, timeout: float) -> dict[str, Any]:
        cleaned: dict[str, Any] = {
            "renpy_process": False,
            "process_group": False,
            "bridge_artifacts": False,
            "temporary_savedir": False,
            "session_root": False,
            "editor_coordinator": self._editor_coordinator is None,
        }
        failed: list[str] = []
        removed: list[str] = []

        if self._editor_coordinator is not None:
            try:
                self._editor_coordinator.close(timeout=timeout)
                self._editor_coordinator = None
                cleaned["editor_coordinator"] = True
            except Exception:
                failed.append("editor_coordinator")

        if self.process.poll() is None:
            if self.headless or self.display_mode == "xvfb":
                # The tracked process is the xvfb-run wrapper: SIGKILL on it
                # alone would orphan the game and the Xvfb server, so kill the
                # whole process group (created via start_new_session).
                try:
                    os.killpg(os.getpgid(self.process.pid), signal.SIGKILL)
                    cleaned["process_group"] = True
                except (ProcessLookupError, PermissionError):
                    try:
                        self.process.kill()
                    except Exception:
                        failed.append("renpy_process")
            else:
                try:
                    self.process.kill()
                except Exception:
                    failed.append("renpy_process")
            try:
                self.process.wait(timeout=timeout)
            except Exception:
                failed.append("renpy_wait")
            if self.process.poll() is None:
                failed.append("process_alive")
                self._cleaned = cleaned
                return {"cleaned": cleaned, "failed": failed, "files_deleted": removed}
            cleaned["renpy_process"] = True
        else:
            # Already exited: reap it so it does not linger as a zombie.
            try:
                self.process.wait()
                cleaned["renpy_process"] = True
            except Exception:
                pass

        try:
            expected = (
                self._project_lock.owned_session_id
                if self._project_lock is not None
                else None
            )
            remove_bridge_artifacts(
                self._project_root,
                expected_session_id=expected,
                removed=removed,
            )
            cleaned["bridge_artifacts"] = True
        except Exception:
            failed.append("bridge_artifacts")

        # An isolated session's root holds its savedir and HOME; without one,
        # a temporary savedir stands alone.
        cleanup_target = self.session_root if self.session_root is not None else self.temporary_savedir
        if self.cleanup_savedir and cleanup_target is not None:
            is_root = self.session_root is not None
            # A failed rmtree may still have removed part of the tree, and the
            # receipt has to name what is actually gone rather than nothing.
            known_paths = _existing_paths(cleanup_target)
            removed_all = True
            try:
                shutil.rmtree(cleanup_target, ignore_errors=False)
            except FileNotFoundError:
                # Already gone: cleanup succeeded, but nothing was deleted.
                pass
            except Exception:
                removed_all = False
                for path in sorted(known_paths, key=lambda item: len(item.parts), reverse=True):
                    if _entry_gone(path):
                        removed.append(_deletion_receipt(self._project_root, path))
            else:
                removed.append(_deletion_receipt(self._project_root, cleanup_target))
            if removed_all:
                cleaned["temporary_savedir"] = True
                if is_root:
                    cleaned["session_root"] = True
            else:
                failed.append("session_root" if is_root else "temporary_savedir")

        self._cleaned = cleaned
        result: dict[str, Any] = {"cleaned": cleaned, "files_deleted": removed}
        if failed:
            result["failed"] = failed
        return result


def _raise_if_cancelled(cancel_event: threading.Event | None, *, phase: str) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise LaunchError(
            "LAUNCH_CANCELLED",
            "Launch was cancelled.",
            phase=phase,
        )


def _is_bridge_token(value: str | None) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(ch in "0123456789abcdef" for ch in value)
    )


class _BoundedPipeReader:
    """Drain one child pipe into a bounded ring and watch for startup markers."""

    def __init__(
        self,
        stream: Any | None,
        *,
        watch_startup: bool = False,
        startup_event: threading.Event | None = None,
        startup_code: list[str | None] | None = None,
    ):
        self._stream = stream
        self._watch_startup = watch_startup
        self._startup_event = startup_event
        self._startup_code = startup_code
        self._chunks: list[bytes] = []
        self._size = 0
        self._line_buffer = bytearray()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        if stream is not None:
            self._thread = threading.Thread(
                target=self._run,
                name="renforge-bridge-pipe-reader",
                daemon=True,
            )
            self._thread.start()

    def _run(self) -> None:
        stream = self._stream
        if stream is None:
            return
        try:
            while True:
                if hasattr(stream, "read1"):
                    chunk = stream.read1(4096)
                elif hasattr(stream, "fileno"):
                    try:
                        chunk = os.read(stream.fileno(), 4096)
                    except (OSError, AttributeError):
                        chunk = stream.read(4096)
                else:
                    chunk = stream.read(4096)
                if not chunk:
                    break
                self._append(chunk)
                if self._watch_startup:
                    self._scan_startup_chunk(chunk)
        except Exception:
            pass

    def _append(self, chunk: bytes) -> None:
        with self._lock:
            self._chunks.append(chunk)
            self._size += len(chunk)
            while self._size > 64 * 1024 and self._chunks:
                dropped = self._chunks.pop(0)
                self._size -= len(dropped)

    def _scan_startup_chunk(self, chunk: bytes) -> None:
        if self._startup_event is None or self._startup_event.is_set():
            return
        with self._lock:
            self._line_buffer.extend(chunk)
            if len(self._line_buffer) > 64 * 1024:
                self._line_buffer = self._line_buffer[-64 * 1024 :]
            while b"\n" in self._line_buffer:
                line_bytes, _, rest = self._line_buffer.partition(b"\n")
                self._line_buffer = bytearray(rest)
                if line_bytes.endswith(b"\r"):
                    line_bytes = line_bytes[:-1]
                line_str = line_bytes.decode("utf-8", "replace")
                if line_str.startswith(_BRIDGE_STARTUP_ERROR_PREFIX):
                    code = line_str[len(_BRIDGE_STARTUP_ERROR_PREFIX) :]
                    if code in _BRIDGE_STARTUP_ERROR_CODES:
                        if self._startup_code is not None:
                            self._startup_code[0] = code
                        self._startup_event.set()
                        return

    def tail(self) -> bytes:
        with self._lock:
            return b"".join(self._chunks)

    def join(self, timeout: float = 1.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)


_GAME_ERROR_FILES: Final = ("traceback.txt", "errors.txt")
# How long the bridge may still come up after the game wrote an error report.
_GAME_ERROR_GRACE_S: Final = 3.0


def _game_error_stamps(project_root: Path) -> dict[str, tuple[int, int] | None]:
    stamps: dict[str, tuple[int, int] | None] = {}
    for name in _GAME_ERROR_FILES:
        try:
            stat = (project_root / name).stat()
        except OSError:
            stamps[name] = None
        else:
            stamps[name] = (stat.st_mtime_ns, stat.st_size)
    return stamps


def _new_game_error(project_root: Path, before: dict[str, tuple[int, int] | None]) -> dict[str, str] | None:
    """The error report Ren'Py wrote during this launch, if any.

    An exception or script error during init shows Ren'Py's error screen, so
    the bridge never comes up; the report says why.
    """
    for name, stamp in _game_error_stamps(project_root).items():
        if stamp is None or stamp == before.get(name) or stamp[1] == 0:
            continue
        try:
            text = (project_root / name).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        return {"file": name, "text": text}
    return None


def _log_tail(project_root: Path, since_ns: int, lines: int = 8) -> list[str]:
    """The last lines of the log.txt this launch wrote, or [] for an older one.

    Where the log stops says how far startup got: at window or GL setup the
    window never opened, which a launch timeout alone does not say.
    """
    path = project_root / "log.txt"
    try:
        if path.stat().st_mtime_ns < since_ns:
            return []
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    return [line.rstrip() for line in text.splitlines() if line.strip()][-lines:]


def _scripts_compiled_since(project_root: Path, since_ns: int, session_id: str) -> bool:
    """Whether Ren'Py wrote any of the game's own .rpyc under game/ since ``since_ns``.

    The scripts RenForge injects for ``session_id`` are new on every launch, so
    Ren'Py always compiles them; they do not count.
    """
    own = {basename(session_id) + "c" for basename in (session_init_basename, bridge_basename, editor_basename)}
    for directory, _dirs, files in os.walk(project_root / "game"):
        for name in files:
            if name.endswith(".rpyc") and name not in own:
                try:
                    if os.stat(os.path.join(directory, name)).st_mtime_ns >= since_ns:
                        return True
                except OSError:
                    continue
    return False


# What SDL, Xlib and Ren'Py print when a game exits because no window or no
# audio device could be opened. Matched as phrases: a traceback through
# renpy/display/ or renpy/audio/ names those words in its frames whatever the
# game's own error was. ("Unknown renderer" is not one: Ren'Py logs it and
# goes on to the next renderer.)
_DISPLAY_EXIT_MARKERS: Final = (
    "no available video device",
    "couldn't open display",
    "could not open display",
    "could not initialize display",
    "open display",  # Xlib and SDL: cannot / can't / unable to open display
    "could not set video mode",  # Ren'Py, once every renderer has failed
    "x11 not available",
    "wayland not available",
    "connect to the wayland display",
    "connect to wayland display",
)
# Failure phrases only: a game also prints "Selected audio device: ..." when
# audio works, then may exit for an unrelated reason.
_AUDIO_EXIT_PATTERNS: Final = (
    re.compile(r"(?:no available|couldn't open|could not open|unable to open) audio device"),
    re.compile(r"audio device failed to open"),
    re.compile(r"audio target \S+ not available"),
    re.compile(r"(?:failed|couldn't|could not|unable) to (?:init|initialize|open) (?:the )?audio"),
)


def _exit_failure_code(output: str) -> tuple[str, str]:
    """The code and suggested fix for a game that exited before the bridge came up, from its stdout and stderr.

    Only a display or audio failure the output states keeps its own code; any
    other exit, including a crash whose traceback runs through Ren'Py's display
    or audio modules, is ``RENPY_PROCESS_EXITED``.
    """
    text = output.lower()
    if any(marker in text for marker in _DISPLAY_EXIT_MARKERS):
        return "DISPLAY_START_FAILED", "Install xvfb or provide a working DISPLAY."
    if any(pattern.search(text) for pattern in _AUDIO_EXIT_PATTERNS):
        return "AUDIO_INITIALIZATION_FAILED", "Relaunch with audio='dummy'."
    return "RENPY_PROCESS_EXITED", ("Read details.log_tail (a game can quit on its own checks and say why only "
                                    "there), then traceback.txt / errors.txt in the project root.")


def _game_error_line(summary: str) -> str:
    """The line that says what went wrong in a Ren'Py error report.

    traceback.txt ends its short report with the exception; errors.txt (a
    script that does not parse) lists ``File "...", line N: message`` entries
    and ends with the version and date.
    """
    lines = [line.strip() for line in summary.splitlines() if line.strip()]
    if lines and lines[0].startswith("I'm sorry, but errors were detected"):
        # errors.txt: the first error follows the two-line apology.
        rest = [line for line in lines[1:] if "errors listed below" not in line]
        return rest[0] if rest else lines[0]
    # A named exception (ValueError, renpy.game.FullRestartException) or a bare
    # Exception/Error, whose message may continue on the lines after it.
    exceptions = [line for line in lines
                  if re.match(r"^(?:[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b|(?:Exception|Error)(?::|$))", line)]
    if exceptions:
        return exceptions[-1]
    return lines[-1] if lines else ""


def _raise_game_error(report: dict[str, str]) -> None:
    text = report["text"]
    # The short report comes first; the full traceback follows a rule line.
    summary = text.split("-- Full Traceback", 1)[0].strip()
    last = _game_error_line(summary)
    raise LaunchError(
        "GAME_STARTUP_ERROR",
        f"The game stopped on an error during startup: {last}",
        phase="waiting_for_bridge",
        suggested_fix=(
            f"Read {report['file']} in the project root. Ren'Py shows this error to "
            "players too; an error raised while compiling changed scripts may not "
            "recur, so one relaunch is worth trying."
        ),
        details={"file": report["file"], "report": summary[-4000:],
                 "scripts_compiled": bool(report.get("scripts_compiled"))},
    )


def _raise_bridge_startup_error(code: str) -> None:
    raise LaunchError(
        code,
        "Bridge failed during startup publication.",
        phase="waiting_for_bridge",
        suggested_fix="Inspect the game log and retry the launch.",
    )


def normalize_language(language: str | None) -> str | None:
    """Validate the optional ``RENPY_LANGUAGE`` override for the game process.

    The value becomes a process environment entry, so anything a shell or an
    encoding step could reinterpret (control or surrogate code points, path
    separators) is rejected here instead of failing later in ``Popen``.
    """
    if language is None:
        return None
    if not isinstance(language, str):
        raise LaunchError(
            "LANGUAGE_INVALID",
            "language must be a non-empty string.",
            phase="detecting_environment",
            suggested_fix="Pass a Ren'Py language code such as `japanese`, or omit the parameter.",
        )
    value = language.strip()
    if (
        not value
        or len(value) > 64
        or not value.isprintable()
        or "/" in value
        or "\\" in value
    ):
        raise LaunchError(
            "LANGUAGE_INVALID",
            "language must be 1-64 printable characters without '/' or '\\'.",
            phase="detecting_environment",
            suggested_fix="Pass a Ren'Py language code such as `japanese`, or omit the parameter.",
        )
    return value


def _state_savedir_spelling(savedir: str) -> Path | None:
    """Return ``savedir`` spelled from the resolved state folder, or None when no part of it is there.

    The path is judged exactly as :func:`resolve_launch_isolation` will
    resolve it: absolute, ``~`` expanded, and with no ``..`` collapsed by
    text, since a link is followed before the ``..`` after it. Each prefix
    of it is resolved in turn, so an alias of the state folder (an
    unresolved ``RENFORGE_STATE_DIR``, or a linked ``/home``) and a ``..``
    after a link both get no pass.

    Only a path none of whose prefixes lands in the state folder is left to
    the caller (None). Otherwise it must enter the state folder at its top,
    and every longer prefix must land where its text says: a link inside
    the tree, whether to elsewhere in it or out of it, is refused, wherever
    the whole path ends up. The returned spelling starts at the resolved
    :func:`state_root`, with the rest collapsed, ready for a no-follow
    create. Refusals, and a path whose resolution raises, are
    ``SESSION_NOT_ISOLATED``.
    """
    root = state_root()
    parts = Path(savedir).expanduser().absolute().parts
    expected: Path | None = None
    try:
        for depth in range(1, len(parts) + 1):
            landed = Path(*parts[:depth]).resolve()
            if expected is None:
                if landed == root:
                    expected = root
                elif _is_within(landed, root):
                    raise _state_savedir_refusal(f"{savedir!r} enters it through a link below its top")
                continue
            name = parts[depth - 1]
            expected = expected.parent if name == ".." else expected / name
            if not _is_within(expected, root) or landed != expected:
                raise _state_savedir_refusal(f"{savedir!r} follows a link inside it")
    except LaunchError:
        raise  # a refusal above: LaunchError is a RuntimeError, so keep it from being wrapped again
    except (OSError, RuntimeError) as exc:
        raise _state_savedir_refusal(f"could not resolve {savedir!r}: {exc}") from exc
    return expected


def _is_within(path: Path, root: Path) -> bool:
    """Return True when ``path`` is ``root`` or lexically below it."""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _state_savedir_refusal(detail: str) -> LaunchError:
    """Build the refusal for a savedir in the state folder that a link could redirect."""
    return LaunchError(
        "SESSION_NOT_ISOLATED",
        f"The saves folder in the RenForge state folder is a link or not a folder ({detail}), "
        "so the launch would not be isolated.",
        phase="preparing_isolation",
        suggested_fix="Remove the link from the RenForge state folder and launch again.",
    )


def _make_state_savedir(savedir: str | None) -> str | None:
    """Make a savedir in RenForge's state folder without following links; return the savedir to use.

    A link planted on the way (out of the state tree, or to another folder
    of it) must not choose where the launch saves, so such a folder is made
    here before :func:`resolve_launch_isolation` resolves it. Whether a
    savedir passes through the state folder is judged prefix by prefix as
    the launcher will resolve it, so a spelling through a link to the state
    folder, or a ``..`` after a link, is caught too (see
    :func:`_state_savedir_spelling`). A savedir that never passes through
    it is returned unchanged: one the caller chose may sit behind a link.
    Ren'Py still opens its save files by path later, so this narrows, but
    cannot close, the window in which a link swapped in redirects them.
    """
    if savedir is None or classify_savedir(savedir) != "path":
        return savedir
    target = _state_savedir_spelling(savedir)
    if target is None:
        return savedir
    try:
        ensure_nofollow_directory(target)
    except PrivatePathError as exc:
        raise _state_savedir_refusal(exc.message) from exc
    return str(target)


def _launch_after_project_lock(
    sdk: RenpySdk,
    project: RenpyProject,
    *,
    project_lock: ProjectBridgeLock,
    startup_timeout: float,
    token: str | None = None,
    port: int = 0,
    warp: str | None = None,
    cancel_event: threading.Event | None = None,
    extra_env: dict[str, str] | None = None,
    display: str = "auto",
    audio: str = "auto",
    savedir: str | None = None,
    persistent: str | None = None,
    cleanup_on_stop: bool = True,
    preferences: str | None = None,
    home: str | None = None,
    editor_endpoint: EditorEndpoint | None = None,
    editor_coordinator: EditorCoordinator | None = None,
    language: str | None = None,
) -> BridgeSession:
    """Start ``project`` with the bridge and return a connected session.

    ``display`` / ``audio`` accept ``auto`` (recommended): detect the host
    capabilities, fall back to Xvfb and ``SDL_AUDIODRIVER=dummy`` when needed,
    and fail fast with a structured :class:`LaunchError` otherwise.

    ``savedir='temporary'`` isolates saves under a disposable session directory
    that is removed on session close when ``cleanup_on_stop`` is true. Isolated
    launches also get a private HOME so preferences and ``~/.renpy`` writes miss
    the user's files. Isolation is opt-in: omitted values follow
    ``RENFORGE_ISOLATION`` and otherwise use the game's normal locations.

    ``language`` sets ``RENPY_LANGUAGE`` for this process. Ren'Py's
    ``change_language`` persists the result as ``preferences.language``, so the
    stored preference changes too; use an isolated savedir to contain it.
    """
    language = normalize_language(language)
    started = time.monotonic()
    phases: list[dict[str, Any]] = []
    _raise_if_cancelled(cancel_event, phase="detecting_environment")

    def _phase(name: str, **extra: Any) -> None:
        record = {"phase": name, **extra}
        phases.append(record)

    _phase("detecting_environment")
    env = dict(os.environ)
    env.update(extra_env or {})
    if language is not None:
        env["RENPY_LANGUAGE"] = language
    capabilities = detect_environment(env)

    try:
        display_mode, display_env = resolve_display_strategy(display, capabilities)
        audio_env = resolve_audio_strategy(audio, capabilities)
    except LaunchError:
        raise
    env.update(display_env)
    env.update(audio_env)

    headless = display_mode == "xvfb"
    isolation = resolve_launch_isolation(
        _make_state_savedir(savedir),
        home=home,
        persistent=persistent,
        preferences=preferences,
        cleanup_on_stop=cleanup_on_stop,
        host_env=env,
    )
    temporary_savedir = isolation.savedir
    cleanup_savedir = isolation.cleanup
    try:
        env.update(isolation.environ(host_env=env))
        env["RENFORGE_PERSISTENT_MODE"] = isolation.persistent_mode
        savedir_path = str(isolation.savedir) if isolation.savedir is not None else None

        # Token may be caller-supplied; session id is allocated with the artifact
        # intent so names, ownership, and bridge.json share one identity.
        if token is not None and not _is_bridge_token(token):
            raise LaunchError(
                "BRIDGE_TOKEN_INVALID",
                "Bridge token must be 64 lowercase hexadecimal characters.",
                phase="preparing_bridge_metadata",
                suggested_fix="Omit token to let RenForge generate one, or pass secrets.token_hex(32).",
            )
        if token is None:
            token = secrets.token_hex(32)

        _phase("injecting_bridge")
        editor_assets_dirname: str | None = None
        editor_font_relative: str = ""
        try:
            editor_payload: bytes | None = None
            editor_assets: list[tuple[str, bytes]] | None = None
            if editor_endpoint is not None:
                _phase("injecting_editor")
                editor_payload = _editor_payload()
                editor_assets, editor_font_relative = _prepare_editor_asset_payloads()
            materialized = allocate_and_materialize(
                project,
                bridge_payload=bridge_payload(),
                include_session_init=bool(savedir_path),
                editor_payload=editor_payload,
                editor_asset_files=editor_assets,
                editor_font_relative=editor_font_relative,
            )
            session_id = materialized.session_id
            editor_assets_dirname = materialized.editor_assets_dirname
            if materialized.editor_font_relative:
                editor_font_relative = materialized.editor_font_relative
        except LaunchError:
            raise
        except OSError as exc:
            raise LaunchError(
                "BRIDGE_FILE_NOT_CREATED",
                f"Could not inject the bridge into the project: {exc}",
                phase="injecting_bridge",
                suggested_fix="Check project write permissions under game/.",
            ) from exc

        _phase("reserving_bridge_metadata")
        try:
            write_starting_bridge_info(
                project.root,
                session_id=session_id,
                token=token,
            )
        except LaunchError:
            # Do not cleanup against a failed reservation (unsafe preplanted metadata).
            raise
        except BridgeProtocolError as exc:
            raise LaunchError(
                "BRIDGE_INFO_CONFLICT",
                "Bridge metadata conflicted with the reserved launch identity.",
                phase="reserving_bridge_metadata",
                suggested_fix="Remove the conflicting bridge.json from the project's RenForge control folder and retry.",
            ) from exc
        except PrivatePathError as exc:
            raise LaunchError(
                "BRIDGE_CONTROL_DIRECTORY_UNSAFE",
                "Bridge metadata path is unsafe and was left untouched.",
                phase="reserving_bridge_metadata",
                suggested_fix="Remove unsafe paths in the project's RenForge control folder and retry.",
            ) from exc
        except Exception as exc:
            raise LaunchError(
                "BRIDGE_MANIFEST_PUBLICATION_FAILED",
                f"Could not reserve starting bridge metadata: {exc}",
                phase="reserving_bridge_metadata",
                suggested_fix="Check write permissions in the project's RenForge control folder.",
            ) from exc
        project_lock.owned_session_id = session_id

        env["RENFORGE_BRIDGE_TOKEN"] = token
        env["RENFORGE_BRIDGE_SESSION_ID"] = session_id
        # The bridge checks this against the metadata, which spells the root as the disk lists it.
        env["RENFORGE_BRIDGE_PROJECT_ROOT"] = canonical_project_path(project.root)
        env["RENFORGE_BRIDGE_CONTROL_DIR"] = str(control_dir(project.root))
        env["RENFORGE_BRIDGE_PORT"] = str(port)
        # Transitions only slow an agent down and leave half-drawn frames to wait
        # out. Turn them off when the session's preferences are its own (empty,
        # or in a save folder that is not the player's), so the change never
        # reaches the player's real preferences.
        own_preferences = (
            isolation.preferences_mode == "empty" or not isolation.exposes_user_saves(project.root)
        )
        if own_preferences and env.get(TRANSITIONS_ENV, "").strip().lower() != "on":
            env["RENFORGE_BRIDGE_TRANSITIONS"] = "off"
        # Vsync makes every frame wait for the display. A hidden or locked-screen
        # window can be throttled to tens of milliseconds a frame, and skipping
        # draws at least one frame per line, so vsync caps skipping at a few
        # lines a second.
        # Idle CPU is the same without it. RENPY_GL_VSYNC, if set, is respected.
        if "RENPY_GL_VSYNC" not in env and env.get(VSYNC_ENV, "").strip().lower() != "on":
            env["RENPY_GL_VSYNC"] = "0"
        # A crash would open traceback.txt in the user's editor; the launch and
        # the session report it instead. A RENPY_EDIT_PY already set is kept.
        env.setdefault("RENPY_EDIT_PY", str(Path(__file__).with_name("no_editor.py")))
        if editor_endpoint is not None:
            env.update(
                _editor_environment(
                    editor_endpoint,
                    assets_dirname=editor_assets_dirname or "",
                    font_relative=editor_font_relative,
                )
            )

        run_args: list[str] = ["run"]
        if warp is not None:
            run_args.extend(["--warp", warp])
        run_args.extend(isolation.command_args())
        command = project.renpy_command(sdk, tuple(run_args))
        if headless:
            if shutil.which("xvfb-run") is None:
                remove_bridge_artifacts(project.root, expected_session_id=session_id)
                raise LaunchError(
                    "DISPLAY_START_FAILED",
                    "Xvfb fallback selected but xvfb-run is not on PATH.",
                    phase="starting_virtual_display",
                    suggested_fix="Install xvfb or provide a DISPLAY.",
                )
            _phase("starting_virtual_display")
            command = ["xvfb-run", "-a", *command]

        _phase("starting_renpy")
        error_stamps = _game_error_stamps(project.root)
        spawned_ns = time.time_ns()
        try:
            process = subprocess.Popen(
                command,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=headless,
            )
        except FileNotFoundError as exc:
            remove_bridge_artifacts(project.root, expected_session_id=session_id)
            raise LaunchError(
                "RENPY_EXECUTABLE_NOT_FOUND",
                f"Could not start Ren'Py: {exc}",
                phase="starting_renpy",
                suggested_fix="Install a Ren'Py SDK via renforge or pass a valid version.",
            ) from exc
        except OSError as exc:
            remove_bridge_artifacts(project.root, expected_session_id=session_id)
            raise LaunchError(
                "RENPY_PROCESS_EXITED",
                f"Failed to spawn Ren'Py: {exc}",
                phase="starting_renpy",
                suggested_fix="Check the SDK install and project path.",
            ) from exc
    except BaseException:
        # Nothing was spawned, so no session will remove the session root.
        if cleanup_savedir and isolation.session_root is not None:
            shutil.rmtree(isolation.session_root, ignore_errors=True)
        raise

    # The game is running from here on: every failure, including a reader
    # thread that cannot start, must reach _teardown_failed_launch.
    try:
        startup_event = threading.Event()
        startup_code: list[str | None] = [None]
        stdout_reader = _BoundedPipeReader(
            process.stdout,
            watch_startup=False,
        )
        stderr_reader = _BoundedPipeReader(
            process.stderr,
            watch_startup=True,
            startup_event=startup_event,
            startup_code=startup_code,
        )
        deadline = time.time() + startup_timeout
        _phase("waiting_for_bridge", port=port or None)

        game_error: dict[str, str] | None = None
        game_error_seen = 0.0
        while time.time() < deadline:
            _raise_if_cancelled(cancel_event, phase="waiting_for_bridge")
            if startup_event.is_set() and startup_code[0] is not None:
                _raise_bridge_startup_error(startup_code[0])
            if game_error is None:
                game_error = _new_game_error(project.root, error_stamps)
                game_error_seen = time.monotonic()
                if game_error is not None:
                    game_error["scripts_compiled"] = _scripts_compiled_since(project.root, spawned_ns, session_id)
            elif time.monotonic() - game_error_seen >= _GAME_ERROR_GRACE_S:
                _raise_game_error(game_error)
            if process.poll() is not None:
                stdout_reader.join(timeout=0.2)
                stderr_reader.join(timeout=0.2)
                if startup_event.is_set() and startup_code[0] is not None:
                    _raise_bridge_startup_error(startup_code[0])
                out = stdout_reader.tail().decode("utf-8", "replace")
                err = stderr_reader.tail().decode("utf-8", "replace")
                code, suggested = _exit_failure_code(out + "\n" + err)
                raise LaunchError(
                    code,
                    f"Game exited (rc={process.returncode}) before the bridge came up.",
                    phase="starting_renpy",
                    suggested_fix=suggested,
                    details={"stdout": out[-4000:], "stderr": err[-4000:], "returncode": process.returncode,
                             "log_tail": _log_tail(project.root, spawned_ns),
                             **({"video_driver": env["SDL_VIDEODRIVER"]} if env.get("SDL_VIDEODRIVER") else {})},
                )
            try:
                info = read_bridge_info(
                    project.root,
                    require_ready=True,
                    expected_session_id=session_id,
                )
            except Exception:
                time.sleep(0.3)
                continue
            try:
                client = BridgeClient(
                    BridgeConfig(
                        host=info.host,
                        port=info.port,
                        token=info.token,
                    )
                )
                reply = client.ping()
                if not isinstance(reply, dict) or reply.get("pong") is not True:
                    raise RuntimeError(f"bridge ping returned non-pong response: {reply}")
                # Scripts that do not parse still start the bridge, on Ren'Py's
                # parse-error screen; the game cannot be played.
                parse_report = _new_game_error(project.root, error_stamps)
                if parse_report is not None and parse_report["file"] == "errors.txt":
                    parse_report["scripts_compiled"] = _scripts_compiled_since(project.root, spawned_ns, session_id)
                    _raise_game_error(parse_report)
                startup_ms = int((time.monotonic() - started) * 1000)
                phases.append(
                    {
                        "phase": "ready",
                        "bridge_port": info.port,
                        "startup_ms": startup_ms,
                    }
                )
                return BridgeSession(
                    process,
                    client,
                    project.root,
                    headless=headless,
                    display_mode=display_mode,
                    temporary_savedir=temporary_savedir,
                    temporary_home=isolation.home,
                    session_root=isolation.session_root,
                    cleanup_savedir=cleanup_savedir,
                    environment=capabilities.to_dict(),
                    startup_ms=startup_ms,
                    phases=phases,
                    project_lock=project_lock,
                    editor_coordinator=editor_coordinator,
                    isolation=isolation,
                    session_id=session_id,
                )
            except LaunchError:
                raise
            except Exception:
                time.sleep(0.3)
                continue
    except LaunchError:
        _teardown_failed_launch(
            process,
            headless,
            project.root,
            isolation.session_root if cleanup_savedir else None,
            project_lock,
            expected_session_id=session_id,
        )
        raise
    except BaseException:
        _teardown_failed_launch(
            process,
            headless,
            project.root,
            isolation.session_root if cleanup_savedir else None,
            project_lock,
            expected_session_id=session_id,
        )
        raise

    _teardown_failed_launch(
        process,
        headless,
        project.root,
        isolation.session_root if cleanup_savedir else None,
        project_lock,
        expected_session_id=session_id,
    )
    if game_error is not None:
        _raise_game_error(game_error)
    raise LaunchError(
        "BRIDGE_CONNECTION_TIMEOUT",
        f"Bridge did not come up within {startup_timeout}s",
        phase="waiting_for_bridge",
        suggested_fix=(
            "Increase timeout, check the project launches manually, or read "
            "details.log_tail. If log.txt ends during window or GL setup ('Windowed "
            "mode.', 'Maximum texture size', a shader cache line), the window could "
            "not open: an X11 window never opens while the screen is locked (Ren'Py "
            "8.0 has no Wayland support), so unlock the screen or use display='xvfb'."
        ),
        details={"phases": phases, "environment": capabilities.to_dict(),
                 "log_tail": _log_tail(project.root, spawned_ns)},
    )



def launch_with_bridge(sdk: RenpySdk, project: RenpyProject, **options: Any) -> BridgeSession:
    """Launch a bridge while exclusively owning this project's artifacts.

    Two failures a second launch gets past are retried once, and the
    session's ``startup_warning`` keeps the first error:

    - Ren'Py recompiles a script whose source differs from its .rpyc. Some
      games ship such sources (stale translations), and the compiling launch
      can stop on an error that the next launch, loading the fresh .rpyc,
      does not raise.
    - A presplash with transparent corners opens a shaped window, which SDL's
      Wayland driver cannot create, so the game exits at once. X11 (XWayland)
      can.

    When the second launch fails too, its error carries the first one in
    ``details.first_attempt``.
    """
    try:
        return _launch_with_bridge_once(sdk, project, **options)
    except LaunchError as exc:
        details = exc.details or {}
        if exc.code == "GAME_STARTUP_ERROR" and details.get("scripts_compiled"):
            reason = "The first launch compiled changed scripts and stopped on an error, so the game was launched again"
        elif _shaped_presplash_failed(exc, options.get("extra_env")):
            reason = "The game's presplash window cannot open with SDL's Wayland driver, so it was launched with X11"
            options = dict(options, extra_env={**(options.get("extra_env") or {}), "SDL_VIDEODRIVER": "x11"})
        else:
            raise
        first = exc
    try:
        session = _launch_with_bridge_once(sdk, project, **options)
    except LaunchError as second:
        second.details = {**second.details, "first_attempt": first.to_dict()}
        raise
    session.startup_warning = f"{reason}: {first.message}"
    return session


def _shaped_presplash_failed(exc: LaunchError, extra_env: dict[str, str] | None) -> bool:
    """Whether a launch that used SDL's Wayland driver could not open its presplash window."""
    if exc.code not in ("DISPLAY_START_FAILED", "RENPY_PROCESS_EXITED"):
        return False
    if (extra_env or {}).get("SDL_VIDEODRIVER") or os.environ.get("SDL_VIDEODRIVER"):
        return False  # the user chose the driver
    if not str((exc.details or {}).get("video_driver") or "").startswith("wayland"):
        return False  # X11 is what the launch already used, or does not exist here
    stderr = str((exc.details or {}).get("stderr") or "")
    # Ren'Py 8.5 bundles its own pygame, whose error carries no message.
    return "presplash" in stderr and "Window" in stderr and (
        "Invalid window" in stderr or "pygame.error" in stderr or "pygame_sdl2.error" in stderr)


def _launch_with_bridge_once(
    sdk: RenpySdk,
    project: RenpyProject,
    *,
    token: str | None = None,
    port: int = 0,
    warp: str | None = None,
    startup_timeout: float | None = None,
    cancel_event: threading.Event | None = None,
    extra_env: dict[str, str] | None = None,
    display: str = "auto",
    audio: str = "auto",
    savedir: str | None = None,
    persistent: str | None = None,
    cleanup_on_stop: bool = True,
    preferences: str | None = None,
    home: str | None = None,
    editor: bool = False,
    language: str | None = None,
) -> BridgeSession:
    """Launch a bridge while exclusively owning this project's artifacts."""
    language = normalize_language(language)
    require_supported_runtime(sdk.version, project_root=project.abs_root)
    if startup_timeout is None:
        startup_timeout = default_startup_timeout()
    project_lock = ProjectBridgeLock(project.root)
    project_lock.acquire()
    editor_coordinator: EditorCoordinator | None = None
    try:
        remove_bridge_artifacts(project.root)
        editor_endpoint: EditorEndpoint | None = None
        if editor:
            editor_coordinator = EditorCoordinator(project, sdk)
            editor_coordinator.attach_runtime_probe(BridgeRuntimeProbe(project.root))
            editor_endpoint = editor_coordinator.start()
        session = _launch_after_project_lock(
            sdk,
            project,
            project_lock=project_lock,
            token=token,
            port=port,
            warp=warp,
            startup_timeout=startup_timeout,
            cancel_event=cancel_event,
            extra_env=extra_env,
            display=display,
            audio=audio,
            savedir=savedir,
            persistent=persistent,
            cleanup_on_stop=cleanup_on_stop,
            preferences=preferences,
            home=home,
            editor_endpoint=editor_endpoint,
            editor_coordinator=editor_coordinator,
            language=language,
        )
        return session
    except BaseException:
        if editor_coordinator is not None:
            try:
                editor_coordinator.close()
            except Exception:
                pass
        if project_lock.is_deferred:
            raise
        try:
            if project_lock.owned_session_id is not None:
                remove_bridge_artifacts(
                    project.root,
                    expected_session_id=project_lock.owned_session_id,
                )
            else:
                # Reservation never succeeded: never touch control/bridge.json.
                remove_bridge_artifacts(project.root, remove_bridge_info=False)
        finally:
            project_lock.release()
        raise


def _terminate(process: subprocess.Popen, headless: bool, timeout: float = 1.0) -> bool:
    """Stop a process with bounded TERM/KILL escalation and confirm its death.

    Under ``xvfb-run`` the tracked process is the wrapper — signalling it alone
    would orphan the game and the Xvfb server.
    """
    if process.poll() is not None:
        try:
            process.wait(timeout=0)
        except Exception:
            pass
        return process.poll() is not None

    _signal_process(process, headless, force=False)
    try:
        process.wait(timeout=timeout)
    except Exception:
        pass
    if process.poll() is not None:
        return True

    _signal_process(process, headless, force=True)
    try:
        process.wait(timeout=timeout)
    except Exception:
        pass
    return process.poll() is not None


def _signal_process(process: subprocess.Popen, headless: bool, *, force: bool) -> None:
    if headless:
        try:
            signal_number = signal.SIGKILL if force else signal.SIGTERM
            os.killpg(os.getpgid(process.pid), signal_number)
            return
        except (ProcessLookupError, PermissionError):
            pass
    try:
        process.kill() if force else process.terminate()
    except Exception:
        pass


# How long a failed launch's cleanup retries removing the session folder and
# the bridge files once the game has exited. A file still held open (a virus
# scan, an indexer) clears quickly; an ownership conflict never does, and the
# project lock is held until the retries end.
_REAP_ARTIFACT_SECONDS = 60.0
_REAP_FIRST_DELAY = 0.1
_REAP_MAX_DELAY = 1.0


def _remove_session_root(path: Path | None) -> bool:
    """Remove a failed launch's temporary session folder; ``True`` once it is gone."""
    if path is None:
        return True
    shutil.rmtree(path, ignore_errors=True)
    return not os.path.lexists(path)


def _remove_failed_launch_artifacts(project_root: Path, session_id: str | None) -> bool:
    try:
        remove_bridge_artifacts(project_root, expected_session_id=session_id)
    except FileNotFoundError:
        return True
    except Exception:
        return False
    return True


def _finish_failed_launch_cleanup(
    project_root: Path,
    temporary_savedir: Path | None,
    session_id: str | None,
    *,
    root_removed: bool,
    artifacts_removed: bool,
    clock: Any = time.monotonic,
    sleep: Any = time.sleep,
) -> list[str]:
    """Retry what a failed launch left behind, for at most ``_REAP_ARTIFACT_SECONDS``.

    Call it only once the game has exited. Returns what is still left, which
    is also logged as a warning: nothing else would report a session folder
    left behind. The next launch's own artifact checks report bridge files.
    """
    deadline = clock() + _REAP_ARTIFACT_SECONDS
    delay = _REAP_FIRST_DELAY
    while True:
        # The session folder is RenForge's own: removing it does not depend
        # on the bridge files in the game folder, so it goes first.
        if not root_removed:
            root_removed = _remove_session_root(temporary_savedir)
        if not artifacts_removed:
            artifacts_removed = _remove_failed_launch_artifacts(project_root, session_id)
        if (root_removed and artifacts_removed) or clock() >= deadline:
            break
        sleep(delay)
        delay = min(delay * 2, _REAP_MAX_DELAY)
    left: list[str] = []
    if not root_removed:
        left.append(f"session folder {temporary_savedir}")
    if not artifacts_removed:
        left.append(f"bridge files in {Path(project_root) / 'game'}")
    if left:
        _LOG.warning("Could not remove after a failed launch: %s", "; ".join(left))
    return left


def _teardown_failed_launch(
    process: subprocess.Popen,
    headless: bool,
    project_root: Path,
    temporary_savedir: Path | None,
    project_lock: ProjectBridgeLock,
    *,
    expected_session_id: str | None = None,
) -> None:
    session_id = expected_session_id or project_lock.owned_session_id
    root_removed = artifacts_removed = False
    if _terminate(process, headless):
        root_removed = _remove_session_root(temporary_savedir)
        artifacts_removed = _remove_failed_launch_artifacts(project_root, session_id)
        if artifacts_removed:
            if not root_removed:
                # The game is gone and the project is clean; only RenForge's
                # own session folder is left (a file held open for a moment).
                # Retry it apart: holding the project lock for it would make
                # the automatic relaunch fail with BRIDGE_PROJECT_LOCKED.
                threading.Thread(
                    target=_finish_failed_launch_cleanup,
                    args=(project_root, temporary_savedir, session_id),
                    kwargs={"root_removed": False, "artifacts_removed": True},
                    name="renforge-session-folder-reaper",
                    daemon=True,
                ).start()
            return

    project_lock.is_deferred = True
    _DEFERRED_LOCKS.add(project_lock)

    def reap() -> None:
        while process.poll() is None:
            try:
                process.wait(timeout=1.0)
            except Exception:
                time.sleep(0.1)
        # Retry, but not forever: holding the lock would keep every later
        # launch out with no reason given.
        try:
            _finish_failed_launch_cleanup(
                project_root,
                temporary_savedir,
                session_id,
                root_removed=root_removed,
                artifacts_removed=artifacts_removed,
            )
        finally:
            project_lock.release()
            _DEFERRED_LOCKS.discard(project_lock)

    threading.Thread(target=reap, name="renforge-bridge-reaper", daemon=True).start()


__all__ = [
    "BridgeSession",
    "ProjectBridgeLock",
    "launch_with_bridge",
    "normalize_language",
    "remove_bridge_artifacts",
]
