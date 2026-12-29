from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

_CJK = re.compile(r"[一-鿿]")
_INTENT_HINT = re.compile(
    r"(怎么|如何|帮我|查看|列出|查找|找出|批量|压缩|解压|删除|重命名|复制|移动|统计|结束|关闭|杀掉|安装|配置|转换|撤回|撤销|回滚|端口|进程|文件大小)"
)
_SECRET_HINT = re.compile(
    r"(?:api[_-]?key|token|password|passwd|secret)\s*[=:]\s*\S+|sk-[A-Za-z0-9]{12,}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CompletionContext:
    shell: str
    line: str
    cursor: int
    cwd: str
    git_branch: Optional[str]
    history: Tuple[str, ...] = ()
    mode: str = "prefix"


def detect_mode(line: str, cursor: int) -> str:
    prefix = line[: max(0, min(cursor, len(line)))].strip()
    if not prefix:
        return "prefix"
    normalized = re.sub(r"^(?:(?:sudo|command|env)\s+|[A-Za-z_][A-Za-z0-9_]*=\S+\s+)+", "", prefix)
    first_token = normalized.split()[0]
    if _CJK.search(first_token):
        return "intent"
    rest = normalized[len(first_token) :].lstrip()
    if rest and _CJK.match(rest[0]) and '"' not in prefix and "'" not in prefix and _INTENT_HINT.search(rest):
        return "intent"
    return "prefix"


def current_git_branch(cwd: str) -> Optional[str]:
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    branch = result.stdout.strip()
    return branch or None


def _history_files(shell: str) -> List[Path]:
    home = Path.home()
    if shell == "powershell":
        appdata = os.environ.get("APPDATA")
        paths = []
        if appdata:
            paths.append(Path(appdata) / "Microsoft" / "Windows" / "PowerShell" / "PSReadLine" / "ConsoleHost_history.txt")
        paths.append(
            home / "AppData" / "Roaming" / "Microsoft" / "Windows" / "PowerShell" / "PSReadLine" / "ConsoleHost_history.txt"
        )
        return paths
    if shell == "zsh":
        return [home / ".zsh_history"]
    return [home / ".bash_history"]


def recent_history(shell: str, prefix: str, limit: int = 5) -> Tuple[str, ...]:
    first_token = prefix.strip().split()[0] if prefix.strip() else ""
    matched: List[str] = []
    fallback: List[str] = []
    for path in _history_files(shell):
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()[-200:]
        except OSError:
            continue
        for raw in lines:
            text = raw.strip()
            if shell == "zsh" and text.startswith(": ") and ";" in text:
                text = text.split(";", 1)[1].strip()
            if not text or len(text) > 120 or "\x00" in text or _SECRET_HINT.search(text):
                continue
            fallback.append(text)
            if first_token and text.split()[0] == first_token:
                matched.append(text)
    pool = matched or fallback
    seen: List[str] = []
    for item in reversed(pool):
        if item not in seen:
            seen.append(item)
        if len(seen) >= limit:
            break
    return tuple(seen)


def make_context(shell: str, line: str, cursor: int, include_history: bool = True) -> CompletionContext:
    clamped = max(0, min(cursor, len(line)))
    cwd = os.getcwd()
    return CompletionContext(
        shell=shell,
        line=line,
        cursor=clamped,
        cwd=cwd,
        git_branch=current_git_branch(cwd),
        history=recent_history(shell, line[:clamped]) if include_history else (),
        mode=detect_mode(line, clamped),
    )


def compute_new_cursor(original: str, cursor: int, candidate: str, mode: str) -> int:
    if candidate == original:
        return cursor
    if mode == "prefix":
        suffix = original[cursor:]
        if suffix and candidate.endswith(suffix):
            pos = len(candidate) - len(suffix)
            if pos >= cursor:
                return pos
    return len(candidate)
