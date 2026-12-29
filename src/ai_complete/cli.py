from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .config import load_config
from .context import CompletionContext, compute_new_cursor, make_context
from .provider import ProviderError, complete
from .safety import is_safe_candidate
from .wizard import run_doctor, run_init


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="youcli",
        description="YouCli：跨平台 AI 终端命令补全（支持命令前缀补全与中文意图转命令）",
    )
    parser.add_argument("--version", action="version", version=f"youcli {__version__}")
    parser.add_argument("--shell", default="bash", choices=("bash", "zsh", "powershell"), help="当前 Shell")
    parser.add_argument("--line", default="", help="当前命令行")
    parser.add_argument("--cursor", type=int, default=None, help="光标位置（默认在末尾；bash 传字节偏移时配 --cursor-unit byte）")
    parser.add_argument("--cursor-unit", choices=("char", "byte"), default="char", help="--cursor 的单位：字符或 UTF-8 字节")
    parser.add_argument("--emit-cursor", action="store_true", help="输出两行：补全后的行 + 新的光标字符索引（供 Shell 脚本调用）")
    parser.add_argument("--show-description", action="store_true", help="在 stderr 打印一句模型说明")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    _reconfigure_streams()
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] in ("init", "doctor"):
        sub = raw_args[0]
        return run_init(raw_args[1:]) if sub == "init" else run_doctor(raw_args[1:])
    if raw_args and raw_args[0] == "complete":
        raw_args = raw_args[1:]
    elif raw_args and not raw_args[0].startswith("-"):
        print(f"youcli: 未知子命令 {raw_args[0]!r}（可用子命令：complete、init、doctor）", file=sys.stderr)
        return 2

    args = build_parser().parse_args(raw_args)
    line = args.line
    try:
        if args.cursor_unit == "byte":
            raw_bytes = line.encode("utf-8")
            bpos = len(raw_bytes) if args.cursor is None else max(0, min(args.cursor, len(raw_bytes)))
            cursor = len(raw_bytes[:bpos].decode("utf-8", errors="ignore"))
        else:
            cursor = len(line) if args.cursor is None else max(0, min(args.cursor, len(line)))
        config = load_config()
        context: CompletionContext = make_context(args.shell, line, cursor, include_history=config.include_history)
        result = complete(config, context)
        if not is_safe_candidate(line, result.line, cursor=context.cursor, mode=context.mode):
            print(f"youcli: 已拦截不安全或不遵守前缀约束的模型输出: {result.line!r}", file=sys.stderr)
            return 1
    except (ValueError, ProviderError) as exc:
        print(f"youcli: {exc}", file=sys.stderr)
        return 1

    print(result.line)
    if args.emit_cursor:
        print(compute_new_cursor(line, context.cursor, result.line, context.mode))
    if args.show_description and result.description:
        print(f"# {result.description}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
