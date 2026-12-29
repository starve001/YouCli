from __future__ import annotations

import json

from .context import CompletionContext

_PREFIX_SYSTEM = """你是终端命令行补全引擎（Command Prefix 模式）。
用户正在输入命令，prefix 是光标前的内容，suffix 是光标后的内容。
只输出 JSON，不要 Markdown、解释或额外文本，格式严格为：
{"line":"补全后的完整单行命令","description":"一句简短中文说明"}

规则：
1. line 必须以 prefix 原样开头，不得改写、删改用户已经输入的 prefix。
2. 若 suffix 非空，优先在光标处插入补全内容并原样保留 suffix；只有补全词跨越光标时才可衔接 suffix。
3. line 必须是单行字符串，不要包含换行或控制字符。
4. 结合 Shell、当前目录、Git 分支和历史命令推测最可能的参数、子命令或文件名。
5. 不确定时原样返回 prefix + suffix。"""

_INTENT_SYSTEM = """你是初学者终端命令生成引擎（Chinese Intent 模式）。
用户用中文（或自然语言）描述了想做的事，请把它转成一条可直接使用的单行终端命令。
只输出 JSON，不要 Markdown、解释或额外文本，格式严格为：
{"line":"生成的完整单行命令","description":"一句简短中文说明这条命令做什么、是否有副作用"}

规则：
1. 根据 shell 字段选择正确语法：powershell 用 PowerShell 命令（如 Get-ChildItem / Select-String），bash/zsh 用 POSIX 命令。
2. 优先生成只读、可预览的安全命令；涉及删除、覆盖、改权限时选择保守参数（如不用 -rf /），并在 description 里说明风险。
3. 绝不生成关机重启、格式化磁盘、删除系统目录/用户根目录、反弹 Shell、curl 管道执行脚本等危险命令。
4. line 必须是单行字符串，不要包含换行或控制字符，不要附带解释文字。"""


def make_messages(context: CompletionContext) -> list[dict[str, str]]:
    mode = context.mode if context.mode in ("prefix", "intent") else "prefix"
    payload = {
        "mode": mode,
        "shell": context.shell,
        "line": context.line,
        "cursor": context.cursor,
        "prefix": context.line[: context.cursor],
        "suffix": context.line[context.cursor :],
        "cwd": context.cwd,
        "git_branch": context.git_branch,
        "recent_history": list(context.history),
    }
    return [
        {"role": "system", "content": _INTENT_SYSTEM if mode == "intent" else _PREFIX_SYSTEM},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
