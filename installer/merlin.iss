; Merlin Windows x64 installer source (S8 / SN8).
#define MyAppName "Merlin"
#define MyAppVersion "3.0"

[Setup]
AppId={{A28E471A-83C7-41A1-B4A1-7C55C8A80B91}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\Merlin
DefaultGroupName=Merlin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputBaseFilename=merlin_setup
Compression=lzma2
SolidCompression=yes
Uninstallable=yes

[Files]
Source: "..\Pipeline\*"; DestDir: "{app}\Pipeline"; Flags: recursesubdirs ignoreversion
Source: "..\Tools\*"; DestDir: "{app}\Tools"; Flags: recursesubdirs ignoreversion
Source: "..\Dashboard\*"; DestDir: "{app}\Dashboard"; Flags: recursesubdirs ignoreversion
Source: "..\config\*"; DestDir: "{commonappdata}\Merlin\config"; Flags: recursesubdirs onlyifdoesntexist
Source: "..\Licenses\*"; DestDir: "{app}\Licenses"; Flags: recursesubdirs ignoreversion
Source: "release-manifest.json"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\Merlin\Logs"

[Icons]
Name: "{group}\Merlin Control Center"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\Dashboard\main.py"""

[Run]
Filename: "{app}\python\python.exe"; Parameters: """{app}\Tools\artifact_integrity.py"" ""{app}\release-manifest.json"" ""{app}"""; StatusMsg: "Verifying Merlin artifacts"; Flags: runhidden waituntilterminated

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; User configuration and logs under ProgramData are intentionally retained.
