[Setup]
AppId=AEGIS-Studio
AppName=AEGIS Studio
AppVersion=0.1.0
AppPublisher=AEGIS Studio
DefaultDirName={localappdata}\Programs\AEGIS Studio
DefaultGroupName=AEGIS Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=AEGIS-Studio-Setup-0.1.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\AEGIS-Studio.exe
DisableProgramGroupPage=yes

[Files]
Source: "..\dist\AEGIS-Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\AEGIS Studio"; Filename: "{app}\AEGIS-Studio.exe"
Name: "{userdesktop}\AEGIS Studio"; Filename: "{app}\AEGIS-Studio.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\AEGIS-Studio.exe"; Description: "Launch AEGIS Studio"; Flags: nowait postinstall skipifsilent
