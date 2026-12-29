# YouCli AI completion for PowerShell (requires PSReadLine).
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
