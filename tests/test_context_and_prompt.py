import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_complete.context import compute_new_cursor, detect_mode, make_context, recent_history
from ai_complete.prompt import make_messages


class ModeDetectTests(unittest.TestCase):
    def test_command_prefix_cases(self):
        for line in ("git che", "ls -l", "", "cd ", "docker compose up -d", "echo 你好", "git commit -m \"修复登录"):
            self.assertEqual(detect_mode(line, len(line)), "prefix", line)

    def test_chinese_intent_cases(self):
        for line in (
            "查看8080端口占用",
            "帮我找出当前目录最大的10个文件",
            "git 怎么撤销上一次提交",
            "sudo 查看内存占用",
            "统计当前目录有多少个py文件",
        ):
            self.assertEqual(detect_mode(line, len(line)), "intent", line)


class CursorAndContextTests(unittest.TestCase):
    def test_compute_cursor_keeps_suffix_position(self):
        # user typed "git ch --all" with cursor after "ch" (index 6)
        pos = compute_new_cursor("git ch --all", 6, "git checkout --all", "prefix")
        self.assertEqual(pos, len("git checkout"))

    def test_compute_cursor_append(self):
        self.assertEqual(compute_new_cursor("git che", 6, "git checkout", "prefix"), 12)

    def test_compute_cursor_intent_goes_end(self):
        self.assertEqual(compute_new_cursor("查看端口", 4, "netstat -ano", "intent"), len("netstat -ano"))

    def test_compute_cursor_unchanged_keeps_original_cursor(self):
        self.assertEqual(compute_new_cursor("git ch", 2, "git ch", "prefix"), 2)

    def test_recent_history_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            hist = home / ".bash_history"
            hist.write_text("git status\nexport API_KEY=supersecret123456\nls -la\n", encoding="utf-8")
            with patch("ai_complete.context.Path.home", return_value=home):
                items = recent_history("bash", "git st")
                self.assertIn("git status", items)
                self.assertFalse(any("supersecret" in i for i in items))

    def test_make_messages_contains_mode_and_history(self):
        ctx = make_context("bash", "git che", 6, include_history=False)
        msgs = make_messages(ctx)
        self.assertEqual(len(msgs), 2)
        self.assertIn('"mode": "prefix"', msgs[1]["content"])
        self.assertIn("git_branch", msgs[1]["content"])



    def test_history_disabled_returns_empty(self):
        ctx = make_context("bash", "git st", 6, include_history=False)
        self.assertEqual(ctx.history, ())

    def test_mode_explicit_in_prompt_for_intent(self):
        ctx = make_context("powershell", "查看端口占用", 6, include_history=False)
        self.assertEqual(ctx.mode, "intent")
        msgs = make_messages(ctx)
        self.assertIn("中文", msgs[0]["content"])
        self.assertIn('"mode": "intent"', msgs[1]["content"])

if __name__ == "__main__":
    unittest.main()
