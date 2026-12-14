# Test de fumée de l'installateur: installation silencieuse, vérifications, désinstallation.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$setup = (Get-ChildItem dist\DNET_Tool_Setup_v*.exe | Select-Object -First 1).FullName
if (-not $setup) { throw "Installateur introuvable dans dist\" }
$dir = Join-Path ([System.IO.Path]::GetTempPath()) "dnet_tool_install_test"
Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "Installation silencieuse dans $dir"
$p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/NORELAUNCH=1", "/DIR=`"$dir`"" -PassThru -Wait
if ($p.ExitCode -ne 0) { throw "L'installation a échoué (code $($p.ExitCode))" }

foreach ($f in "DNET_Tool.exe", "unins000.exe", "LICENSE", "Documentation\STANDARD.md", "Standard automate\DNET_Event_UDT.L5X", "Standard automate\DNET_STATUS.st", "Standard automate\DNET_STATUS_ladder.txt", "Standard automate\Instructions_installation_automate.pdf") {
  if (-not (Test-Path (Join-Path $dir $f))) { throw "Fichier installé manquant: $f" }
}
$lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\DNET Tool\DNET Tool.lnk"
if (-not (Test-Path $lnk)) { throw "Raccourci du menu Démarrer manquant: $lnk" }
$u = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" | Where-Object { $_.DisplayName -like "DNET Tool*" }
if (-not $u) { throw "Entrée « Applications et fonctionnalités » manquante" }
Write-Host "Entrée de désinstallation: $($u.DisplayName) $($u.DisplayVersion)"
$v = Start-Process -FilePath (Join-Path $dir "DNET_Tool.exe") -ArgumentList "--version" -PassThru -Wait -NoNewWindow
if ($v.ExitCode -ne 0) { throw "L'application installée ne démarre pas" }

Write-Host "Désinstallation silencieuse"
$un = Start-Process -FilePath (Join-Path $dir "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru -Wait
if ($un.ExitCode -ne 0) { throw "La désinstallation a échoué (code $($un.ExitCode))" }
Start-Sleep -Seconds 3
if (Test-Path (Join-Path $dir "DNET_Tool.exe")) { throw "DNET_Tool.exe est resté après la désinstallation" }
if (Test-Path $lnk) { throw "Le raccourci est resté après la désinstallation" }
Write-Host "Installateur OK"
