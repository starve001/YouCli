from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .config import chat_completions_url, config_path, load_config, save_config
from .context import CompletionContext
from .provider import ProviderError, complete
from .safety import is_safe_candidate
from .shell_integration import install_into_rc, is_installed_in, rc_candidates

PRESETS = {
    "deepseek": {
        "label": "DeepSeek（默认，便宜好用）",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "zhipu": {
        "label": "智谱 GLM（glm-4-flash 有免费额度）",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
    },
    "qwen": {
        "label": "通义千问 DashScope 兼容模式",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "moonshot": {
        "label": "Kimi（Moonshot）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "custom": {
        "label": "自定义 OpenAI 兼容接口（Ollama / vLLM / 中转）",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5-coder:7b",
    },
}


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    raw = input(f"{prompt}{suffix}: ").strip()
    return raw or default


def _detect_login_shell() -> str:
    if os.name == "nt":
        return "powershell"
    shell = os.environ.get("SHELL", "")
    if shell.endswith("zsh"):
        return "zsh"
    return "bash"


def _current_exe() -> str | None:
    argv0 = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
    if argv0 and argv0.is_file() and argv0.stem.lower() in ("youcli", "ai-complete"):
        return str(argv0)
    return None


def _install_shells(target: str) -> list[Path]:
    shells = ["bash", "zsh", "powershell"] if target == "all" else [_detect_login_shell()] if target == "auto" else [target]
    written = []
    exe = _current_exe()
    for shell in shells:
        for rc in rc_candidates(shell):
            if shell == "powershell" and "OneDrive" in str(rc) and not rc.is_file():
                continue
            written.append(install_into_rc(rc, shell, exe_path=exe))
    return written


def run_init(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="youcli init", description="交互式生成 YouCli 配置并可自动写入 Shell 快捷键")
    parser.add_argument("--preset", choices=tuple(PRESETS), help="服务商预设")
    parser.add_argument("--base-url", help="OpenAI 兼容接口地址")
    parser.add_argument("--model", help="模型名称")
    parser.add_argument("--api-key", help="API Key")
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument(
        "--install-shell",
        nargs="?",
        const="auto",
        choices=("auto", "bash", "zsh", "powershell", "all", "none"),
        help="自动把快捷键写入 Shell 配置文件（不带值时自动识别当前 Shell）",
    )
    parser.add_argument("-y", "--yes", action="store_true", help="非交互模式（配合 --api-key 等参数使用）")
    parser.add_argument("--force", action="store_true", help="覆盖已存在的配置文件")
    args = parser.parse_args(argv)

    target = config_path()
    interactive = not args.yes and sys.stdin.isatty()
    try:
        if target.exists() and not args.force:
            if interactive:
                if _ask(f"配置文件 {target} 已存在，是否覆盖？(y/N)", "n").lower() not in ("y", "yes"):
                    print("已取消，原配置未改动。")
                    return 1
            else:
                print(f"ai-complete: 配置文件已存在: {target}（加 --force 覆盖）", file=sys.stderr)
                return 1

        preset_name = args.preset
        if not preset_name:
            if interactive:
                keys = list(PRESETS)
                print("\n选择服务商预设：")
                for idx, key in enumerate(keys, 1):
                    print(f"  {idx}. {PRESETS[key]['label']}")
                choice = _ask("输入序号", "1")
                if choice.isdigit() and 1 <= int(choice) <= len(keys):
                    preset_name = keys[int(choice) - 1]
                else:
                    preset_name = choice if choice in PRESETS else "deepseek"
            else:
                preset_name = "deepseek"
        preset = PRESETS[preset_name]

        base_url = args.base_url or (_ask("base_url", preset["base_url"]) if interactive else preset["base_url"])
        model = args.model or (_ask("model", preset["model"]) if interactive else preset["model"])
        api_key = args.api_key or os.environ.get("AI_COMPLETE_API_KEY") or ""
        if not api_key and interactive:
            api_key = _ask("粘贴 API Key（只存本机配置文件，不会上传到其他服务器）")
        if not api_key:
            print("ai-complete: 缺少 API Key（非交互模式请传 --api-key）", file=sys.stderr)
            return 1

        shell_target = args.install_shell
        if shell_target is None:
            shell_target = _ask("是否自动安装 Shell 快捷键（bash/zsh/powershell/auto/none）", "auto") if interactive else "none"

        path = save_config(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout=args.timeout,
            path=target,
        )
    except (ValueError, OSError) as exc:
        print(f"ai-complete: 初始化失败: {exc}", file=sys.stderr)
        return 1

    print(f"\n配置已写入: {path}")
    print(f"接口地址:   {chat_completions_url(base_url)}")
    print(f"模型:       {model}")
    if shell_target and shell_target != "none":
        try:
            written = _install_shells(shell_target)
        except OSError as exc:
            print(f"写入 Shell 配置失败: {exc}", file=sys.stderr)
            return 1
        if written:
            print("\n已更新以下 Shell 配置（均已做幂等去重）：")
            for item in written:
                print(f"  - {item}")
            print("重开终端或重新 source 对应文件后，按 Ctrl+G 即可补全。")
        else:
            print("未找到可写入的 Shell 配置文件，可手动 source 项目 integrations/ 下的脚本。")
    else:
        print("\n手动挂载方式（把下面一行加入对应 shell 配置文件，或之后运行 youcli init --install-shell）：")
        print("  Bash:       见项目 integrations/bash.sh")
        print("  Zsh:        见项目 integrations/zsh.zsh")
        print("  PowerShell: 见项目 integrations/powershell.ps1")
    return 0


def run_doctor(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="youcli doctor", description="检查 YouCli 配置、网络连通性与 Shell 挂载状态")
    parser.add_argument("--offline", action="store_true", help="只做本地检查，不请求模型接口")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出检查结果")
    args = parser.parse_args(argv)

    checks: list[dict[str, object]] = []

    def add(name: str, ok: bool, detail: str, critical: bool = True) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "critical": critical})

    py_ok = sys.version_info >= (3, 10)
    add("python", py_ok, f"{sys.version.split()[0]} ({sys.executable})")

    cfg = None
    try:
        cfg = load_config()
        masked = cfg.api_key[:3] + "***" + cfg.api_key[-4:] if len(cfg.api_key) > 8 else "***"
        add("config", True, f"{config_path()} | model={cfg.model} | key={masked} | timeout={cfg.timeout:g}s")
        add("endpoint", True, chat_completions_url(cfg.base_url))
    except ValueError as exc:
        add("config", False, str(exc))

    shell_hints = {
        "bash": rc_candidates("bash")[:1],
        "zsh": rc_candidates("zsh")[:1],
        "powershell": rc_candidates("powershell")[:2],
    }
    for shell, paths in shell_hints.items():
        hit = any(is_installed_in(p) for p in paths)
        add(f"shell:{shell}", hit, f"已挂载于 {paths[0]}" if hit else "未自动挂载（可手动 source 或用 youcli init --install-shell）", critical=False)

    if cfg is not None and not args.offline:
        ctx = CompletionContext(shell="bash", line="git st", cursor=6, cwd=os.getcwd(), git_branch=None, mode="prefix")
        start = time.perf_counter()
        try:
            result = complete(cfg, ctx)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            safe = is_safe_candidate(ctx.line, result.line, cursor=ctx.cursor, mode="prefix")
            add("api", safe, f"请求成功（{elapsed_ms} ms），测试补全: {result.line!r} | 安全校验={'通过' if safe else '被拒'}")
        except ProviderError as exc:
            add("api", False, str(exc))

    ok = all(item["ok"] for item in checks if item["critical"])
    if args.json:
        print(json.dumps({"ok": ok, "version": __version__, "checks": checks}, ensure_ascii=False, indent=2))
    else:
        print(f"YouCli doctor (v{__version__})")
        for item in checks:
            mark = "[OK]" if item["ok"] else ("[--]" if not item["critical"] else "[FAIL]")
            suffix = "" if item["ok"] or item["critical"] else "（可选提示，不影响使用）"
            print(f"  {mark} {item['name']}: {item['detail']}{suffix}")
        print("\n结论:", "通过" if ok else "未通过，请按上面 [FAIL] 项处理")
    return 0 if ok else 1
