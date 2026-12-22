; =============================================================================
; Glance (瞬译) v1.0.0 — Inno Setup 6 Windows x64 Installer Script
; =============================================================================

#define MyAppName "Glance"
#define MyAppDisplayName "Glance（瞬译）"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Glance"
#define MyAppURL "https://github.com/your-username/glance-translator"
#define MyAppExeName "Glance.exe"

[Setup]
AppId={{8C6F2E1A-4D7B-4B9E-9A51-5E3C8B2A1F01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
AppComments=瑞士极简风格 Windows 实时大模型翻译工具（悬停翻译 / 选中自动翻译 / 截图 OCR）
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir=..\release
OutputBaseFilename=Glance-v{#MyAppVersion}-Windows-x64-Setup
SetupIconFile=..\assets\glance.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} v{#MyAppVersion}
WizardStyle=modern
WizardImageFile=wizard_side.bmp
WizardSmallImageFile=wizard_small.bmp
WizardImageStretch=yes
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
AppMutex=Glance_Translator_SingleInstance_Mutex
CloseApplications=yes
CloseApplicationsFilter=*.exe
DisableProgramGroupPage=auto
ShowLanguageDialog=auto
VersionInfoVersion=1.0.0.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} v{#MyAppVersion} Windows x64 安装程序
VersionInfoCopyright=Copyright (c) 2026 Glance Contributors (MIT License)

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl,ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
english.AutoStartTask=Launch Glance automatically when Windows starts (minimized to tray)
english.RemoveUserConfigPrompt=Do you also want to delete your saved API profiles and preferences in %APPDATA%\Glance?%n%n(Choose No if you plan to reinstall or upgrade later.)

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutoStartTask}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Glance\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "Glance（瞬译）实时大模型翻译"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; Comment: "Glance（瞬译）实时大模型翻译"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"" --minimized"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure StopRunningGlance();
var
  ResultCode: Integer;
begin
  // Gracefully terminate any tray-minimized Glance.exe before replacing or removing files
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Glance.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(250);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunningGlance();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  StopRunningGlance();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ConfigDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    ConfigDir := ExpandConstant('{userappdata}\{#MyAppName}');
    if DirExists(ConfigDir) and (not UninstallSilent) then
    begin
      if MsgBox(CustomMessage('RemoveUserConfigPrompt'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(ConfigDir, True, True, True);
      end;
    end;
  end;
end;
