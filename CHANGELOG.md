# Changelog

## 0.2.0 - 2026-12-29

### Added
- 双模式补全：命令前缀补全（严格保留已输入前缀与光标后后缀）+ 中文意图转命令（如「查看8080端口占用」）。
- 新命令入口 `youcli`（保留 `ai-complete` 作为兼容别名，旧的直接带参数调用方式完全兼容）。
- 新增 `youcli init` 交互式/非交互式配置向导，内置 DeepSeek、智谱 GLM、通义千问、Kimi、OpenAI、自定义 6 组预设，支持 `--install-shell` 幂等写入快捷键配置。
- 新增 `youcli doctor` 自检（本地配置/权限/Shell 挂载检查 + 真实 API 连通与延迟测试，支持 `--offline` 与 `--json`）。
- 上下文新增最近同类历史命令参考（自动跳过疑似含密钥/Token 的行，可用 `include_history = false` 关闭）。
- 全面测试套件（60+ 用例，含本地 OpenAI 桩服务真 HTTP 往返、PowerShell AST 与 PSReadLine API 实机校验）与 GitHub Actions 跨平台 CI。

### Fixed
- 修复 PowerShell 集成调用不存在的 `Get-PSReadLineCurrentLine` / `Get-PSReadLineCursorPosition` 导致完全不可用的问题，改用 `[Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState`。
- 修复 PowerShell 空行或特殊字符参数被吞导致 argparse 报错的问题（统一使用 `--line=...` 传参）。
- 修复 Bash `READLINE_POINT` 在中文等多字节字符下把字符数当字节偏移导致光标错位的问题（新增 `--cursor-unit byte`）。
- 修复补全后光标一律跳到行尾的问题：现在优先落在补全段末尾，保留已输入后缀时停在后缀之前；结果与原输入相同时不再改动终端缓冲区。
- 修复安全校验只比对首字符导致 `git reset --hard` 等命令被放行的问题，补充控制字符/ANSI 转义序列拦截和 Windows/POSIX 高危命令清单。
- 修复 `cli.py` 中 `Optional` / `List` 未导入的类型注解问题。
- 修复 `base_url` 不带 `/v1` 时拼接出错误接口路径导致 404 的问题（常见服务商根域名自动补 `/v1`，同时支持用户直接粘贴完整 `/chat/completions` 地址）。
- 配置文件 TOML 语法错误、权限问题、超时配置错误统一给出中文可读提示，不再抛裸 traceback。
- 新增 `trust_env` 配置（默认 `true`，本机代理不稳定时可设为 `false`），默认请求超时从 15s 调整为 8s。

- CI 覆盖 Ubuntu 24.04 / Windows × Python 3.10 / 3.11 / 3.13（最低 Python 调整为 3.10）。
