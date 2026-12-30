# CampusNetAutoLogin

用于北京科技大学（USTB）校园网的 Windows 自动登录工具。
主要针对有线连接校园网会出现的不定时登录失效问题，保持长期登录。

![CampusNetAutoLogin 图标](assets/campusnet.png)

## 功能

- 启动程序后立即检查并登录校园网。
- 每 30 秒检查校园网认证状态与公网连接，断线后自动重登。
- 直接调用校园网 DrCOM 接口，不启动浏览器，不依赖 Playwright。
- 支持设置账号密码、开机自启、桌面快捷方式及关闭窗口行为。
- 支持系统托盘运行，可从托盘打开设置、日志或彻底退出。
- 账号密码通过 Windows DPAPI 加密，只能由保存配置的 Windows 用户解密。

## 下载与安装

从 [Releases](https://github.com/shanpengshi/CampusNetAutoLogin/releases/latest) 下载：

```text
CampusNetAutoLogin-Setup-2.0.4.exe
```

运行安装程序后可选择安装路径。开机自启和关闭后隐藏到托盘默认均不启用；首次打开设置页面时会弹窗询问是否启用。

## 使用方法

1. 安装并打开“校园网自动登录设置”。
2. 填写自己的校园网账号和密码。
3. 保存设置并点击“立即运行”。
4. 程序将在后台检查网络；如启用托盘模式，图标可能位于任务栏右下角 `^` 隐藏区域。

日志位置：

```text
%LOCALAPPDATA%\CampusNetAutoLogin\campusnet.log
```

加密配置位置：

```text
%LOCALAPPDATA%\CampusNetAutoLogin\config.bin
```

## 隐私与安全

- 仓库和安装包中不包含作者或任何用户的校园网账号、密码。
- 请勿分享自己电脑上的 `config.bin`。
- 密码不会写入日志或源码。

## 工作逻辑

1. 程序启动时立即调用校园网登录接口，并复查认证状态与公网访问。
2. 正常联网时每 30 秒检查一次。
3. 认证离线或公网不可达时立即尝试登录。
4. 登录失败或认证服务器暂不可达时，10 秒后重试。
5. 公网检查使用 Google 204、Microsoft Connect Test 和百度，并拒绝将认证页重定向误判为正常公网。

## 从源码构建

环境要求：Windows、Python 3.13、PyInstaller、Inno Setup。

```powershell
python -m unittest discover -s tests -v
python -m PyInstaller --clean --noconfirm CampusNetAutoLogin.spec
ISCC.exe CampusNetAutoLogin.iss
```

## 适用范围与声明

本项目是面向北京科技大学校园网环境的非官方个人工具。请仅使用自己的合法账号，并遵守学校网络管理规定。校园网接口如发生变化，程序可能需要相应更新。

## 许可证

本项目使用 [MIT License](LICENSE)。你可以使用、复制、修改和分发代码，但需要保留原版权声明和许可证文本。

## 版本

当前版本：`2.0.4`

安装包 SHA-256：

```text
B5542A729354BD01E1AE5D2B658D842755BE510F9805C87BA87AB9966E9FDC31
```
