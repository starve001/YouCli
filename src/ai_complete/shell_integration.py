from __future__ import annotations

import os
import re
from pathlib import Path
from typing import List

BASH_SNIPPET = r"""# YouCli AI completion for Bash.
# Source this file from ~/.bashrc, or run: youcli init --install-shell bash

_youcli_complete_bash() {
    local raw first cpos head_part
    raw=$(youcli complete --shell bash "--line=$READLINE_LINE" "--cursor=$READLINE_POINT" --cursor-unit=byte --emit-cursor 2>/dev/null)
    if [ $? -ne 0 ] || [ -z "$raw" ]; then
        return 0
    fi
    first=${raw%%$'\n'*}
    first=${first%$'\r'}
    if [ -z "$first" ] || [ "$first" = "$READLINE_LINE" ]; then
        return 0
    fi
    cpos=${raw##*$'\n'}
    cpos=${cpos%$'\r'}
    case "$cpos" in
        ''|*[!0-9]*) cpos=${#first} ;;
    esac
    if [ "$cpos" -gt "${#first}" ]; then
        cpos=${#first}
    fi
    # Slice in characters first, then compute byte length for READLINE_POINT.
    head_part=${first:0:cpos}
    local LC_ALL=C
    READLINE_LINE=$first
    READLINE_POINT=${#head_part}
}

bind -x '"\C-g":_youcli_complete_bash'
bind -x '"\C-x\C-a":_youcli_complete_bash'
"""

ZSH_SNIPPET = r"""# YouCli AI completion for Zsh.
# Source this file from ~/.zshrc, or run: youcli init --install-shell zsh

_youcli_complete_zsh() {
    local raw first cpos
    raw=$(youcli complete --shell zsh "--line=$BUFFER" "--cursor=$CURSOR" --emit-cursor 2>/dev/null)
    if [ $? -eq 0 ] && [ -n "$raw" ]; then
        first="${raw%%$'\n'*}"
        if [ -n "$first" ] && [ "$first" != "$BUFFER" ]; then
            cpos="${raw##*$'\n'}"
            if [[ "$cpos" != <-> ]]; then
                cpos=${#first}
            fi
            BUFFER="$first"
            CURSOR=$cpos
            if (( CURSOR > ${#BUFFER} )); then
                CURSOR=${#BUFFER}
            fi
        fi
    fi
    zle redisplay
}

zle -N _youcli_complete_zsh
bindkey '^G' _youcli_complete_zsh
bindkey '^X^A' _youcli_complete_zsh
"""

POWERSHELL_SNIPPET = r"""# YouCli AI completion for PowerShell (requires PSReadLine).
# Dot-source from $PROFILE, or run: youcli init --install-shell powershell

function Invoke-YouCliComplete {
    $line = ""
    $cursor = 0
    [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line, [ref]$cursor)
    $raw = & youcli complete --shell powershell "--line=$line" "--cursor=$cursor" --emit-cursor 2>$null
    if ($LASTEXITCODE -ne 0 -or $null -eq $raw) { return }
    $lines = @($raw | ForEach-Object { $_.ToString().TrimEnd("`r") })
    $completed = $lines[0]
    if ([string]::IsNullOrWhiteSpace($completed) -or $completed -eq $line) { return }

    [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $line.Length, $completed)
    $cpos = $completed.Length
    if ($lines.Count -ge 2) {
        $parsed = 0
        if ([int]::TryParse($lines[1], [ref]$parsed) -and $parsed -ge 0 -and $parsed -le $completed.Length) {
            $cpos = $parsed
        }
    }
    [Microsoft.PowerShell.PSConsoleReadLine]::SetCursorPosition($cpos)
}

Set-PSReadLineKeyHandler -Chord 'Ctrl+G' -ScriptBlock { Invoke-YouCliComplete } -BriefDescription 'YouCli' -Description 'YouCli AI command completion'
"""

SNIPPETS = {
    "bash": BASH_SNIPPET,
    "zsh": ZSH_SNIPPET,
    "powershell": POWERSHELL_SNIPPET,
}

_BEGIN = "# >>> youcli >>>"
_END = "# <<< youcli <<<"


def render_block(shell: str, exe_path: str | None = None) -> str:
    body = SNIPPETS[shell].rstrip()
    if exe_path and exe_path != "youcli":
        if shell == "powershell":
            quoted = "'" + exe_path.replace("'", "''") + "'"
            body = body.replace("& youcli complete", f"& {quoted} complete")
        else:
            quoted = "'" + exe_path.replace("'", "'\\''") + "'"
            body = body.replace("$(youcli complete", f"$({quoted} complete")
    return f"{_BEGIN}\n{body}\n{_END}\n"


def install_into_rc(path: Path, shell: str, exe_path: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    block = render_block(shell, exe_path=exe_path)
    pattern = re.compile(re.escape(_BEGIN) + r".*?" + re.escape(_END) + r"\n?", re.DOTALL)
    if pattern.search(existing):
        updated = pattern.sub(lambda _: block, existing)
    else:
        sep = "\n" if existing and not existing.endswith("\n") else ""
        updated = existing + sep + ("\n" if existing else "") + block
    path.write_text(updated, encoding="utf-8")
    return path


def is_installed_in(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    return _BEGIN in text or "_youcli_complete_" in text or "Invoke-YouCliComplete" in text or "integrations/bash.sh" in text or "integrations/zsh.zsh" in text or "integrations/powershell.ps1" in text


def rc_candidates(shell: str) -> List[Path]:
    home = Path.home()
    if shell == "bash":
        return [home / ".bashrc"]
    if shell == "zsh":
        return [home / ".zshrc"]
    docs = home / "Documents"
    # OneDrive redirected Documents folder on Windows
    userprofile = os.environ.get("USERPROFILE")
    onedrive_docs = Path(os.environ["OneDrive"]) / "Documents" if os.environ.get("OneDrive") else None
    candidates = [docs / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1", docs / "PowerShell" / "Microsoft.PowerShell_profile.ps1"]
    if onedrive_docs:
        candidates.extend(
            [
                onedrive_docs / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1",
                onedrive_docs / "PowerShell" / "Microsoft.PowerShell_profile.ps1",
            ]
        )
    if userprofile:
        candidates.append(Path(userprofile) / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1")
    return candidates
