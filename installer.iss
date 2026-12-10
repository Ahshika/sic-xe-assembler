; Inno Setup script for the SIC / SIC-XE Assembler.
; Build the executables first (build_exe.bat), then:
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss
; Output: installer\SIC-Assembler-Setup-1.0.0.exe

#define AppName "SIC Assembler"
#define AppVersion "1.0.0"
#define AppExe "SIC Assembler.exe"

[Setup]
AppId={{6F0B8E52-3C1D-4B7A-9E2F-5A1C8D0B7E31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=CPE 217 System Programming Project
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer
OutputBaseFilename=SIC-Assembler-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "asmassoc"; Description: "Open .asm files with {#AppName}"; GroupDescription: "File association:"; Flags: unchecked

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\sicasm-cli.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "examples\*.asm"; DestDir: "{app}\examples"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Examples"; Filename: "{app}\examples"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.asm\OpenWithProgids"; ValueType: string; ValueName: "SICAssembler.asm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: asmassoc
Root: HKA; Subkey: "Software\Classes\SICAssembler.asm"; ValueType: string; ValueName: ""; ValueData: "SIC assembly source"; Flags: uninsdeletekey; Tasks: asmassoc
Root: HKA; Subkey: "Software\Classes\SICAssembler.asm\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: asmassoc
Root: HKA; Subkey: "Software\Classes\SICAssembler.asm\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: asmassoc

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
