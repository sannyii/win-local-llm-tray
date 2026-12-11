param(
    [Parameter(Mandatory = $true)]
    [string]$Target
)

$ErrorActionPreference = "Stop"
$ModelId = switch ($Target.ToLower()) {
    "official"               { "Qwen4-Official-35B-A3B" }
    "qwen4-official-35b-a3b" { "Qwen4-Official-35B-A3B" }
    "cyber"                  { "Qwen4-Cyber-35B-A3B" }
    "qwen4-cyber-35b-a3b"    { "Qwen4-Cyber-35B-A3B" }
    default                  { $Target }
}

$SettingsPath = Join-Path $env:USERPROFILE ".claude\settings.json"
if (-not (Test-Path $SettingsPath)) {
    throw "Claude Code settings file not found: $SettingsPath"
}

$Config = Get-Content $SettingsPath -Raw | ConvertFrom-Json
$Config.model = $ModelId
if (-not $Config.env) {
    $Config | Add-Member -NotePropertyName "env" -NotePropertyValue ([pscustomobject]@{})
}
$Config.env.ANTHROPIC_DEFAULT_MODEL = $ModelId
$Config.env.ANTHROPIC_SMALL_FAST_MODEL = $ModelId
$Config.env.ANTHROPIC_DEFAULT_HAIKU_MODEL = $ModelId
$Config.env.ANTHROPIC_DEFAULT_SONNET_MODEL = $ModelId
$Config.env.ANTHROPIC_DEFAULT_OPUS_MODEL = $ModelId

$Json = $Config | ConvertTo-Json -Depth 10
[System.IO.File]::WriteAllText($SettingsPath, $Json, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Switched Claude Code default local model to: $ModelId" -ForegroundColor Green
