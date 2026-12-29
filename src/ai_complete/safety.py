from __future__ import annotations

import re
import unicodedata

# 灾难性/高危命令：模型新生成的一律拦截（用户原输入已有的除外，原样返回不属于新增风险）
_CATASTROPHIC = re.compile(
    r"(?:^|[;&|]\s*|&&\s*|\|\|\s*)(?:sudo\s+|doas\s+)?(?:"
    r"rm\s+(?:-[^\s]+\s+)*(?:/|/\*|~|~/|\$HOME|\*)(?:\s|$)|"
    r"mkfs(?:\.[a-z0-9]+)?(?:\s|$)|"
    r"dd\s+[^\n]*\bof=/dev/|"
    r"shutdown(?:\s|$)|reboot(?:\s|$)|poweroff(?:\s|$)|halt(?:\s|$)|"
    r":\(\)\s*\{|\w+\(\)\s*\{\s*\w+\s*\|\s*\w+\s*&\s*\}|"
    r"chmod\s+(?:-[^\s]*R[^\s]*\s+)?777\s+(?:/|~|\$HOME)(?:\s|$)|"
    r"curl[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|fi)?sh\b|"
    r"wget[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|fi)?sh\b|"
    r"format\s+[a-zA-Z]:|diskpart\b|"
    r"Remove-Item\b[^\n]*-Recurse[^\n]*(?:C:\\|~|\$HOME)|"
    r"Stop-Computer\b|Restart-Computer\b"
    r")",
    re.IGNORECASE,
)

# 有破坏性但常见的命令：只在新增时给出拒绝（前缀模式下一般已由 prefix 限制）
_RISKY_NOT_PREFIX = re.compile(
    r"git\s+(?:reset\s+--hard|clean\s+-[a-z]*f|push\s+[^\n]*--force(?:-with-lease)?)|"
    r"\bdel\s+/[a-zA-Z]*[sfq]|\brd\s+/s\b|\brmdir\s+/s\b",
    re.IGNORECASE,
)


def _has_control_chars(text: str) -> bool:
    return any(unicodedata.category(ch) == "Cc" or ch == "\u007f" for ch in text)


def is_safe_candidate(original: str, candidate: str, cursor: int | None = None, mode: str = "prefix") -> bool:
    if not candidate or _has_control_chars(candidate):
        return False
    if candidate == original:
        return True
    if _CATASTROPHIC.search(candidate) and not _CATASTROPHIC.search(original):
        return False

    if mode == "intent":
        # 中文意图允许整行替换，但不允许顺手塞入用户没要求的 git 强推/硬重置
        if _RISKY_NOT_PREFIX.search(candidate):
            return False
        return True

    pos = len(original) if cursor is None else max(0, min(cursor, len(original)))
    prefix = original[:pos]
    suffix = original[pos:]
    if not candidate.startswith(prefix):
        return False
    if _RISKY_NOT_PREFIX.search(candidate) and not _RISKY_NOT_PREFIX.search(original):
        return False
    if suffix.strip() and suffix not in candidate:
        return False
    return True
