param(
    [string]$Tag = ""
)

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com"
$RepoDir = "C:\geowork_tools_qgis"
$PluginDir = Join-Path $env:APPDATA "QGIS\QGIS3\profiles\default\python\plugins\geowork_tools_qgis"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git nao encontrado no PATH. Instale o Git antes de continuar."
}

if (-not (Test-Path (Join-Path $RepoDir ".git"))) {
    Write-Host "Clonando repositorio em $RepoDir..." -ForegroundColor Cyan
    git clone $RepoUrl $RepoDir
    if ($LASTEXITCODE -ne 0) { throw "Falha ao clonar o repositorio." }
} else {
    Set-Location $RepoDir
    $pendentes = git status -s
    if ($pendentes) {
        Write-Host "Alteracoes locais detectadas em $RepoDir:" -ForegroundColor Yellow
        $pendentes | ForEach-Object { Write-Host "  $_" }
        throw "Resolva ou registre as alteracoes locais antes de atualizar."
    }
    git fetch --tags origin
    if ($LASTEXITCODE -ne 0) { throw "Falha ao buscar atualizacoes do remoto." }
}

Set-Location $RepoDir
if ($Tag) {
    Write-Host "Fixando versao na tag $Tag..." -ForegroundColor Cyan
    git checkout $Tag
    if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel alternar para a tag $Tag." }
} else {
    Write-Host "Atualizando branch main..." -ForegroundColor Cyan
    git checkout main
    git pull --ff-only origin main
    if ($LASTEXITCODE -ne 0) { throw "Falha no git pull --ff-only." }
}

New-Item -ItemType Directory -Force -Path $PluginDir | Out-Null
Write-Host "Espelhando plugin para $PluginDir (preservando controle_vertices.db)..." -ForegroundColor Cyan
robocopy $RepoDir $PluginDir /MIR /XD ".git" "__pycache__" /XF "*.pyc" "controle_vertices.db" "controle_vertices.db-wal" "controle_vertices.db-shm" | Out-Null
if ($LASTEXITCODE -ge 8) {
    throw "Robocopy retornou codigo de erro $LASTEXITCODE."
}

Write-Host "Concluido! Recarregue ou ative 'GeoWork Tools for QGIS' no QGIS." -ForegroundColor Green
