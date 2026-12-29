# YouCli

[![CI](https://github.com/starve001/YouCli/actions/workflows/ci.yml/badge.svg)](https://github.com/starve001/YouCli/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-%3E%3D3.10-3776AB)](https://www.python.org/)

给初学者用的跨平台 AI 终端补全工具，支持 **Bash、Zsh 和 PowerShell**。按一下 `Ctrl+G`，把当前命令行补完整——**只写回命令行缓冲区，绝不自动执行**，你检查无误后自己按 Enter。

它有两种工作模式（自动识别，不用手动切换）：

1. **命令前缀补全**：输入 `git che` → 补成 `git checkout ...`，严格保留你已经敲的前缀和光标后面的内容。
2. **中文意图转命令**：直接敲中文需求，比如 `查看8080端口占用` 或 `git 怎么撤销上一次提交`（输入一半按快捷键也可以），生成对应 Shell 的单行命令。

底层使用 OpenAI 兼容的 `POST /chat/completions` 接口，支持 **DeepSeek、智谱 GLM、通义千问、Kimi、OpenAI** 以及本地 Ollama / vLLM 等兼容服务。

## 3 步上手

### 第 1 步：安装

要求 Python 3.10+（Windows PowerShell 用户需已内置或安装 PSReadLine；Windows 10/11 默认自带）。

```bash
git clone https://github.com/starve001/YouCli.git
cd YouCli

python -m venv .venv
# Linux / macOS / WSL:
source .venv/bin/activate
# Windows PowerShell 改用这一行激活：
# .\.venv\Scripts\Activate.ps1

python -m pip install .
```

装好后会得到 `youcli` 命令（同时保留旧别名 `ai-complete`，两者完全一样）。确认 `.venv` 的 `Scripts` 或 `bin` 目录已加入 PATH，或每次都先激活虚拟环境。

### 第 2 步：一键配置 API 和快捷键

```bash
youcli init
```

跟着提示选服务商（默认 DeepSeek，也有带免费额度的智谱 GLM `glm-4-flash`）、粘贴 API Key，并让它自动把 `Ctrl+G` 快捷键写进你的 Shell 配置文件（幂等写入，重复执行不会产生重复段落）。

写入快捷键时会记录当前 `youcli` 可执行文件的绝对路径——所以即使你装在 `.venv` 里，**新开终端不手动激活虚拟环境也能直接按 `Ctrl+G`**。Windows 上 PowerShell 配置会同时写入 Windows PowerShell 5.1 和 PowerShell 7 的用户 profile（若存在 OneDrive 重定向文档目录也已兼容）。

不想交互、直接命令行一条搞定（例如 DeepSeek）：

```bash
youcli init -y --preset deepseek --api-key "你的Key" --install-shell bash
```

然后**重开终端**（或执行 `source ~/.bashrc`），在命令行敲几个字符，按 **`Ctrl+G`** 试试。Bash 下同时保留了 `Ctrl+X` 再按 `Ctrl+A`；Zsh 默认绑 `Ctrl+G` 和 `Ctrl+X` `Ctrl+A`。

手动挂载也可以：把仓库 `integrations/` 目录下对应文件 `source`（Bash/Zsh）或 `.`（PowerShell）到你的配置文件里。PowerShell 如遇脚本执行策略限制，可对当前用户放行：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 第 3 步：自检（出问题先跑这条）

```bash
youcli doctor
```

它会检查 Python 版本、配置文件权限、接口地址拼接、Shell 快捷键是否挂载，并真实发一次极小请求测延迟和 Key 是否有效（不想联网加 `--offline`，想机器读取加 `--json`）。不包含 API Key 明文。

## 命令与配置速查

| 命令 | 作用 |
|---|---|
| `youcli init` | 交互式生成配置文件 + 自动安装 Shell 快捷键 |
| `youcli doctor` | 配置、接口与快捷键自检 |
| `youcli complete --shell bash --line "git che" --cursor 6` | 手动补全测试（也可省略 `complete` 直接写参数） |

环境变量（优先级高于配置文件）：

- `AI_COMPLETE_API_KEY`、`AI_COMPLETE_BASE_URL`、`AI_COMPLETE_MODEL`、`AI_COMPLETE_TIMEOUT`
- `AI_COMPLETE_TRUST_ENV`：设 `0` 可禁用系统代理环境变量（本机 Clash/V2Ray 不稳定时很有用）
- `AI_COMPLETE_INCLUDE_HISTORY`：设 `0` 关闭「参考最近 shell 历史命令」
- `AI_COMPLETE_DEBUG=1`：在 stderr 打印模型返回内容便于排查（不会打印 Key）
- `AI_COMPLETE_CONFIG`：指定其他配置文件路径

配置文件默认位置：`~/.config/ai-complete/config.toml`（Windows 为 `%USERPROFILE%\.config\ai-complete\config.toml`）：

```toml
base_url = "https://api.deepseek.com/v1"
model = "deepseek-chat"
api_key = "sk-..."
timeout = 8.0
trust_env = true
include_history = true
```

`base_url` 比较宽容：填 `https://api.deepseek.com`（不带 `/v1`）、`.../v1/` 或直接粘贴完整的 `.../v1/chat/completions` 都能正确识别。Linux/macOS 下若配置文件含明文 Key，工具会检查权限，建议保持 `chmod 600`（`youcli init` 会自动设置）。

## 安全边界（请了解）

- **永不自动执行**：补全结果只替换当前输入行，必须你亲自按 Enter。
- **前缀模式硬约束**：模型返回必须以光标前输入原样开头，光标后的后缀不能悄悄丢掉。
- **双模式风控**：
  - 拦截所有换行和控制字符（含终端 ANSI 转义注入）。
  - 拦截高危灾难命令：`rm -rf /`（含 `-fr`、`/*`、`~`）、`mkfs`、`dd` 写磁盘、fork bomb、关机重启、`curl | sh`、`chmod -R 777 /`、Windows 的 `format C:`、`Remove-Item -Recurse` 根目录、`Stop-Computer` 等。
  - 模型不能偷偷加塞 `git reset --hard`、`git clean -fd`、`git push --force`（除非你原输入里本来就有这类前缀/操作）。
- **历史记录与隐私**：默认会把最近几条与你当前命令同首词的 shell 历史作为上下文发给模型，以便猜参数；含 `API_KEY=`、`token=`、`sk-...` 等特征的命令会先被本地过滤。给模型发送的内容还包括当前输入、光标位置、工作目录和 Git 分支名。在意的话把 `include_history = false` 关掉。
- **仍然要自己看一眼**：任何 AI 补全工具都可能猜错文件名或参数，尤其涉及删除、覆盖、提交推送时，按 Enter 前务必扫一眼。不要把 API Key 提交进仓库。

## 开发与测试

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

测试纯标准库 `unittest` 驱动，覆盖配置解析、双模式识别、安全门禁、HTTP 重试与错误处理、CLI 输出协议，并内置一个本地 OpenAI 桩服务器做真实 `httpx` 往返测试；在装有 Bash / PowerShell 的机器上还会自动校验 Shell 脚本语法和 PSReadLine API 签名。

## 常见问题

- **快捷键按了没反应**：先确认 `youcli` 命令在当前终端能直接运行（`youcli --version`）。PowerShell 里确认已重启或 `. $PROFILE` 重新加载。也可以跑 `youcli doctor` 看 `shell:*` 项。
- **提示超时**：默认超时 8 秒，可在配置里调大 `timeout`，或检查是否需要设置/关闭系统代理（`trust_env`）。
- **提示 401 / 404 / 429**：`401` 多半是 Key 错或没权限；`404` 检查模型名是否写对；`429` 是限流或余额不足。
- **想取消历史参考**：设 `include_history = false` 或环境变量 `AI_COMPLETE_INCLUDE_HISTORY=0`。

## License

[Apache-2.0](./LICENSE)
