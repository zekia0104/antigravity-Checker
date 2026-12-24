<#
.SYNOPSIS
  在 Windows 桌面创建「Antigravity-Checker」无黑框一键启动快捷方式。
#>
$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$vbsPath = Join-Path $scriptDir 'launch.vbs'
if (-not (Test-Path $vbsPath)) {
  throw "未找到 launch.vbs：$vbsPath"
}

$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop 'Antigravity-Checker.lnk'

$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut($lnkPath)
$sc.TargetPath = "$env:SystemRoot\System32\wscript.exe"
$sc.Arguments = "//B `"$vbsPath`""
$sc.WorkingDirectory = $scriptDir
$sc.Description = "Antigravity-Checker · 启动 Antigravity 前的可视化网络与安全体检（纯只读）"
$sc.IconLocation = "$env:SystemRoot\System32\imageres.dll,101"
$sc.Save()

Write-Host "✅ 已在桌面创建快捷方式：$lnkPath" -ForegroundColor Green
Write-Host "双击桌面上的 Antigravity-Checker 图标即可无黑框启动体检窗口！"
