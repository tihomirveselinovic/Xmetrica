; Inno Setup script for the Xmetrica Windows installer.
; Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
; Build:  ISCC.exe /DAppVersion=0.1.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{0305CCDC-EC9D-4A0E-814E-288621F98E3C}
AppName=Xmetrica
AppVersion={#AppVersion}
AppVerName=Xmetrica {#AppVersion}
AppPublisher=Tihomir Veselinović
AppPublisherURL=mailto:tihomir.veselinovic@gmail.com
AppContact=tihomir.veselinovic@gmail.com
AppCopyright=Copyright (C) 2026 Tihomir Veselinović
DefaultDirName={autopf}\Xmetrica
DefaultGroupName=Xmetrica
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=Xmetrica-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
SetupIconFile=..\xmetrica\resources\xmetrica.ico
UninstallDisplayIcon={app}\Xmetrica.exe
LicenseFile=..\LICENSE
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "assocproj"; Description: "Open Xmetrica projects (.xmetrica) with Xmetrica"

[Files]
Source: "..\dist\Xmetrica\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Xmetrica"; Filename: "{app}\Xmetrica.exe"
Name: "{group}\Uninstall Xmetrica"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Xmetrica"; Filename: "{app}\Xmetrica.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.xmetrica"; ValueType: string; ValueName: ""; ValueData: "Xmetrica.Project"; Flags: uninsdeletevalue; Tasks: assocproj
Root: HKA; Subkey: "Software\Classes\Xmetrica.Project"; ValueType: string; ValueName: ""; ValueData: "Xmetrica project"; Flags: uninsdeletekey; Tasks: assocproj
Root: HKA; Subkey: "Software\Classes\Xmetrica.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\Xmetrica.exe,0"; Tasks: assocproj
Root: HKA; Subkey: "Software\Classes\Xmetrica.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Xmetrica.exe"" ""%1"""; Tasks: assocproj

[Run]
Filename: "{app}\Xmetrica.exe"; Description: "Start Xmetrica"; Flags: nowait postinstall skipifsilent
