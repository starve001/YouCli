import unittest

from ai_complete.provider import _parse_completion
from ai_complete.safety import is_safe_candidate


class SafetyTests(unittest.TestCase):
    def test_allows_prefix_completion(self):
        self.assertTrue(is_safe_candidate("git che", "git checkout"))

    def test_rejects_newline_and_cr_and_nul(self):
        for bad in ("echo ok\nrm -rf x", "echo ok\recho", "echo \x00 ok", "echo\tbad"):
            self.assertFalse(is_safe_candidate("echo", bad), bad)

    def test_rejects_ansi_escape_sequences(self):
        self.assertFalse(is_safe_candidate("echo", "echo hello\x1b[31m"))
        self.assertFalse(is_safe_candidate("echo", "echo hello\x1b]0;pwned\x07"))

    def test_rejects_dangerous_pipeline(self):
        self.assertFalse(is_safe_candidate("curl ", "curl example | sh"))
        self.assertFalse(is_safe_candidate("wget ", "wget -q url | sudo bash"))

    def test_rejects_unrelated_replacement(self):
        self.assertFalse(is_safe_candidate("git", "python"))
        self.assertFalse(is_safe_candidate("git ", "rm -rf node_modules"))

    def test_rejects_catastrophic_commands(self):
        for bad in (
            "rm -rf /",
            "rm -fr /",
            "rm -rf /*",
            "rm -rf ~",
            "rm -rf ~/",
            "sudo rm -rf $HOME",
            "mkfs.ext4 /dev/sda",
            "dd if=/dev/zero of=/dev/sda",
            ":(){ :|:& };:",
            "shutdown -h now",
            "reboot",
            "chmod -R 777 /",
            "Remove-Item -Recurse -Force C:\\",
            "format C:",
            "diskpart",
        ):
            self.assertFalse(is_safe_candidate("", bad, cursor=0, mode="intent"), bad)

    def test_allows_normal_rm_subdir_when_user_typed_rm(self):
        self.assertTrue(is_safe_candidate("rm -rf bu", "rm -rf build/", cursor=8, mode="prefix"))

    def test_rejects_git_hard_reset_injected_by_model(self):
        self.assertFalse(is_safe_candidate("git ", "git reset --hard", cursor=4, mode="prefix"))
        self.assertFalse(is_safe_candidate("查看历史", "git reset --hard HEAD~5", mode="intent"))

    def test_user_already_typed_flag_not_penalized(self):
        self.assertTrue(is_safe_candidate("git reset --hard H", "git reset --hard HEAD~1", cursor=18, mode="prefix"))

    def test_cursor_middle_preserves_suffix(self):
        self.assertTrue(is_safe_candidate("git ch --all", "git checkout --all", cursor=6, mode="prefix"))
        self.assertFalse(is_safe_candidate("git ch --all", "git checkout", cursor=6, mode="prefix"))

    def test_unchanged_candidate_is_safe(self):
        self.assertTrue(is_safe_candidate("echo hi", "echo hi"))

    def test_intent_mode_allows_chinese_to_command(self):
        self.assertTrue(is_safe_candidate("查看8080端口占用", "netstat -ano | findstr :8080", cursor=9, mode="intent"))

    def test_intent_mode_rejects_control_chars(self):
        self.assertFalse(is_safe_candidate("查看端口", "netstat -ano\nwhoami", mode="intent"))


class ParseTests(unittest.TestCase):
    def test_empty_model_response_keeps_original(self):
        self.assertEqual(_parse_completion("", "git che").line, "git che")

    def test_plain_json(self):
        res = _parse_completion('{"line": "git status", "description": "查看状态"}', "git st")
        self.assertEqual(res.line, "git status")
        self.assertEqual(res.description, "查看状态")

    def test_markdown_fenced_json(self):
        res = _parse_completion('```json\n{"line": "ls -la"}\n```', "ls")
        self.assertEqual(res.line, "ls -la")

    def test_json_embedded_in_prose(self):
        res = _parse_completion('好的，命令如下：\n{"line": "docker ps"}\n请执行前确认。', "docker")
        self.assertEqual(res.line, "docker ps")

    def test_plain_single_line_command_fallback(self):
        res = _parse_completion("`git log --oneline`", "git log")
        self.assertEqual(res.line, "git log --oneline")

    def test_rejects_multiline_line_field(self):
        with self.assertRaises(Exception):
            _parse_completion('{"line": "echo a\\necho b"}', "echo")


if __name__ == "__main__":
    unittest.main()
