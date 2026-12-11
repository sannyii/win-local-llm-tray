$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Src = Join-Path $Root "tray\ModelTray.cs"
$Out = Join-Path $Root "ModelTray.exe"
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

if (-not (Test-Path $Csc)) {
    throw "Windows built-in C# compiler not found at $Csc"
}

& $Csc /nologo /optimize+ /target:winexe /out:$Out `
    /r:System.dll `
    /r:System.Drawing.dll `
    /r:System.Windows.Forms.dll `
    $Src

if ($LASTEXITCODE -ne 0) {
    throw "Compilation failed with exit code $LASTEXITCODE"
}

$Item = Get-Item $Out
Write-Output "Built successfully: $($Item.FullName) ($([math]::Round($Item.Length/1KB, 1)) KB)"
