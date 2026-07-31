#define MyAppName "校园网自动登录"
#define MyAppVersion "2.0.4"
#define MyAppExeName "CampusNetAutoLogin.exe"

[Setup]
AppId={{A67E685B-904C-4BCA-8328-5399995A5ED8}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Local Package
DefaultDirName={localappdata}\Programs\CampusNetAutoLogin
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UsePreviousTasks=no
OutputDir=..\..\outputs
OutputBaseFilename=CampusNetAutoLogin-Setup-2.0.4
SetupIconFile=assets\campusnet.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "autostart"; Description: "登录 Windows 后自动运行"; GroupDescription: "其他选项："; Flags: unchecked
Name: "desktopicon"; Description: "创建桌面设置快捷方式"; GroupDescription: "其他选项："; Flags: unchecked

[Files]
Source: "dist\CampusNetAutoLogin\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\校园网自动登录设置"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--configure"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; IconIndex: 0
Name: "{autodesktop}\校园网自动登录"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--configure"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; IconIndex: 0; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CampusNetAutoLogin"; ValueData: """{app}\{#MyAppExeName}"" --background"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--stop"; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppExeName}"; Parameters: "--configure"; Description: "打开设置并填写校园网账号"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--stop"; RunOnceId: "StopCampusNetWorker"; Flags: runhidden waituntilterminated skipifdoesntexist

[Code]
procedure StopWorkerAt(const InstallDir: String);
var
  ExePath: String;
  ResultCode: Integer;
begin
  if InstallDir = '' then
    Exit;
  ExePath := AddBackslash(InstallDir) + '{#MyAppExeName}';
  if FileExists(ExePath) then
    Exec(ExePath, '--stop', InstallDir, SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function InitializeSetup(): Boolean;
var
  PreviousInstallDir: String;
begin
  if RegQueryStringValue(
       HKCU,
       'Software\Microsoft\Windows\CurrentVersion\Uninstall\{A67E685B-904C-4BCA-8328-5399995A5ED8}_is1',
       'InstallLocation',
       PreviousInstallDir) then
    StopWorkerAt(PreviousInstallDir);
  StopWorkerAt(ExpandConstant('{localappdata}\Programs\CampusNetAutoLogin'));
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not WizardIsTaskSelected('autostart') then
      RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'CampusNetAutoLogin');
    if not WizardIsTaskSelected('desktopicon') then
      DeleteFile(ExpandConstant('{autodesktop}\校园网自动登录.lnk'));
  end;
end;
