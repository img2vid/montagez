#ifndef MyVersion
#define MyVersion "1.0.0"
#endif
[Setup]
AppId={{755BD676-7B1C-41B3-AC9F-6375DB82CC84}
AppName=Montagez
AppVersion={#MyVersion}
DefaultDirName={localappdata}\Programs\Montagez
DefaultGroupName=Montagez
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=Montagez-{#MyVersion}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Montagez.exe
[Files]
Source: "..\dist\Montagez\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Montagez"; Filename: "{app}\Montagez.exe"
Name: "{userdesktop}\Montagez"; Filename: "{app}\Montagez.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
[Run]
Filename: "{app}\Montagez.exe"; Description: "Launch Montagez"; Flags: nowait postinstall skipifsilent
