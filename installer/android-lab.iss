; android-lab Inno Setup 安装包脚本
; 本地/CI 由 iscc 调用：iscc /DAppVersion=<版本> installer\android-lab.iss
; 只打包自包含 GUI 可执行；Python CLI、SDK、镜像均不随包（见 README）。

#ifndef AppVersion
  #define AppVersion "1.4.0"
#endif

[Setup]
AppName=AndroidLab 引擎工具箱
AppPublisher=cuibolan
AppPublisherURL=https://github.com/cuibolan/android-lab
AppVersion={#AppVersion}
; 装到用户目录（%LOCALAPPDATA%\Programs），低特权免 UAC，便于在安装目录写运行数据
DefaultDirName={userpf}\AndroidLab
DefaultGroupName=AndroidLab
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=android-{#AppVersion}-win-x64-setup
SetupIconFile=..\app-winui\app.ico
UninstallDisplayIcon={app}\LabWinUI.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableWelcomePage=no
ShowLanguageDialog=no

[Languages]
Name: "chinese"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\LabWinUI\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs; Excludes: "*.pdb"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加选项:"

[Icons]
Name: "{group}\AndroidLab"; Filename: "{app}\LabWinUI.exe"
Name: "{group}\卸载 AndroidLab"; Filename: "{uninstallexe}"
Name: "{autodesktop}\AndroidLab"; Filename: "{app}\LabWinUI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LabWinUI.exe"; Description: "启动 AndroidLab"; Flags: nowait postinstall skipifsilent
