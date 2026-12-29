import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_complete.cli import main
from ai_complete.provider import Completion, ProviderError


class CliTests(unittest.TestCase):
    def _run(self, argv, completion=None, config_error=None):
        out, err = io.StringIO(), io.StringIO()
        env = {"AI_COMPLETE_API_KEY": "sk-test", "AI_COMPLETE_INCLUDE_HISTORY": "0"}
        base_env = {k: v for k, v in os.environ.items() if not k.startswith('AI_COMPLETE_')}
        base_env.update(env)
        with patch.dict(os.environ, base_env, clear=True):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                if config_error:
                    with patch("ai_complete.cli.load_config", side_effect=config_error):
                        code = main(argv)
                else:
                    with patch("ai_complete.cli.complete", return_value=completion or Completion("git checkout", "切分支")):
                        code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_legacy_invocation_still_works(self):
        code, out, _ = self._run(["--shell", "bash", "--line", "git che", "--cursor", "6"], Completion("git checkout", ""))
        self.assertEqual(code, 0)
        self.assertEqual(out, "git checkout\n")

    def test_complete_subcommand_and_emit_cursor(self):
        code, out, _ = self._run(
            ["complete", "--line=git ch --all", "--cursor=6", "--emit-cursor"],
            Completion("git checkout --all", ""),
        )
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["git checkout --all", "12"])

    def test_byte_cursor_for_bash_chinese(self):
        line = "查看端口"
        byte_cursor = len(line.encode("utf-8"))
        captured = {}

        def fake_complete(cfg, ctx):
            captured["cursor"] = ctx.cursor
            return Completion("netstat -ano", "")

        out = io.StringIO()
        env = {"AI_COMPLETE_API_KEY": "k", "AI_COMPLETE_INCLUDE_HISTORY": "0"}
        base_env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COMPLETE_")}
        base_env.update(env)
        with patch.dict(os.environ, base_env, clear=True):
            with patch("ai_complete.cli.complete", side_effect=fake_complete):
                with contextlib.redirect_stdout(out):
                    code = main(["--line", line, "--cursor", str(byte_cursor), "--cursor-unit", "byte"])
        self.assertEqual(code, 0)
        self.assertEqual(captured["cursor"], 4)

    def test_unsafe_candidate_returns_exit_1_and_no_stdout(self):
        code, out, err = self._run(
            ["--line", "git ", "--cursor", "4"],
            Completion("rm -rf /", ""),
        )
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("拦截", err)

    def test_config_error_is_clean_message(self):
        code, out, err = self._run(["--line", "git"], config_error=ValueError("未配置 API Key"))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("youcli:", err)


    def test_version_flag(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                main(["--version"])
            except SystemExit as e:
                self.assertEqual(e.code, 0)
        self.assertIn("0.2.0", out.getvalue())

    def test_show_description_on_stderr(self):
        code, out, err = self._run(["--line", "git che", "--show-description"], Completion("git checkout", "切换分支"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "git checkout\n")
        self.assertIn("切换分支", err)

    def test_unknown_subcommand(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["bogus"])
        self.assertEqual(code, 2)


class WizardTests(unittest.TestCase):
    def test_init_non_interactive_and_idempotent_rc(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            rc = home / ".bashrc"
            rc.write_text("# my rc\n", encoding="utf-8")
            cfg_file = home / ".config" / "ai-complete" / "config.toml"
            with patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}, clear=True):
                with patch("ai_complete.shell_integration.Path.home", return_value=home):
                    with patch("ai_complete.wizard.Path.home", return_value=home):
                        out = io.StringIO()
                        with contextlib.redirect_stdout(out):
                            code = main([
                                "init", "-y", "--api-key", "sk-init123", "--base-url", "https://api.deepseek.com",
                                "--model", "deepseek-chat", "--install-shell", "bash",
                            ])
                        self.assertEqual(code, 0)
                        self.assertTrue(cfg_file.is_file())
                        first = rc.read_text(encoding="utf-8")
                        self.assertIn("# >>> youcli >>>", first)
                        # run install again without --force should refuse overwrite; with --force stays single block
                        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                            self.assertEqual(main(["init", "-y", "--api-key", "sk-x", "--install-shell", "bash"]), 1)
                            self.assertEqual(main(["init", "-y", "--force", "--api-key", "sk-x", "--install-shell", "bash"]), 0)
                        second = rc.read_text(encoding="utf-8")
                        self.assertEqual(second.count("# >>> youcli >>>"), 1)
                        self.assertIn("# my rc", first)

    def test_doctor_offline_ok_and_missing_key(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.toml"
            p.write_text('base_url = "https://api.deepseek.com"\nmodel = "deepseek-chat"\napi_key = "sk-1234567890"\n', encoding="utf-8")
            if os.name != "nt":
                os.chmod(p, 0o600)
            with patch.dict(os.environ, {**{k: v for k, v in os.environ.items() if not k.startswith("AI_COMPLETE_")}, "AI_COMPLETE_CONFIG": str(p)}, clear=True):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = main(["doctor", "--offline"])
                self.assertEqual(code, 0)
                self.assertIn("[OK] config", out.getvalue())

    def test_doctor_json_output(self):
        with patch.dict(os.environ, {**{k: v for k, v in os.environ.items() if not k.startswith("AI_COMPLETE_")}, "AI_COMPLETE_API_KEY": "sk-1234567890"}, clear=True):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["doctor", "--offline", "--json"])
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertTrue(data["ok"])
            self.assertEqual(data["version"], "0.2.0")


if __name__ == "__main__":
    unittest.main()


class AbsoluteExeSnippetTests(unittest.TestCase):
    def test_render_block_embeds_absolute_exe(self):
        from ai_complete.shell_integration import render_block
        b = render_block("bash", "/path with space/.venv/bin/youcli")
        self.assertIn("$('/path with space/.venv/bin/youcli' complete", b)
        ps = render_block("powershell", r"C:\Users\A B\youcli.exe")
        self.assertIn("& 'C:\\Users\\A B\\youcli.exe' complete", ps)
        default_b = render_block("bash")
        self.assertIn("$(youcli complete", default_b)
