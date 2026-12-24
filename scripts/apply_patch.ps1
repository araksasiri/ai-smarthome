<#
.SYNOPSIS
    Applies the latest AI_SmartHome_v*.zip patch from Downloads (or a specified path),
    backs up replaced files, verifies Python syntax, and optionally commits & pushes to Render.

.EXAMPLE
    .\scripts\apply_patch.ps1
    .\scripts\apply_patch.ps1 -ZipPath "$env:USERPROFILE\Downloads\AI_SmartHome_v4.4.3_FixDoubleStepNum.zip" -AutoPush
#>
param(
    [string]$ZipPath = "",
    [string]$CommitMessage = "",
    [switch]$AutoPush
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== AI SmartHome Patch Applier ===" -ForegroundColor Cyan
Write-Host "Project Root: $ProjectRoot"

# 1. Locate ZIP file
if (-not $ZipPath) {
    $Downloads = Join-Path $env:USERPROFILE "Downloads"
    $LatestZip = Get-ChildItem -Path $Downloads -Filter "AI_SmartHome_v*.zip" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $LatestZip) {
        Write-Error "No AI_SmartHome_v*.zip found in $Downloads. Pass -ZipPath explicitly."
        exit 1
    }
    $ZipPath = $LatestZip.FullName
}

if (-not (Test-Path $ZipPath)) {
    Write-Error "ZIP file not found: $ZipPath"
    exit 1
}

$ZipName = Split-Path -Leaf $ZipPath
Write-Host "Selected Patch: $ZipName" -ForegroundColor Green

# 2. Extract to temp folder first so we can back up existing files cleanly
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$TempDir = Join-Path $env:TEMP "ai_smarthome_patch_$Timestamp"
$BackupDir = Join-Path $ProjectRoot ".patch_backups\$Timestamp"
New-Item -ItemType Directory -Path $TempDir -Force | Out-Null

try {
    Expand-Archive -Path $ZipPath -DestinationPath $TempDir -Force
    $ExtractedFiles = Get-ChildItem -Path $TempDir -File -Recurse

    if (-not $ExtractedFiles) {
        Write-Error "ZIP archive is empty."
        exit 1
    }

    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null

    foreach ($File in $ExtractedFiles) {
        $RelPath = $File.FullName.Substring($TempDir.Length).TrimStart('\', '/')
        $DestPath = Join-Path $ProjectRoot $RelPath
        $DestDir = Split-Path -Parent $DestPath

        if (Test-Path $DestPath) {
            $BackupTarget = Join-Path $BackupDir $RelPath
            $BackupTargetDir = Split-Path -Parent $BackupTarget
            New-Item -ItemType Directory -Path $BackupTargetDir -Force | Out-Null
            Copy-Item -Path $DestPath -Destination $BackupTarget -Force
        }

        if (-not (Test-Path $DestDir)) {
            New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
        }
        Copy-Item -Path $File.FullName -Destination $DestPath -Force
        Write-Host "  [Updated] $RelPath" -ForegroundColor Yellow
    }

    Write-Host "Backup saved to: .patch_backups\$Timestamp" -ForegroundColor DarkGray
}
finally {
    if (Test-Path $TempDir) { Remove-Item -Path $TempDir -Recurse -Force }
}

# 3. Verify Python syntax across app/
Write-Host "`nRunning Python syntax check..." -ForegroundColor Cyan
$PythonExe = if (Test-Path "$ProjectRoot\.venv\Scripts\python.exe") { "$ProjectRoot\.venv\Scripts\python.exe" } else { "python" }
& $PythonExe -m compileall -q "$ProjectRoot\app"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python syntax check FAILED! Roll back using .patch_backups\$Timestamp"
    exit 1
}
Write-Host "Syntax check PASSED." -ForegroundColor Green

# 4. Run check_env.py if available
$CheckEnv = Join-Path $PSScriptRoot "check_env.py"
if (Test-Path $CheckEnv) {
    & $PythonExe $CheckEnv --quiet-ok
}

# 5. Git status & optional deploy
if (-not $CommitMessage) {
    $CommitMessage = "Apply patch: $([System.IO.Path]::GetFileNameWithoutExtension($ZipName))"
}

if ($AutoPush) {
    & (Join-Path $PSScriptRoot "deploy.ps1") -Message $CommitMessage
} else {
    Write-Host "`nGit status preview:" -ForegroundColor Cyan
    git status --short
    $Ans = Read-Host "`nCommit and push to GitHub/Render now with message '$CommitMessage'? (Y/n)"
    if ($Ans -eq "" -or $Ans -match "^[Yy]") {
        & (Join-Path $PSScriptRoot "deploy.ps1") -Message $CommitMessage
    } else {
        Write-Host "Skipped git push. Run .\scripts\deploy.ps1 when ready." -ForegroundColor Yellow
    }
}
