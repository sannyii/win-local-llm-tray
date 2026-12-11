param(
    [switch]$SetupOnly,
    [ValidateSet("", "en", "zh")]
    [string]$Lang = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

# Optional language initialization
$SettingsPath = Join-Path $Root ".local-settings.json"
if ($Lang -in @("en", "zh")) {
    [System.IO.File]::WriteAllText($SettingsPath, "{`n  `"lang`": `"$Lang`"`n}`n", (New-Object System.Text.UTF8Encoding($false)))
}
$UiLang = "en"
if (Test-Path $SettingsPath) {
    try {
        $cfg = Get-Content $SettingsPath -Raw | ConvertFrom-Json
        if ($cfg.lang -eq "zh") { $UiLang = "zh" }
    } catch {}
}

function Say([string]$En, [string]$Zh) {
    if ($UiLang -eq "zh") { Write-Host $Zh -ForegroundColor Cyan }
    else { Write-Host $En -ForegroundColor Cyan }
}

# 1. Detect Windows system proxy if configured so GitHub / pip downloads work behind local proxies
function Get-SystemProxyUrl {
    try {
        $reg = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction SilentlyContinue
        if ($reg -and $reg.ProxyEnable -eq 1 -and $reg.ProxyServer) {
            $srv = [string]$reg.ProxyServer
            if ($srv -notmatch "^https?://") { $srv = "http://$srv" }
            return $srv
        }
    } catch {}
    return $null
}

# 2. Ensure Python 3.10+ venv & dependencies
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    $SysPy = Get-Command python -ErrorAction SilentlyContinue
    if (-not $SysPy) {
        Write-Host "[ERROR] Python 3.10+ not found on PATH." -ForegroundColor Red
        Write-Host "Install Python quickly via:  winget install Python.Python.3.12" -ForegroundColor Yellow
        exit 1
    }
    Say ">>> [1/3] Creating isolated Python .venv and installing dependencies..." ">>> [1/3] 正在创建独立 Python 环境 (.venv) 并安装依赖..."
    & python -m venv (Join-Path $Root ".venv")
    & $VenvPy -m pip install --disable-pip-version-check -r (Join-Path $Root "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Failed to install Python dependencies." }
}

# 3. Ensure portable llama.cpp runtime (auto-detect CUDA 13.5 / 12.4 / Vulkan / CPU x64)
$LlamaDir = Join-Path $Root "runtime\llama.cpp"
$LlamaExe = Join-Path $LlamaDir "llama-server.exe"
if (-not (Test-Path $LlamaExe)) {
    Say ">>> [2/3] Auto-installing portable llama.cpp runtime for your GPU/CPU..." ">>> [2/3] 正在根据本机显卡/CPU 自动下载便携版 llama.cpp 推理引擎..."
    New-Item -ItemType Directory -Force -Path $LlamaDir | Out-Null
    $TmpDir = Join-Path $Root "runtime\_tmp"
    New-Item -ItemType Directory -Force -Path $TmpDir | Out-Null

    $Proxy = Get-SystemProxyUrl
    $Rel = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" -TimeoutSec 20
    $Tag = $Rel.tag_name

    # Detect NVIDIA CUDA version from nvidia-smi
    $CudaTarget = ""
    if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
        $SmiOut = (nvidia-smi 2>&1 | Out-String)
        if ($SmiOut -match "CUDA[^:]*:\s*(\d+)\.(\d+)") {
            $Major = [int]$Matches[1]
            if ($Major -ge 13) { $CudaTarget = "13" }
            elseif ($Major -ge 12) { $CudaTarget = "12" }
        }
    }

    $AssetsToFetch = @()
    if ($CudaTarget) {
        $MainAsset = $Rel.assets | Where-Object { $_.name -match "^llama-.*-bin-win-cuda-$CudaTarget.*-x64\.zip$" } | Select-Object -First 1
        $CudartAsset = $Rel.assets | Where-Object { $_.name -match "^cudart-llama-bin-win-cuda-$CudaTarget.*-x64\.zip$" } | Select-Object -First 1
        if (-not $MainAsset) {
            $MainAsset = $Rel.assets | Where-Object { $_.name -match "^llama-.*-bin-win-cuda-12.*-x64\.zip$" } | Select-Object -First 1
            $CudartAsset = $Rel.assets | Where-Object { $_.name -match "^cudart-llama-bin-win-cuda-12.*-x64\.zip$" } | Select-Object -First 1
        }
        if ($MainAsset) { $AssetsToFetch += $MainAsset }
        if ($CudartAsset) { $AssetsToFetch += $CudartAsset }
    }

    if ($AssetsToFetch.Count -eq 0) {
        # Fallback to Vulkan x64, then CPU AVX2/x64
        $Fallback = $Rel.assets | Where-Object { $_.name -match "^llama-.*-bin-win-vulkan-x64\.zip$" } | Select-Object -First 1
        if (-not $Fallback) {
            $Fallback = $Rel.assets | Where-Object { $_.name -match "^llama-.*-bin-win-cpu-x64\.zip$" -or $_.name -match "^llama-.*-bin-win-avx2-x64\.zip$" } | Select-Object -First 1
        }
        if (-not $Fallback) { throw "Could not find matching Windows x64 llama.cpp asset in release $Tag." }
        $AssetsToFetch += $Fallback
    }

    foreach ($Asset in $AssetsToFetch) {
        $ZipPath = Join-Path $TmpDir $Asset.name
        Write-Host "    Downloading $($Asset.name) ($Tag) ..."
        $CurlArgs = @("-L", "--retry", "3", "--retry-delay", "2", "-C", "-", "-o", $ZipPath, $Asset.browser_download_url)
        if ($Proxy) { $CurlArgs = @("--proxy", $Proxy) + $CurlArgs }
        & curl.exe @CurlArgs
        if ($LASTEXITCODE -ne 0) { throw "Failed to download $($Asset.name)" }
        Expand-Archive -Path $ZipPath -DestinationPath $LlamaDir -Force
    }
    Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue
}

