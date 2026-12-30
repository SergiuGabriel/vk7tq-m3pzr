; Afterwedd for Windows: a real installer (owner 2026-12-07: the zip was run without extracting -> "Failed to load
; Python DLL"; the folder inside was still called MoneyMakingMachine). No admin rights needed: installs for this user.
#define AppVer GetEnv("AW_VER")
[Setup]
AppId={{6F1C2B7E-5A4D-4C8E-9B1F-AF7E2D3C9A51}
AppName=Afterwedd
AppVersion={#AppVer}
AppPublisher=Afterwedd
AppPublisherURL=https://afterwedd.com
DefaultDirName={localappdata}\Programs\Afterwedd
DefaultGroupName=Afterwedd
DisableProgramGroupPage=yes
; v9.1.2 (owner 30 Dec 2026: "nu ma lasa sa il instalez unde vreau eu"): the folder is asked at the first installation; an update stays where
; the app is (UsePreviousAppDir) and asks nothing. The big files: the app itself asks at its first start (bigfiles.py).
DisableDirPage=auto
UsePreviousAppDir=yes
DirExistsWarning=no
AppendDefaultDirName=yes
UsedUserAreasWarning=no
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Afterwedd Setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\Afterwedd.exe
Compression=lzma2/fast
SolidCompression=no
ArchitecturesAllowed=x64compatible
; v8.1.0: Qt 6 needs Windows 10 1809 or newer (= tools/pins/requires.json "win"): Setup says so instead of a broken app
MinVersion=10.0.17763
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
CloseApplications=yes

[Files]
Source: "..\dist\Afterwedd\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Afterwedd"; Filename: "{app}\Afterwedd.exe"
Name: "{autodesktop}\Afterwedd"; Filename: "{app}\Afterwedd.exe"

[Run]
Filename: "{app}\Afterwedd.exe"; Description: "Open Afterwedd"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Afterwedd.exe"; Flags: nowait; Check: WizardSilent
