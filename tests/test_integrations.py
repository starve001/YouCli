import shutil
import subprocess
import unittest
from pathlib import Path

from ai_complete.shell_integration import BASH_SNIPPET, POWERSHELL_SNIPPET, ZSH_SNIPPET

ROOT = Path(__file__).resolve().parents[1]


class IntegrationScriptTests(unittest.TestCase):
    def test_repo_integration_files_match_package_snippets(self):
        self.assertEqual((ROOT / "integrations" / "bash.sh").read_text(encoding="utf-8").strip(), BASH_SNIPPET.strip())
        self.assertEqual((ROOT / "integrations" / "zsh.zsh").read_text(encoding="utf-8").strip(), ZSH_SNIPPET.strip())
        self.assertEqual((ROOT / "integrations" / "powershell.ps1").read_text(encoding="utf-8").strip(), POWERSHELL_SNIPPET.strip())

    def test_old_broken_powershell_cmds_removed(self):
        text = (ROOT / "integrations" / "powershell.ps1").read_text(encoding="utf-8")
        self.assertNotIn("Get-PSReadLineCurrentLine", text)
        self.assertNotIn("Get-PSReadLineCursorPosition", text)
        self.assertIn("GetBufferState", text)
        self.assertIn("--line=$line", text)

    @unittest.skipUnless(shutil.which("bash"), "bash not installed")
    def test_bash_syntax_valid(self):
        res = subprocess.run(["bash", "-n", "integrations/bash.sh"], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_powershell_syntax_and_psreadline_api_real(self):
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            self.skipTest("PowerShell not available")
        script = str(ROOT / "integrations" / "powershell.ps1").replace("'", "''")
        cmd = (
            f"$tokens=$null; $errs=$null; "
            f"[System.Management.Automation.Language.Parser]::ParseFile('{script}', [ref]$tokens, [ref]$errs) | Out-Null; "
            f"if ($errs.Count -gt 0) {{ $errs | ForEach-Object {{ $_.Message }}; exit 1 }}; "
            f"Import-Module PSReadLine; "
            f"$t = [Microsoft.PowerShell.PSConsoleReadLine]; "
            f"$names = $t.GetMethods().Name; "
            f"if ('GetBufferState' -notin $names -or 'SetCursorPosition' -notin $names -or 'Replace' -notin $names) {{ exit 2 }}"
        )
        res = subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
