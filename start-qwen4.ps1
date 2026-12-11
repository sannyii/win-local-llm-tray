param(
    [int]$Port = 8081,
    [int]$Ctx = 32768,
    [switch]$NoVision,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Manage = Join-Path $Root "manage.py"

$ArgsList = @($Manage, "run", "qwen4-35b-a3b", "--port", "$Port", "--ctx", "$Ctx")
if ($NoVision) { $ArgsList += "--no-vision" }
if ($DryRun) { $ArgsList += "--dry-run" }

& $Py @ArgsList
