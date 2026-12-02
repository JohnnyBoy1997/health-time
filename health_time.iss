; Health Time 安装程序脚本
; 用 Inno Setup 6 编译：ISCC.exe health_time.iss

#define MyAppName "Health Time"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Health Time"
#define MyAppExeName "HealthTime.exe"
#define MyAppId "{{7C4A9E2B-3F81-4D6A-9B57-2E8F1C5D0A34}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=installer
OutputBaseFilename=HealthTime-Setup-{#MyAppVersion}
SetupIconFile=health_time_icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
AllowNoIcons=yes
CloseApplications=yes
RestartApplications=no
AppMutex=HealthTimeIslandMutex
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} 安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
chinesesimplified.CreateDesktopIcon=创建桌面快捷方式
chinesesimplified.LaunchApp=立即启动 {#MyAppName}
chinesesimplified.AdditionalIcons=附加快捷方式：
chinesesimplified.AutoStart=开机自动启动
chinesesimplified.AlreadyRunning=Health Time 正在运行，请先退出后再继续安装。
english.CreateDesktopIcon=Create a desktop shortcut
english.LaunchApp=Launch {#MyAppName} now
english.AdditionalIcons=Additional shortcuts:
english.AutoStart=Start with Windows
english.AlreadyRunning=Health Time is running. Close it before continuing.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutoStart}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "HealthTime.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "health_time_icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "app.manifest"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\health_time_icon.ico"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\health_time_icon.ico"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; 卸载前先结束正在运行的实例
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#MyAppExeName}"; Flags: runhidden; RunOnceId: "KillApp"

[UninstallDelete]
; 清理用户数据（窗口位置记忆等）
Type: filesandordirs; Name: "{userappdata}\HealthTime"

[Code]
{ 安装前检查是否正在运行 }
function IsAppRunning(): Boolean;
var
  ResultCode: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#MyAppExeName}',
          '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    { taskkill 返回 0 表示成功杀掉了进程，说明它在运行 }
    Result := (ResultCode = 0);
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if IsAppRunning() then
  begin
    { 已经强制结束了，给用户一个提示 }
    MsgBox('检测到 Health Time 正在运行，已自动关闭。' + #13#10 +
           '安装完成后可重新启动。', mbInformation, MB_OK);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  RegKey: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { 删除自启注册表项（如果用户当初勾选了开机启动） }
    RegKey := 'Software\Microsoft\Windows\CurrentVersion\Run';
    RegDeleteValue(HKLM, RegKey, 'HealthTime');
    RegDeleteValue(HKCU, RegKey, 'HealthTime');
  end;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  { 卸载前结束进程 }
  IsAppRunning();
end;
