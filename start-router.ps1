param(
    [int]$Port = 8081,
    [int]$MaxModels = 1,
    [int]$Ctx = 0,
    [switch]$NoVision,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Manage = Join-Path $Root "manage.py"

$ArgsList = @($Manage, "router", "--port", "$Port", "--max-models", "$MaxModels")
if ($Ctx -gt 0) { $ArgsList += @("--ctx", "$Ctx") }
if ($NoVision) { $ArgsList += "--no-vision" }
if ($DryRun) { $ArgsList += "--dry-run" }

& $Py @ArgsList
