# Construit l'application Windows: dossier PyInstaller, installateur (Inno Setup) et archive portable.
# Utilisé par build.bat, la CI et le workflow de release.  Sortie dans dist\
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$ver = (python scripts/print_version.py).Trim()
$num = (python scripts/print_version.py --numeric).Trim()
Write-Host "=== DNET Tool $ver ($num) ==="

Remove-Item dist, build -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "=== PyInstaller ==="
pyinstaller --noconfirm --clean --windowed --name DNET_Tool --icon app/assets/dnet_tool.ico --paths app `
  --add-data "app/codes_fr.json;." --add-data "app/assets;assets" `
  --hidden-import truststore --collect-data certifi `
  --exclude-module pytest --exclude-module matplotlib --exclude-module numpy --exclude-module pandas `
  app/run_dnet_diag.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }
# Mises à jour HTTPS: le magasin de certificats de Windows (truststore) et le paquet certifi doivent être embarqués
if (-not (Get-ChildItem dist\DNET_Tool -Recurse -Filter cacert.pem -ErrorAction SilentlyContinue)) { throw "certifi (cacert.pem) absent du build" }
# truststore est un module Python (dans l'archive PYZ de l'exécutable): on lit la liste des modules embarqués
$toc = "build\DNET_Tool\PYZ-00.toc"
if (-not (Test-Path $toc)) { throw "$toc introuvable (impossible de vérifier truststore)" }
if (-not (Select-String -Path $toc -Pattern "'truststore'" -Quiet)) { throw "truststore absent du build" }
$exe = "dist\DNET_Tool\DNET_Tool.exe"
if (-not (Test-Path $exe)) { throw "$exe introuvable" }
$p = Start-Process -FilePath $exe -ArgumentList "--version" -PassThru -Wait -NoNewWindow
if ($p.ExitCode -ne 0) { throw "L'exécutable ne démarre pas (code $($p.ExitCode))" }

Write-Host "=== Fichiers du standard automate ==="
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name Controller --out-dir dist\standard
if ($LASTEXITCODE -ne 0) { throw "make_l5x.py a échoué" }

Write-Host "=== Installateur (Inno Setup) ==="
$iscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) {
  $iscc = Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"
}
if (-not (Test-Path $iscc)) {
  choco install innosetup -y --no-progress
  $iscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
}
if (-not (Test-Path $iscc)) { Write-Warning "Inno Setup introuvable: installateur non construit"; exit 0 }
$srcDir = (Resolve-Path "dist\DNET_Tool").Path
$stdDir = (Resolve-Path "dist\standard").Path
& $iscc "/DAppVersion=$ver" "/DAppVersionNumeric=$num" "/DSourceDir=$srcDir" "/DStandardDir=$stdDir" installer\DNET_Tool.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué" }

Write-Host "=== Archive portable ==="
Compress-Archive -Path "dist\DNET_Tool\*" -DestinationPath "dist\DNET_Tool_Portable_v$ver.zip" -Force
Get-ChildItem dist -File | ForEach-Object { "{0}  {1:N1} Mo" -f $_.Name, ($_.Length / 1MB) }
