@echo off
chcp 65001 >nul
setlocal

set "ORIGEM=C:\geowork_tools_qgis"
set "PERFIL=%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\geowork_tools_qgis"
set "BACKUPS=C:\Backups_GeoWork"

echo [1/3] Espelhando codigo para o perfil ativo do QGIS...
robocopy "%ORIGEM%" "%PERFIL%" /MIR /XD __pycache__ .git /XF *.pyc *.pyo /NFL /NDL /NJH /NJS

echo [2/3] Gerando backup ZIP datado e commit Git...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$Data = Get-Date -Format 'yyyy-MM-dd_HHmm';" ^
  "$Origem = 'C:\geowork_tools_qgis';" ^
  "$Destino = 'C:\Backups_GeoWork';" ^
  "New-Item -ItemType Directory -Force -Path $Destino | Out-Null;" ^
  "$Stage = Join-Path $env:TEMP ('geowork_stage_' + $Data);" ^
  "Copy-Item -Path $Origem -Destination $Stage -Recurse -Force;" ^
  "Get-ChildItem -Path $Stage -Recurse -Include '__pycache__', '.git', '*.pyc', '*.pyo' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue;" ^
  "$Zip = Join-Path $Destino ('geowork_tools_qgis_' + $Data + '.zip');" ^
  "Compress-Archive -Path ($Stage + '\*') -DestinationPath $Zip -Force;" ^
  "Remove-Item -Path $Stage -Recurse -Force;" ^
  "Write-Host ('ZIP salvo em: ' + $Zip) -ForegroundColor Green;" ^
  "if (Get-Command git -ErrorAction SilentlyContinue) {" ^
  "  Set-Location $Origem;" ^
  "  if (-not (Test-Path (Join-Path $Origem '.git'))) { git init | Out-Null }" ^
  "  git add .;" ^
  "  git commit -m ('Manutencao GeoWork Tools - ' + $Data) 2>$null | Out-Null;" ^
  "  Write-Host 'Commit Git atualizado (se houve alteracoes).' -ForegroundColor Cyan;" ^
  "}"

echo [3/3] Concluido! Recarregue o plugin no QGIS (Plugin Reloader ou Gerenciador de Complementos).
pause