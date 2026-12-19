#define AppName "Tracepose"
#ifndef AppVersion
#define AppVersion "0.1.0"
#endif

[Setup]
AppId={{21D6233B-E99F-4E92-987C-55A248F9A58C}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Tracepose
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Tracepose-Setup
Compression=lzma2
SolidCompression=yes
LicenseFile=..\LICENSE
SetupIconFile=..\src\assets\favicon.ico
UninstallDisplayIcon={app}\Tracepose.exe

[Files]
Source: "..\dist\Tracepose\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Tracepose.exe"

[Run]
Filename: "{app}\Tracepose.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
