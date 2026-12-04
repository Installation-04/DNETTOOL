; Installateur de DNET Tool (Inno Setup 6). Compilé par le workflow de release et par la CI:
;   iscc /DAppVersion=0.2.0-beta.1 /DAppVersionNumeric=0.2.0.0 /DSourceDir=C:\chemin\dist\DNET_Tool /DStandardDir=C:\chemin\dist\standard installer\DNET_Tool.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "0.0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\DNET_Tool"
#endif
#ifndef StandardDir
  #define StandardDir "..\dist\standard"
#endif
#define AppName "DNET Tool"
#define AppExe "DNET_Tool.exe"
#define RepoUrl "https://github.com/Installation-04/DNETTOOL"

[Setup]
; Ne jamais changer cet identifiant: il permet aux mises à jour de remplacer la version installée.
AppId={{B3E1F5C2-6C3B-4E8F-9A52-7D1D0C9A4F10}
AppName={#AppName}
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersionNumeric}
AppPublisher=Les contributeurs de DNET Tool
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
LicenseFile=..\LICENSE
SetupIconFile=..\app\assets\dnet_tool.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir=..\dist
OutputBaseFilename=DNET_Tool_Setup_v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; L'assistant propose « pour tous les utilisateurs » (droits administrateur) ou « pour moi seulement ».
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; L'application crée ce mutex: l'installateur propose de la fermer pendant une mise à jour.
AppMutex=DNETToolMutex
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
SetupLogging=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\STANDARD.md"; DestDir: "{app}\Documentation"; Flags: ignoreversion
Source: "{#StandardDir}\*"; DestDir: "{app}\Standard automate"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{#AppName} (démonstration, sans automate)"; Filename: "{app}\{#AppExe}"; Parameters: "--demo"
Name: "{group}\Standard automate (fichiers pour Studio 5000)"; Filename: "{app}\Standard automate"
Name: "{group}\Documentation (installation du standard)"; Filename: "{app}\Documentation\STANDARD.md"
Name: "{group}\Désinstaller {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; Après une installation avec l'assistant: case « Lancer DNET Tool ».
Filename: "{app}\{#AppExe}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent
; Après une mise à jour silencieuse (lancée depuis l'application): on relance l'application.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
// Relance après une mise à jour silencieuse, sauf si /NORELAUNCH=1 (tests automatisés).
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:NORELAUNCH|0}') <> '1');
end;

// À la désinstallation, les réglages, sites et historiques de l'utilisateur sont conservés,
// sauf si l'utilisateur demande de les supprimer.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  dataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    dataDir := ExpandConstant('{userappdata}\DNET Tool');
    if DirExists(dataDir) and (not UninstallSilent) then
      if MsgBox('Supprimer aussi vos réglages, sites et historiques ?' + #13#10 + #13#10 + dataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(dataDir, True, True, True);
  end;
end;
