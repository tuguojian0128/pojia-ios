# 志鹏破甲器 · Windows 打包脚本
#
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -NoZip
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -NoSmoke
#
# 产物：
#   dist\志鹏破甲器\志鹏破甲器.exe       图形界面
#   dist\志鹏破甲器\志鹏破甲器-cli.exe   命令行
#   dist\zhipeng-pojia-windows-x64-v1.0.3.zip
param(
    [switch]$NoZip,
    [switch]$NoSmoke
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
Set-Location $PSScriptRoot

$AppName = '志鹏破甲器'
$AppVer = '1.0.3'
$Py = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
$Root = $PSScriptRoot
$Dist = Join-Path $Root 'dist'
$ExeDir = Join-Path $Dist $AppName
$Gui = Join-Path $ExeDir "$AppName.exe"
$Cli = Join-Path $ExeDir "$AppName-cli.exe"

Write-Host "▶ 用 $Py（$(& $Py -V 2>&1)）"
& $Py -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) { throw '这个 Python 没有 tkinter。用 python.org 官方安装包，勾选 tcl/tk。' }
& $Py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host '▶ 安装 PyInstaller'
    & $Py -m pip install --upgrade pyinstaller
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 安装失败' }
}

Write-Host '▶ 清理旧产物'
Remove-Item (Join-Path $Root 'build') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $ExeDir -Recurse -Force -ErrorAction SilentlyContinue

Write-Host '▶ PyInstaller 打包（x64）'
& $Py -m PyInstaller --noconfirm --clean (Join-Path $Root '志鹏破甲器-windows.spec')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 打包失败' }
if (-not (Test-Path $Gui)) { throw "找不到 $Gui" }
if (-not (Test-Path $Cli)) { throw "找不到 $Cli" }

if (-not $NoSmoke) {
    $SmokeHome = Join-Path $Root '.build-home\win-smoke'
    New-Item -ItemType Directory -Force -Path $SmokeHome | Out-Null
    $env:POJIA_HOME = $SmokeHome

    Write-Host '▶ 冒烟：命令行只读自检'
    $out = Join-Path $env:TEMP 'pojia-win-status.json'
    $err = Join-Path $env:TEMP 'pojia-win-status.err'
    $p = Start-Process -FilePath $Cli -ArgumentList '--status' -Wait -PassThru -NoNewWindow `
        -RedirectStandardOutput $out -RedirectStandardError $err
    if ($p.ExitCode -ne 0) { Get-Content $err -ErrorAction SilentlyContinue; throw 'CLI --status 失败' }
    $json = Get-Content $out -Raw -Encoding UTF8 | ConvertFrom-Json
    $n = @($json).Count
    Write-Host "  ✓ CLI 正常，读到 $n 个席位"

    Write-Host '▶ 冒烟：主界面开关与词库工作台'
    foreach ($mode in @('--ui-selftest', '--workbench-selftest')) {
        $log = Join-Path $env:TEMP ("pojia-win" + ($mode -replace '--', '') + '.log')
        $p = Start-Process -FilePath $Cli -ArgumentList $mode -Wait -PassThru -NoNewWindow `
            -RedirectStandardOutput $log -RedirectStandardError ($log + '.err')
        if ($p.ExitCode -ne 0) {
            Get-Content $log -Tail 30 -ErrorAction SilentlyContinue
            throw "$mode 失败"
        }
        Write-Host "  ✓ $mode 通过"
    }

    Write-Host '▶ 冒烟：GUI 启动 3 秒后正常退出'
    $env:POJIA_GUI_SMOKE_MS = '3000'
    $p = Start-Process -FilePath $Gui -Wait -PassThru
    Remove-Item Env:POJIA_GUI_SMOKE_MS -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { throw "GUI 启动失败（exit $($p.ExitCode)）" }
    Write-Host '  ✓ GUI 启动与退出正常'
}

if (-not $NoZip) {
    Write-Host '▶ 打分发包'
    $Stage = Join-Path $Root '.build-home\win-release'
    Remove-Item $Stage -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path $Stage | Out-Null
    Copy-Item $ExeDir (Join-Path $Stage $AppName) -Recurse
    Copy-Item (Join-Path $Root '使用说明-windows.txt') (Join-Path $Stage '使用说明.txt')
    Copy-Item (Join-Path $Root 'README.md') $Stage
    Copy-Item (Join-Path $Root 'README-mac.md') $Stage
    Copy-Item (Join-Path $Root 'NOTICE.md') $Stage
    Copy-Item (Join-Path $Root 'LICENSE-workbench.txt') $Stage
    Copy-Item (Join-Path $Root 'docs') (Join-Path $Stage 'docs') -Recurse

    $hashLines = @()
    Get-ChildItem (Join-Path $Stage $AppName) -Filter '*.exe' | ForEach-Object {
        $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
        $hashLines += "$h  $AppName/$($_.Name)"
    }
    $hashLines | Out-File -Encoding utf8 (Join-Path $Stage 'SHA256SUMS.txt')

    $Zip = Join-Path $Dist ("zhipeng-pojia-windows-x64-v" + $AppVer + ".zip")
    Remove-Item $Zip -Force -ErrorAction SilentlyContinue
    Compress-Archive -Path (Join-Path $Stage '*') -DestinationPath $Zip
    Remove-Item $Stage -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "✓ 分发包：$Zip（$([math]::Round((Get-Item $Zip).Length / 1MB, 1)) MB）"
    Write-Host "  SHA256：$((Get-FileHash $Zip -Algorithm SHA256).Hash.ToLower())"
}

Write-Host ''
Write-Host "✓ 打包完成：$Gui"
Write-Host ''
Write-Host '用法：'
Write-Host "  双击 $Gui"
Write-Host "  或命令行： & '$Cli' --status"
Write-Host "           & '$Cli' --workbench"
