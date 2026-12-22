; *** Inno Setup 6.5+ Simplified Chinese (简体中文) Overlay for Glance ***

[LangOptions]
LanguageName=简体中文
LanguageID=$0804
LanguageCodePage=936
DialogFontName=Microsoft YaHei UI
DialogFontSize=9
WelcomeFontName=Microsoft YaHei UI
WelcomeFontSize=14

[Messages]
SetupAppTitle=安装向导
SetupWindowTitle=安装 - %1
UninstallAppTitle=卸载
UninstallAppFullTitle=卸载 %1

InformationTitle=提示
ConfirmTitle=确认
ErrorTitle=错误

SetupLdrStartupMessage=即将安装 %1，是否继续？
SetupAlreadyRunning=安装程序已在运行中。
OnlyOnTheseArchitectures=此程序仅支持以下架构的 Windows 系统：%n%n%1
AdminPrivilegesRequired=安装此程序需要管理员权限。
SetupAppRunningError=安装程序检测到 %1 正在运行。%n%n请先关闭该程序，然后点击「确定」继续，或点击「取消」退出。
UninstallAppRunningError=卸载程序检测到 %1 正在运行。%n%n请先关闭该程序，然后点击「确定」继续，或点击「取消」退出。

PrivilegesRequiredOverrideTitle=选择安装模式
PrivilegesRequiredOverrideInstruction=选择安装方式
PrivilegesRequiredOverrideText1=%1 可以为所有用户安装（需要管理员权限），或仅为当前用户安装。
PrivilegesRequiredOverrideText2=%1 可以仅为当前用户安装（无需管理员权限），或为所有用户安装。
PrivilegesRequiredOverrideAllUsers=为所有用户安装(&A)
PrivilegesRequiredOverrideAllUsersRecommended=为所有用户安装(&A)（推荐）
PrivilegesRequiredOverrideCurrentUser=仅为当前用户安装(&M)
PrivilegesRequiredOverrideCurrentUserRecommended=仅为当前用户安装(&M)（推荐）

ExitSetupTitle=退出安装
ExitSetupMessage=安装尚未完成。如果现在退出，将不会安装此程序。%n%n您可以稍后再次运行安装程序。%n%n确定要退出安装吗？

ButtonBack=< 上一步(&B)
ButtonNext=下一步(&N) >
ButtonInstall=安装(&I)
ButtonOK=确定
ButtonCancel=取消
ButtonYes=是(&Y)
ButtonYesToAll=全部是(&A)
ButtonNo=否(&N)
ButtonNoToAll=全部否(&O)
ButtonFinish=完成(&F)
ButtonBrowse=浏览(&B)...
ButtonWizardBrowse=浏览(&R)...
ButtonNewFolder=新建文件夹(&M)

SelectLanguageTitle=选择安装语言
SelectLanguageLabel=请选择安装过程中使用的语言。

ClickNext=点击「下一步」继续，或点击「取消」退出安装。
BrowseDialogTitle=浏览文件夹
BrowseDialogLabel=请在下方列表中选择一个文件夹，然后点击「确定」。
NewFolderName=新建文件夹

WelcomeLabel1=欢迎使用 [name] 安装向导
WelcomeLabel2=即将在您的电脑上安装 [name/ver]。%n%nGlance（瞬译）是一款瑞士极简风格的 Windows 实时大模型翻译工具，支持悬停即译、划选即译与截图 OCR。

WizardLicense=许可协议
LicenseLabel=请仔细阅读以下重要信息后再继续。
LicenseLabel3=请阅读以下开源许可协议。您必须接受此协议的条款才能继续安装。
LicenseAccepted=我同意此协议(&A)
LicenseNotAccepted=我不同意此协议(&D)

WizardSelectDir=选择目标位置
SelectDirDesc=您想将 [name] 安装在何处？
SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹中。
SelectDirBrowseLabel=点击「下一步」继续。如需更改目录，请点击「浏览」。
DiskSpaceGBLabel=至少需要 [gb] GB 可用磁盘空间。
DiskSpaceMBLabel=至少需要 [mb] MB 可用磁盘空间。
DirExistsTitle=文件夹已存在
DirExists=文件夹：%n%n%1%n%n已存在。仍要安装到此文件夹中吗？

WizardSelectTasks=选择附加任务
SelectTasksDesc=安装期间需要执行哪些附加任务？
SelectTasksLabel2=请选择在安装 [name] 时希望执行的附加任务，然后点击「下一步」。

WizardSelectProgramGroup=选择开始菜单文件夹
SelectStartMenuFolderDesc=安装程序应在哪里创建程序快捷方式？
SelectStartMenuFolderLabel3=安装程序将在以下「开始」菜单文件夹中创建快捷方式。
SelectStartMenuFolderBrowseLabel=点击「下一步」继续。如需更改文件夹，请点击「浏览」。
NoProgramGroupCheck2=不创建「开始」菜单文件夹(&D)

WizardReady=准备安装
ReadyLabel1=安装程序已准备好在您的电脑上安装 [name]。
ReadyLabel2a=点击「安装」开始安装，或点击「上一步」查看和修改设置。
ReadyLabel2b=点击「安装」开始安装。
ReadyMemoDir=目标位置：
ReadyMemoGroup=开始菜单文件夹：
ReadyMemoTasks=附加任务：

WizardPreparing=正在准备安装
PreparingDesc=安装程序正在准备将 [name] 安装到您的电脑上。
ApplicationsFound=以下程序正在使用安装程序需要更新的文件，建议允许安装程序自动关闭它们。
ApplicationsFound2=以下程序正在使用安装程序需要更新的文件，建议允许安装程序自动关闭它们。安装完成后将尝试重新启动。
CloseApplications=自动关闭应用程序(&A)
DontCloseApplications=不关闭应用程序(&D)

WizardInstalling=正在安装
InstallingLabel=正在将 [name] 安装到您的电脑上，请稍候...

FinishedHeadingLabel=[name] 安装完成
FinishedLabelNoIcons=安装程序已完成 [name] 的安装。
FinishedLabel=安装程序已在您的电脑上完成 [name] 的安装。您可以通过桌面或开始菜单快捷方式随时启动。
ClickFinish=点击「完成」退出安装向导。
RunEntryExec=立即启动 %1

StatusClosingApplications=正在关闭运行中的程序...
StatusCreateDirs=正在创建目录...
StatusExtractFiles=正在释放文件...
StatusCreateIcons=正在创建快捷方式...
StatusCreateRegistryEntries=正在写入系统注册表...
StatusSavingUninstall=正在保存卸载信息...
StatusRunProgram=正在完成安装...
StatusRollback=正在回滚更改...

ConfirmUninstall=确定要彻底卸载 %1 及其所有组件吗？
UninstallStatusLabel=正在从您的电脑中移除 %1，请稍候...
UninstalledAll=已成功从您的电脑中移除 %1。
UninstalledMost=%1 卸载完成。%n%n部分用户配置或文件可能需要手动清理。
WizardUninstalling=正在卸载
StatusUninstalling=正在卸载 %1...

[CustomMessages]
NameAndVersion=%1 版本 %2
AdditionalIcons=快捷方式与启动项：
CreateDesktopIcon=创建桌面快捷方式(&D)
AutoStartTask=开机自动启动 Glance（静默驻留系统托盘）(&S)
UninstallProgram=卸载 %1
LaunchProgram=立即启动 %1
RemoveUserConfigPrompt=是否同时删除您在 %APPDATA%\Glance 中保存的 API 配置与个人偏好？%n%n（若计划稍后重新安装或升级，建议选择「否」以保留您的 API 配置。）
