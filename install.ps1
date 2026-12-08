# Install ai-custom-design once and make it visible to every agent on this Windows machine.
#   powershell -ExecutionPolicy Bypass -File install.ps1        # agents that are installed
#   powershell -ExecutionPolicy Bypass -File install.ps1 -All   # every known location
# One real copy lives in %USERPROFILE%\.agents\skills\ai-custom-design; other agents get a
# directory junction to it (no administrator rights needed). Claude in the claude.ai /
# desktop app cannot read local folders: upload ai-custom-design.skill there (see README).
param([switch]$All)
$ErrorActionPreference = 'Stop'
$Name = 'ai-custom-design'
$Source = $PSScriptRoot
$Canonical = Join-Path $HOME ".agents\skills\$Name"
$Targets = @(
  @{ Home = "$HOME\.claude";  Dir = "$HOME\.claude\skills" },   # Claude Code
  @{ Home = "$HOME\.codex";   Dir = "$HOME\.codex\skills" },    # older Codex versions
  @{ Home = "$HOME\.copilot"; Dir = "$HOME\.copilot\skills" },  # GitHub Copilot / VS Code
  @{ Home = "$HOME\.gemini";  Dir = "$HOME\.gemini\skills" },   # Gemini CLI
  @{ Home = "$HOME\.cursor";  Dir = "$HOME\.cursor\skills" }    # Cursor
)
if (-not (Test-Path (Join-Path $Source 'SKILL.md'))) { throw "找不到 $Source\SKILL.md，请在技能文件夹内运行" }
$stamp = Get-Date -Format 'yyyyMMddHHmmss'

New-Item -ItemType Directory -Force -Path (Split-Path $Canonical) | Out-Null
$same = (Test-Path $Canonical) -and ((Resolve-Path $Source).Path -eq (Get-Item $Canonical).FullName)
if (-not $same) {
  if (Test-Path $Canonical) { Rename-Item $Canonical "$Canonical.bak-$stamp"; Write-Host "旧版本已备份：$Canonical.bak-$stamp" }
  New-Item -ItemType Directory -Force -Path $Canonical | Out-Null
  Get-ChildItem -Force $Source | Where-Object { $_.Name -ne '.git' } | Copy-Item -Destination $Canonical -Recurse -Force
}
Write-Host "✓ 主安装位置：$Canonical"

foreach ($t in $Targets) {
  if (-not $All -and -not (Test-Path $t.Home)) { continue }
  New-Item -ItemType Directory -Force -Path $t.Dir | Out-Null
  $link = Join-Path $t.Dir $Name
  if (Test-Path $link) {
    $item = Get-Item $link -Force
    if ($item.LinkType) { $item.Delete() }
    else { Rename-Item $link "$link.bak-$stamp"; Write-Host "旧版本已备份：$link.bak-$stamp" }
  }
  New-Item -ItemType Junction -Path $link -Target $Canonical | Out-Null
  Write-Host "✓ 已链接：$link"
}
Write-Host "完成。重新打开各个 AI 工具即可看到 $Name。Claude 网页/桌面应用请另外上传 $Name.skill。"
