import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock, patch

import httpx

from ai_complete.config import Config
from ai_complete.context import CompletionContext
from ai_complete.provider import ProviderError, complete


def _make_client_mock(responses):
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    client.post.side_effect = responses
    return client


def _http_response(payload, status=200):
    req = httpx.Request("POST", "https://example.test/v1/chat/completions")
    return httpx.Response(status, json=payload, request=req)


class ProviderMockTests(unittest.TestCase):
    def test_complete_success_and_url(self):
        resp = _http_response({"model": "m", "choices": [{"message": {"content": '{"line": "git checkout", "description": "切换分支"}'}}]})
        client = _make_client_mock([resp])
        cfg = Config(base_url="https://api.deepseek.com", model="deepseek-chat", api_key="sk-x")
        ctx = CompletionContext("bash", "git che", 6, "/tmp", None)
        with patch("ai_complete.provider.httpx.Client", return_value=client):
            out = complete(cfg, ctx)
        self.assertEqual(out.line, "git checkout")
        called_url = client.post.call_args.args[0]
        self.assertEqual(called_url, "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(client.post.call_args.kwargs["headers"]["Authorization"], "Bearer sk-x")

    def test_empty_content_triggers_fallback_once(self):
        empty = _http_response({"choices": [{"message": {"content": ""}}]})
        full = _http_response({"choices": [{"message": {"content": "git status"}}]})
        client = _make_client_mock([empty, full])
        cfg = Config("https://example.test/v1", "m", "k")
        ctx = CompletionContext("bash", "git s", 5, "/tmp", None)
        with patch("ai_complete.provider.httpx.Client", return_value=client):
            out = complete(cfg, ctx)
        self.assertEqual(out.line, "git status")
        self.assertEqual(client.post.call_count, 2)

    def test_401_error_gives_friendly_message(self):
        client = _make_client_mock([_http_response({}, status=401)])
        cfg = Config("https://example.test/v1", "m", "bad")
        ctx = CompletionContext("bash", "git", 3, "/tmp", None)
        with patch("ai_complete.provider.httpx.Client", return_value=client):
            with self.assertRaisesRegex(ProviderError, "API Key"):
                complete(cfg, ctx)

    def test_timeout_error_gives_hint(self):
        client = _make_client_mock([httpx.ReadTimeout("timed out")])
        cfg = Config("https://example.test/v1", "m", "k")
        ctx = CompletionContext("bash", "git", 3, "/tmp", None)
        with patch("ai_complete.provider.httpx.Client", return_value=client):
            with self.assertRaisesRegex(ProviderError, "超时"):
                complete(cfg, ctx)


class LocalEndToEndServerTests(unittest.TestCase):
    """Real HTTP round-trip against a local OpenAI-compatible stub server."""

    def test_real_httpx_roundtrip(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                received["path"] = self.path
                received["auth"] = self.headers.get("Authorization")
                received["model"] = body.get("model")
                payload = {"model": body.get("model"), "choices": [{"message": {"content": '{"line":"git checkout main","description":"切到 main"}'}}]}
                data = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            cfg = Config(f"http://127.0.0.1:{port}/v1", "test-model", "sk-local", trust_env=False)
            ctx = CompletionContext("bash", "git che", 6, "/tmp", None, mode="prefix")
            out = complete(cfg, ctx)
            self.assertEqual(out.line, "git checkout main")
            self.assertEqual(received["path"], "/v1/chat/completions")
            self.assertEqual(received["auth"], "Bearer sk-local")
            self.assertEqual(received["model"], "test-model")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()


class DoctorOnlineTests(unittest.TestCase):
    def test_doctor_online_against_local_stub(self):
        import io
        import contextlib
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from ai_complete.cli import main

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                body = b'{"model":"m","choices":[{"message":{"content":"{\\"line\\":\\"git status\\"}"}}]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            env = {
                k: v for k, v in os.environ.items() if not k.startswith("AI_COMPLETE_")
            }
            env.update({
                "AI_COMPLETE_BASE_URL": f"http://127.0.0.1:{port}/v1",
                "AI_COMPLETE_API_KEY": "sk-doctor12345",
                "AI_COMPLETE_TRUST_ENV": "0",
            })
            with patch.dict(os.environ, env, clear=True):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = main(["doctor"])
            text = buf.getvalue()
            self.assertEqual(code, 0, text)
            self.assertIn("请求成功", text)
            self.assertNotIn("sk-doctor12345", text)
        finally:
            srv.shutdown()
            srv.server_close()


class ProviderExtraTests(unittest.TestCase):
    def test_trust_env_false_passed_to_client(self):
        from unittest.mock import call
        resp = _http_response({"choices": [{"message": {"content": '{"line":"ls"}'}}]})
        client = _make_client_mock([resp])
        cfg = Config("https://example.test/v1", "m", "k", timeout=3.0, trust_env=False)
        ctx = CompletionContext("bash", "l", 1, "/tmp", None)
        with patch("ai_complete.provider.httpx.Client", return_value=client) as ctor:
            complete(cfg, ctx)
        ctor.assert_called_once_with(timeout=3.0, trust_env=False)

    def test_non_dict_json_rejected(self):
        from ai_complete.provider import _parse_completion
        with self.assertRaises(ProviderError):
            _parse_completion('[1, 2, 3]', "git")

    def test_missing_line_key_rejected(self):
        from ai_complete.provider import _parse_completion
        with self.assertRaises(ProviderError):
            _parse_completion('{"cmd": "ls"}', "ls")
