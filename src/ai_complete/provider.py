from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass

import httpx

from .config import Config, chat_completions_url
from .context import CompletionContext
from .prompt import make_messages


@dataclass(frozen=True)
class Completion:
    line: str
    description: str


class ProviderError(RuntimeError):
    pass


def _parse_completion(content: str, original: str) -> Completion:
    content = (content or "").strip()
    if not content:
        return Completion(original, "")
    data = None
    fenced = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
    candidates = []
    if fenced:
        candidates.append(fenced.group(1).strip())
    candidates.append(content)
    for text in candidates:
        try:
            data = json.loads(text)
            break
        except json.JSONDecodeError:
            decoder = json.JSONDecoder()
            found = None
            for index, character in enumerate(text):
                if character == "{":
                    try:
                        found, _ = decoder.raw_decode(text[index:])
                        break
                    except json.JSONDecodeError:
                        continue
            if isinstance(found, dict):
                data = found
                break
    if data is None:
        if "\n" not in content and "\r" not in content:
            cleaned = content.strip("` \t")
            return Completion(cleaned or original, "")
        raise ProviderError("模型返回的补全不是有效 JSON")
    if not isinstance(data, dict) or "line" not in data:
        raise ProviderError("模型返回缺少 line 字段")
    line = data["line"]
    description = data.get("description", "")
    if not isinstance(line, str) or "\n" in line or "\r" in line:
        raise ProviderError("模型返回了无效的多行或非字符串命令")
    if not line.strip():
        return Completion(original, "")
    return Completion(line.strip(), str(description or ""))


def _post_chat(client: httpx.Client, url: str, payload: dict, headers: dict) -> tuple[str, dict]:
    response = client.post(url, json=payload, headers=headers)
    response.raise_for_status()
    data = response.json()
    choice = data["choices"][0]["message"]
    content = choice.get("content") or ""
    return content, data


def _friendly_http_error(exc: httpx.HTTPStatusError) -> str:
    status = exc.response.status_code
    if status in (401, 403):
        return f"API Key 无效或无权限（HTTP {status}），请检查 youcli init 里的配置"
    if status == 404:
        return "接口或模型不存在（HTTP 404），请确认 base_url 通常带 /v1、模型名与服务商一致"
    if status == 429:
        return "请求被限流或账户额度不足（HTTP 429）"
    return f"模型服务返回错误（HTTP {status}）"


def complete(config: Config, context: CompletionContext) -> Completion:
    url = chat_completions_url(config.base_url)
    payload = {
        "model": config.model,
        "temperature": 0.1,
        "max_tokens": 256,
        "messages": make_messages(context),
    }
    headers = {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}
    debug = os.environ.get("AI_COMPLETE_DEBUG") == "1"
    try:
        with httpx.Client(timeout=config.timeout, trust_env=config.trust_env) as client:
            content, data = _post_chat(client, url, payload, headers)
            if debug:
                print(f"ai-complete debug: model={data.get('model')!r}", file=sys.stderr)
                print(f"ai-complete debug: content={content!r}", file=sys.stderr)
            if not content or not content.strip():
                fallback_payload = {
                    "model": config.model,
                    "temperature": 0.1,
                    "max_tokens": 120,
                    "messages": [
                        {
                            "role": "system",
                            "content": "只返回补全后的完整单行终端命令，不要解释，不要 Markdown。",
                        },
                        {
                            "role": "user",
                            "content": (
                                f"模式: {context.mode}\nShell: {context.shell}\n"
                                f"当前输入: {context.line}\n光标位置: {context.cursor}\n请补全。"
                            ),
                        },
                    ],
                }
                content, data = _post_chat(client, url, fallback_payload, headers)
                if debug:
                    print(f"ai-complete debug: fallback_content={content!r}", file=sys.stderr)
    except httpx.HTTPStatusError as exc:
        raise ProviderError(_friendly_http_error(exc)) from exc
    except httpx.TimeoutException as exc:
        raise ProviderError(f"请求超时（{config.timeout:g}s），可增大 AI_COMPLETE_TIMEOUT 或运行 youcli doctor 排查网络") from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"网络请求失败: {exc}（如本机代理不稳定，可在配置里设 trust_env = false）") from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderError(f"模型响应格式异常: {exc}") from exc
    return _parse_completion(content, context.line)
