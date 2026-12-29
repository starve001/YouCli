import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_complete.config import chat_completions_url, load_config, save_config


def env_patch(extra=None):
    base = {k: v for k, v in os.environ.items() if not k.startswith("AI_COMPLETE_")}
    if extra:
        base.update(extra)
    return patch.dict(os.environ, base, clear=True)


class ConfigTests(unittest.TestCase):
    def test_env_config_and_defaults(self):
        with env_patch({"AI_COMPLETE_API_KEY": "sk-test123"}):
            cfg = load_config()
            self.assertEqual(cfg.api_key, "sk-test123")
            self.assertEqual(cfg.timeout, 8.0)
            self.assertTrue(cfg.trust_env)
            self.assertTrue(cfg.include_history)

    def test_missing_key_raises_chinese_hint(self):
        with env_patch():
            with self.assertRaisesRegex(ValueError, "youcli init"):
                load_config()

    def test_env_overrides_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.toml"
            save_config(base_url="https://api.deepseek.com/v1", model="deepseek-chat", api_key="file-key", path=p)
            with env_patch({"AI_COMPLETE_CONFIG": str(p), "AI_COMPLETE_API_KEY": "env-key", "AI_COMPLETE_MODEL": "custom-m"}):
                cfg = load_config()
                self.assertEqual(cfg.api_key, "env-key")
                self.assertEqual(cfg.model, "custom-m")
                self.assertEqual(cfg.base_url, "https://api.deepseek.com/v1")

    def test_bad_toml_gives_value_error_not_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "broken.toml"
            p.write_text('base_url = "unclosed\n', encoding="utf-8")
            with env_patch({"AI_COMPLETE_CONFIG": str(p), "AI_COMPLETE_API_KEY": "k"}):
                with self.assertRaises(ValueError):
                    load_config()

    def test_timeout_validation(self):
        with env_patch({"AI_COMPLETE_API_KEY": "k", "AI_COMPLETE_TIMEOUT": "abc"}):
            with self.assertRaises(ValueError):
                load_config()
        with env_patch({"AI_COMPLETE_API_KEY": "k", "AI_COMPLETE_TIMEOUT": "0"}):
            with self.assertRaises(ValueError):
                load_config()

    def test_bool_flags_parsing(self):
        with env_patch({"AI_COMPLETE_API_KEY": "k", "AI_COMPLETE_TRUST_ENV": "0", "AI_COMPLETE_INCLUDE_HISTORY": "false"}):
            cfg = load_config()
            self.assertFalse(cfg.trust_env)
            self.assertFalse(cfg.include_history)

    def test_base_url_normalization(self):
        self.assertEqual(chat_completions_url("https://api.deepseek.com"), "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(chat_completions_url("https://api.deepseek.com/"), "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(chat_completions_url("https://api.deepseek.com/v1"), "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(chat_completions_url("https://open.bigmodel.cn/api/paas/v4"), "https://open.bigmodel.cn/api/paas/v4/chat/completions")
        self.assertEqual(chat_completions_url("http://127.0.0.1:8000/custom"), "http://127.0.0.1:8000/custom/chat/completions")
        self.assertEqual(chat_completions_url("https://proxy.example.com/v1/chat/completions/"), "https://proxy.example.com/v1/chat/completions")
        with self.assertRaises(ValueError):
            chat_completions_url("not-a-url")

    def test_saved_config_loads_back(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sub" / "config.toml"
            save_config(base_url="https://api.deepseek.com/v1", model="deepseek-chat", api_key="sk-abc", timeout=5.0, path=p)
            with env_patch({"AI_COMPLETE_CONFIG": str(p)}):
                cfg = load_config()
                self.assertEqual(cfg.timeout, 5.0)
                self.assertEqual(cfg.api_key, "sk-abc")

    @unittest.skipIf(os.name == "nt", "POSIX permission check only")
    def test_world_readable_config_rejected_on_posix(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.toml"
            p.write_text('api_key = "sk-secret"\n', encoding="utf-8")
            os.chmod(p, 0o644)
            with env_patch({"AI_COMPLETE_CONFIG": str(p)}):
                with self.assertRaisesRegex(ValueError, "chmod 600"):
                    load_config()


if __name__ == "__main__":
    unittest.main()
