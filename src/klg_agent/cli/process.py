"""本地服务进程与 PID 文件辅助。"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import time
from pathlib import Path


def read_pid(pid_file: Path) -> int | None:
    """读取 PID 文件。

    Args:
        pid_file: PID 文件路径。

    Returns:
        int | None: 合法 PID；文件不存在或内容非法时返回 None。
    """
    try:
        raw = pid_file.read_text(encoding="utf-8").strip()
        return int(raw) if raw else None
    except (OSError, ValueError):
        return None


def write_pid(pid_file: Path, pid: int) -> None:
    """写入当前进程 PID，并设置 0600 权限。

    Args:
        pid_file: PID 文件路径。
        pid: 当前进程 ID。
    """
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(str(pid), encoding="utf-8")
    with contextlib.suppress(OSError):
        pid_file.chmod(0o600)


def remove_pid(pid_file: Path, pid: int | None = None) -> None:
    """删除 PID 文件。

    Args:
        pid_file: PID 文件路径。
        pid: 指定时只在文件内容匹配该 PID 时删除，避免误删新进程的文件。
    """
    if pid is not None and read_pid(pid_file) != pid:
        return
    pid_file.unlink(missing_ok=True)


def is_process_alive(pid: int) -> bool:
    """通过信号 0 判断进程是否存在。

    Args:
        pid: 进程 ID。

    Returns:
        bool: 进程存在或权限不足（仍视为存在）时返回 True。
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def is_klg_process(pid: int) -> bool:
    """校验 PID 对应进程的命令行包含 klg，避免误杀其他进程。

    Args:
        pid: 进程 ID。

    Returns:
        bool: 命令行中包含 ``klg`` 时返回 True。
    """
    try:
        output = subprocess.check_output(
            ["ps", "-p", str(pid), "-o", "command="],
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return False
    return "klg" in output


def is_port_in_use(host: str, port: int) -> bool:
    """检测端口是否已被占用。

    Args:
        host: 监听地址。
        port: 端口号。

    Returns:
        bool: 可以建立连接时返回 True。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def wait_for_exit(pid: int, timeout: float = 5.0) -> bool:
    """等待进程退出。

    Args:
        pid: 进程 ID。
        timeout: 最长等待秒数。

    Returns:
        bool: 超时前退出返回 True。
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_process_alive(pid):
            return True
        time.sleep(0.1)
    return not is_process_alive(pid)


def terminate_process(pid: int) -> None:
    """向进程发送 SIGTERM。

    Args:
        pid: 进程 ID。

    Raises:
        ProcessLookupError: 进程不存在。
    """
    os.kill(pid, signal.SIGTERM)
