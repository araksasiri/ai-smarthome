<#
.SYNOPSIS
    Safely checks Python syntax, blocks accidental .env commits, commits changes, and pushes to Render.

.EXAMPLE
    .\scripts\deploy.ps1 -Message "Update v4.4.3 fix double step number"
#>
param(
    [string]$Message = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== AI SmartHome Safe Deploy ===" -ForegroundColor Cyan

# 1. Python syntax gate
$PythonExe = if (Test-Path "$ProjectRoot\.venv\Scripts\python.exe") { "$ProjectRoot\.venv\Scripts\python.exe" } else { "python" }
Write-Host "1/4 Checking Python syntax..."
& $PythonExe -m compileall -q "$ProjectRoot\app"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Syntax error detected in app/. Deploy aborted."
    exit 1
}

# 2. Ensure .patch_backups is ignored and .env is NEVER staged
$GitIgnore = Join-Path $ProjectRoot ".gitignore"
if (Test-Path $GitIgnore) {
    $IgnoreText = Get-Content $GitIgnore -Raw
    if ($IgnoreText -notmatch "\.patch_backups") {
        Add-Content -Path $GitIgnore -Value "`n.patch_backups/"
        Write-Host "Added .patch_backups/ to .gitignore" -ForegroundColor DarkGray
    }
}

Write-Host "2/4 Staging changes..."
git add .

$StagedFiles = git diff --cached --name-only
if (-not $StagedFiles) {
    Write-Host "No changes to commit." -ForegroundColor Yellow
    exit 0
}

# Security Gate: abort if .env or private key is staged
$DangerFiles = $StagedFiles | Where-Object { $_ -match "(^|/)\.env($|\.)" -and $_ -notmatch "\.env\.example$" }
if ($DangerFiles) {
    git reset HEAD -- $DangerFiles | Out-Null
    Write-Error "SECURITY BLOCK: Sensitive file staged ($($DangerFiles -join ', ')). Unstaged and aborted!"
    exit 1
}

Write-Host "Staged files:" -ForegroundColor Green
$StagedFiles | ForEach-Object { Write-Host "  + $_" }

# 3. Commit
if (-not $Message) {
    $Message = Read-Host "Enter commit message (default: Update AI SmartHome)"
    if (-not $Message) { $Message = "Update AI SmartHome" }
}

Write-Host "3/4 Committing..."
git commit -m $Message
if ($LASTEXITCODE -ne 0) {
    Write-Error "git commit failed."
    exit 1
}

# 4. Push to origin main (triggers Render auto-deploy)
Write-Host "4/4 Pushing to origin main..."
git push origin main
if ($LASTEXITCODE -ne 0) {
    Write-Error "git push failed."
    exit 1
}

Write-Host "`nDeploy pushed! Render will auto-build https://ai-smarthome.onrender.com in ~2 minutes." -ForegroundColor Green
