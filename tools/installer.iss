; Makes dist\Kris-setup.exe from dist\Kris. Run it through tools\package.py, which checks the app first.
#define Version "0.2.3"

[Setup]
AppId=KrisDesktopAssistant
AppName=Kris
AppVersion={#Version}
AppVerName=Kris {#Version}
AppPublisherURL=https://amit-ksh.github.io/kris/
VersionInfoVersion={#Version}
; for this user only, so no administrator prompt
PrivilegesRequired=lowest
DefaultDirName={autopf}\Kris
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SetupIconFile=..\app\ui\icon.ico
UninstallDisplayIcon={app}\Kris.exe
; Kris stays open in the background, so an update has to be able to close it
CloseApplications=force
RestartApplications=no
Compression=lzma2/normal
LZMANumBlockThreads=4
SolidCompression=yes
WizardStyle=modern
OutputDir=..\dist
OutputBaseFilename=Kris-setup

[Tasks]
Name: desktopicon; Description: "Put a shortcut on the desktop"; Flags: unchecked

[InstallDelete]
; files an older version had and this one does not
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Kris\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Kris"; Filename: "{app}\Kris.exe"
Name: "{autodesktop}\Kris"; Filename: "{app}\Kris.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Kris.exe"; Description: "Open Kris"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /T /IM Kris.exe"; Flags: runhidden; RunOnceId: "CloseKris"