# 4. Compile native 17KB ModelTray.exe via Windows built-in csc.exe if missing or outdated
$TrayExe = Join-Path $Root "ModelTray.exe"
$TrayCs = Join-Path $Root "tray\ModelTray.cs"
$NeedBuild = (-not (Test-Path $TrayExe)) -or ((Get-Item $TrayCs).LastWriteTimeUtc -gt (Get-Item $TrayExe).LastWriteTimeUtc)
if ($NeedBuild) {
    Say ">>> [3/3] Compiling native system tray controller (ModelTray.exe)..." ">>> [3/3] 正在使用系统自带编译器生成托盘程序 (ModelTray.exe)..."
    & (Join-Path $Root "tray\build.ps1")
}

if ($SetupOnly) { exit 0 }

# 5. Check if any model weights are downloaded; launch tray (or show quickstart guide on fresh clone)
& $VenvPy (Join-Path $Root "manage.py") hardware
Write-Host ""
& $VenvPy (Join-Path $Root "manage.py") list
Write-Host ""

# Generate router preset if at least one model is ready
$HasReadyModel = $false
try {
    & $VenvPy (Join-Path $Root "manage.py") router --dry-run *> $null
    if ($LASTEXITCODE -eq 0) { $HasReadyModel = $true }
} catch {}

$ExistingTray = Get-Process ModelTray -ErrorAction SilentlyContinue
if (-not $ExistingTray) {
    if ($HasReadyModel) {
        Start-Process -FilePath $TrayExe -ArgumentList "--autostart" -WorkingDirectory $Root
    } else {
        Start-Process -FilePath $TrayExe -WorkingDirectory $Root
    }
}

if ($HasReadyModel) {
    Say "System Tray is active in the bottom-right corner! Web UI -> http://127.0.0.1:8081" "右下角系统托盘已启动！聊天网页 -> http://127.0.0.1:8081"
    Say "Tip: Right-click the tray icon anytime to switch English / 中文 or free VRAM/RAM." "提示：右键右下角托盘图标可随时切换 中/英文 或一键释放显存与内存。"
} else {
    Say "No model weights downloaded yet. Download a registered model with:" "当前尚未下载模型权重，运行以下命令即可评估并下载："
    Write-Host "  .\manage.bat check qwen4-35b-a3b" -ForegroundColor Yellow
    Write-Host "  .\manage.bat download qwen4-35b-a3b" -ForegroundColor Yellow
    Write-Host "  (Switch CLI/Tray to Chinese anytime:  .\manage.bat lang zh)" -ForegroundColor DarkGray
    Write-Host ""
    Pause
}
