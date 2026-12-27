; Makes Kestrel-Setup.exe out of the folder that python -m kestrel_tools.app has written (docs/APP.md):
;   iscc /DFolder=C:\...\dist\Kestrel /DVersion=2026.12.27 apps\kestrel_app.iss
; It installs for one person, without an administrator.
[Setup]
AppId=KestrelAutonomy
AppName=Kestrel
AppVersion={#Version}
AppPublisher=Kestrel Autonomy
AppPublisherURL=https://kestrel-autonomy.com
VersionInfoVersion={#Version}
DefaultDirName={autopf}\Kestrel
PrivilegesRequired=lowest
MinVersion=10.0.17763
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
SetupIconFile=kestrel_app.ico
UninstallDisplayIcon={app}\Kestrel.exe
WizardStyle=modern
; Nearly all of it is photos, which are compressed already.
Compression=lzma2/fast
LZMANumBlockThreads=4
OutputDir={#Folder}\..
OutputBaseFilename=Kestrel-Setup

[Files]
Source: "{#Folder}\Kestrel.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Folder}\site.zip"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Kestrel"; Filename: "{app}\Kestrel.exe"
Name: "{autodesktop}\Kestrel"; Filename: "{app}\Kestrel.exe"

[Run]
Filename: "{app}\Kestrel.exe"; Description: "Start Kestrel"; Flags: nowait postinstall skipifsilent
