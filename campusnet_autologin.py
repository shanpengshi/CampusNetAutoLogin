"""Lightweight USTB campus-network auto login for Windows."""

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import winreg
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path


APP_NAME = "CampusNetAutoLogin"
DISPLAY_NAME = "校园网自动登录"
APP_VERSION = "2.0.4"
PORTAL = "http://202.204.48.66"
STATUS_URL = f"{PORTAL}/drcom/chkstatus"
LOGIN_URL = f"{PORTAL}/drcom/login"
CHECK_INTERVAL_SECONDS = 30
RETRY_DELAY_SECONDS = 10
POST_LOGIN_VERIFY_DELAY_SECONDS = 1
INTERNET_CHECKS = (
    ("http://connectivitycheck.gstatic.com/generate_204", 204, None, "connectivitycheck.gstatic.com"),
    ("http://www.msftconnecttest.com/connecttest.txt", 200, b"Microsoft Connect Test", "www.msftconnecttest.com"),
    ("https://www.baidu.com/", 200, None, "www.baidu.com"),
)
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
CONFIG_PATH = APP_DIR / "config.bin"
LOG_PATH = APP_DIR / "campusnet.log"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APPROVED_RUN_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
)
WORKER_MUTEX = r"Local\CampusNetAutoLoginWorkerV2"
STOP_EVENT = r"Local\CampusNetAutoLoginStopV2"
TRAY_READY_EVENT = r"Local\CampusNetAutoLoginTrayReadyV2"
CHECK_NOW_EVENT = r"Local\CampusNetAutoLoginCheckNowV2"

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL
kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
kernel32.ResetEvent.restype = wintypes.BOOL
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.WaitForMultipleObjects.argtypes = [
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
    wintypes.BOOL,
    wintypes.DWORD,
]
kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
kernel32.ReleaseMutex.restype = wintypes.BOOL
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    ctypes.c_void_p,
]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [
    wintypes.HINSTANCE,
    wintypes.LPCWSTR,
    wintypes.UINT,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [
    wintypes.HMENU,
    wintypes.UINT,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    ctypes.c_void_p,
]
user32.TrackPopupMenu.restype = wintypes.UINT
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.RegisterClassW.restype = wintypes.ATOM
user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.c_void_p]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data)
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), buf


def protect(data: bytes) -> bytes:
    source, source_buf = _blob(data)
    result = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(source), DISPLAY_NAME, None, None, None, 0, ctypes.byref(result)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(result.pbData)


def unprotect(data: bytes) -> bytes:
    source, source_buf = _blob(data)
    result = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(result.pbData)


def default_config() -> dict:
    return {
        "username": "",
        "password": "",
        "close_action": "exit",
        "window_geometry": "680x560",
        "preferences_prompted": False,
    }


def save_config(
    username: str,
    password: str,
    close_action: str = "exit",
    window_geometry: str = "680x560",
    preferences_prompted: bool = False,
) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "username": username.strip(),
        "password": password,
        "close_action": close_action,
        "window_geometry": window_geometry,
        "preferences_prompted": bool(preferences_prompted),
    }
    CONFIG_PATH.write_bytes(protect(json.dumps(data, ensure_ascii=False).encode("utf-8")))


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return default_config()
    try:
        data = json.loads(unprotect(CONFIG_PATH.read_bytes()).decode("utf-8"))
        result = default_config()
        result.update({key: data[key] for key in result if key in data})
        return result
    except Exception:
        logging.exception("无法读取加密配置")
        return default_config()


def executable_path() -> Path:
    return Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()


def bundled_icon_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "campusnet.ico"


def child_environment() -> dict:
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def command_for(*arguments: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [str(executable_path()), *arguments]
    return [sys.executable, str(Path(__file__).resolve()), *arguments]


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
        if str(executable_path()).casefold() not in str(value).casefold():
            return False
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, STARTUP_APPROVED_RUN_KEY
            ) as key:
                approval, _ = winreg.QueryValueEx(key, APP_NAME)
            if isinstance(approval, bytes) and approval[:4] == b"\x03\x00\x00\x00":
                return False
        except FileNotFoundError:
            pass
        return True
    except OSError:
        return False


def _delete_user_registry_value(key_path: str, value_name: str) -> None:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, value_name)
    except FileNotFoundError:
        pass


def set_autostart(enabled: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{executable_path()}" --background')
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
    # Task Manager records disabled startup items separately. Merely rewriting
    # the Run value does not re-enable an entry whose approval byte starts with
    # 03, so remove that per-user decision whenever this setting is changed.
    _delete_user_registry_value(STARTUP_APPROVED_RUN_KEY, APP_NAME)


def desktop_shortcut_path() -> Path:
    path = ctypes.create_unicode_buffer(260)
    if shell32.SHGetFolderPathW(None, 0x10, None, 0, path) == 0:
        return Path(path.value) / f"{DISPLAY_NAME}.lnk"
    return Path.home() / "Desktop" / f"{DISPLAY_NAME}.lnk"


def set_desktop_shortcut(enabled: bool) -> None:
    shortcut = desktop_shortcut_path()
    if not enabled:
        shortcut.unlink(missing_ok=True)
        return
    shortcut.parent.mkdir(parents=True, exist_ok=True)
    target = str(executable_path()).replace("'", "''")
    link = str(shortcut).replace("'", "''")
    workdir = str(executable_path().parent).replace("'", "''")
    ps = (
        "$w=New-Object -ComObject WScript.Shell;"
        f"$s=$w.CreateShortcut('{link}');$s.TargetPath='{target}';"
        f"$s.Arguments='--configure';$s.WorkingDirectory='{workdir}';"
        f"$s.Description='{DISPLAY_NAME}设置';$s.IconLocation='{target},0';$s.Save()"
    )
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode:
        raise RuntimeError(completed.stderr.decode("utf-8", errors="replace"))


def setup_logging() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_PATH, maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def _direct_opener() -> urllib.request.OpenerDirector:
    # Campus portal is an intranet address. Never inherit the Windows proxy here.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def parse_jsonp(text: str) -> dict:
    match = re.search(r"^[^(]*\((\{.*\})\)\s*;?\s*$", text.strip(), re.DOTALL)
    if not match:
        raise ValueError("校园网接口返回了无法识别的数据")
    return json.loads(match.group(1))


def portal_request(url: str, parameters: dict, timeout: float = 8.0) -> dict:
    # DrCOM rejects unusually long JSONP callback names with HTTP 400.
    callback = f"dr{int(time.time() * 1000) % 10_000_000}"
    # Reproduce the portal's formatter exactly; this legacy server is order-sensitive.
    data = [("callback", callback), *parameters.items(), ("jsVersion", "4.1")]
    data.extend([("v", str(int(time.time() * 1000) % 10_000 + 500)), ("lang", "zh")])
    request_url = f"{url}?{urllib.parse.urlencode(data)}"
    request = urllib.request.Request(request_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    with _direct_opener().open(request, timeout=timeout) as response:
        return parse_jsonp(response.read().decode("utf-8", errors="replace"))


def query_status() -> dict:
    return portal_request(STATUS_URL, {})


def internet_is_online(timeout: float = 3.0) -> bool:
    """Check real Internet access without accepting a captive-portal redirect."""
    opener = _direct_opener()
    for url, expected_status, expected_body, expected_host in INTERNET_CHECKS:
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with opener.open(request, timeout=timeout) as response:
                body = response.read(128)
                final_host = (urllib.parse.urlsplit(response.geturl()).hostname or "").casefold()
                if (
                    final_host == expected_host
                    and response.status == expected_status
                    and (
                    expected_body is None or body.strip() == expected_body
                    )
                ):
                    return True
        except (OSError, urllib.error.URLError):
            continue
    return False


def portal_status_is_online(status: dict) -> bool:
    return status.get("result") in (1, "1", "ok") and bool(status.get("uid"))


def login(username: str, password: str) -> dict:
    return portal_request(
        LOGIN_URL,
        {
            "DDDDD": username,
            "upass": password,
            "0MKKey": "123456",
            "R1": "0",
            "R2": "",
            "R3": "0",
            "R6": "0",
            "para": "00",
            "v6ip": "",
            "terminal_type": "1",
            "lang": "zh-cn",
        },
    )


def result_message(result: dict) -> str:
    return str(result.get("msg") or result.get("message") or result.get("ret_code") or "未知结果")


def worker_is_running() -> bool:
    handle = kernel32.OpenMutexW(0x00100000, False, WORKER_MUTEX)
    if not handle:
        return False
    kernel32.CloseHandle(handle)
    return True


def tray_is_ready() -> bool:
    handle = kernel32.OpenEventW(0x00100000, False, TRAY_READY_EVENT)
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0
    finally:
        kernel32.CloseHandle(handle)


def start_worker() -> None:
    if worker_is_running():
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        command_for("--background"), cwd=str(executable_path().parent), env=child_environment(),
        creationflags=flags, close_fds=True,
    )


def ensure_worker_running(timeout: float = 5.0) -> bool:
    if worker_is_running() and tray_is_ready():
        request_immediate_check()
        return True
    if not worker_is_running():
        start_worker()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if worker_is_running() and tray_is_ready():
            return True
        time.sleep(0.1)
    return False


def request_immediate_check() -> bool:
    handle = kernel32.OpenEventW(0x0002, False, CHECK_NOW_EVENT)
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(handle))
    finally:
        kernel32.CloseHandle(handle)


def stop_worker() -> bool:
    handle = kernel32.OpenEventW(0x0002, False, STOP_EVENT)
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(handle))
    finally:
        kernel32.CloseHandle(handle)


def launch_settings() -> None:
    subprocess.Popen(
        command_for("--configure"), cwd=str(executable_path().parent), env=child_environment(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=True,
    )


class NativeTray:
    """Small Shell_NotifyIcon wrapper; avoids Pillow/pystray and their runtime cost."""

    WM_TRAY = 0x8000 + 20
    WM_COMMAND = 0x0111
    WM_CLOSE = 0x0010
    WM_DESTROY = 0x0002
    WM_CONTEXTMENU = 0x007B
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205
    NIN_SELECT = 0x0400
    NIN_KEYSELECT = 0x0401
    NIM_ADD = 0
    NIM_MODIFY = 1
    NIM_DELETE = 2
    NIM_SETVERSION = 4
    NIF_MESSAGE = 1
    NIF_ICON = 2
    NIF_TIP = 4
    NIF_INFO = 0x10
    NOTIFYICON_VERSION_4 = 4
    NIIF_INFO = 1
    ID_SETTINGS = 1001
    ID_LOG = 1002
    ID_EXIT = 1003

    class WNDCLASS(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
            ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
        ]

    class NOTIFYICONDATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256), ("uTimeoutOrVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
        ]

    def __init__(self, stop_handle):
        self.stop_handle = stop_handle
        self.thread = None
        self.hwnd = None
        self._wndproc = None
        self._nid = None
        self._icon_handle = None
        self.ready = threading.Event()
        self.added = False
        self._taskbar_created = 0

    def start(self):
        self.thread = threading.Thread(target=self._run_guarded, name="tray", daemon=True)
        self.thread.start()

    def _run_guarded(self):
        try:
            self._run()
        except Exception:
            logging.exception("系统托盘线程异常退出")
            self.ready.set()

    def _run(self):
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        def wndproc(hwnd, message, wparam, lparam):
            if self._taskbar_created and message == self._taskbar_created:
                if self._add_icon(show_notice=False):
                    logging.info("任务栏重启后已恢复系统托盘图标")
                return 0
            if message == self.WM_TRAY:
                tray_event = int(lparam) & 0xFFFF
                if tray_event in (self.WM_LBUTTONDBLCLK, self.NIN_SELECT, self.NIN_KEYSELECT):
                    launch_settings()
                elif tray_event in (self.WM_RBUTTONUP, self.WM_CONTEXTMENU):
                    self._show_menu(hwnd)
                return 0
            if message == self.WM_COMMAND:
                self._handle_command(int(wparam) & 0xFFFF)
                return 0
            if message == self.WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)

        self._wndproc = WNDPROC(wndproc)
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        instance = kernel32.GetModuleHandleW(None)
        class_name = f"{APP_NAME}TrayWindow"
        wc = self.WNDCLASS()
        wc.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p).value
        wc.hInstance = instance
        wc.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, class_name, DISPLAY_NAME, 0, 0, 0, 0, 0, None, None, instance, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        nid = self.NOTIFYICONDATA()
        nid.cbSize = ctypes.sizeof(self.NOTIFYICONDATA)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAY
        icon_file = str(bundled_icon_path())
        self._icon_handle = user32.LoadImageW(None, icon_file, 1, 0, 0, 0x0010 | 0x0040)
        nid.hIcon = self._icon_handle or user32.LoadIconW(None, 32516)
        nid.szTip = f"{DISPLAY_NAME} {APP_VERSION}"
        self._nid = nid
        self._add_icon(show_notice=True)
        self.ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        if self.added and not shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid)):
            logging.warning("退出时未能主动删除系统托盘图标")
        if self._icon_handle:
            user32.DestroyIcon(self._icon_handle)

    def _add_icon(self, show_notice: bool) -> bool:
        if not self._nid:
            return False
        self._nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        self.added = bool(shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(self._nid)))
        if not self.added:
            logging.error("无法创建系统托盘图标，Windows 返回错误 %s", ctypes.get_last_error())
            return False
        logging.info("系统托盘图标已创建")
        self._nid.uTimeoutOrVersion = self.NOTIFYICON_VERSION_4
        if not shell32.Shell_NotifyIconW(self.NIM_SETVERSION, ctypes.byref(self._nid)):
            logging.warning("系统托盘图标未能切换到新版消息格式")
        if show_notice:
            self._nid.uFlags = self.NIF_INFO
            self._nid.szInfoTitle = DISPLAY_NAME
            self._nid.szInfo = "后台自动检查已启动。图标位于右下角通知区域，可能收纳在“^”菜单中。"
            self._nid.dwInfoFlags = self.NIIF_INFO
            if not shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(self._nid)):
                logging.warning("系统托盘启动提示未能显示")
        return True

    def _show_menu(self, hwnd):
        menu = user32.CreatePopupMenu()
        if not menu:
            logging.error("无法创建系统托盘右键菜单")
            return
        user32.AppendMenuW(menu, 0, self.ID_SETTINGS, "打开设置")
        user32.AppendMenuW(menu, 0, self.ID_LOG, "打开日志")
        user32.AppendMenuW(menu, 0x0800, 0, None)
        user32.AppendMenuW(menu, 0, self.ID_EXIT, "退出程序")
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(hwnd)
        selected = user32.TrackPopupMenu(
            menu,
            0x0100 | 0x0002,
            point.x,
            point.y,
            0,
            hwnd,
            None,
        )
        user32.DestroyMenu(menu)
        user32.PostMessageW(hwnd, 0, 0, 0)
        if selected:
            self._handle_command(selected)

    def _handle_command(self, item: int) -> None:
        if item == self.ID_SETTINGS:
            launch_settings()
        elif item == self.ID_LOG:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            LOG_PATH.touch(exist_ok=True)
            os.startfile(LOG_PATH)
        elif item == self.ID_EXIT:
            logging.info("收到系统托盘退出命令")
            kernel32.SetEvent(self.stop_handle)

    def close(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, self.WM_CLOSE, 0, 0)


def login_and_verify(config: dict, wait_after_login=None) -> int | None:
    """Authenticate once, then verify both campus status and real Internet access."""
    response = login(config["username"], config["password"])
    login_returned_success = response.get("result") in (1, "1", "ok")
    if login_returned_success:
        if wait_after_login is None:
            time.sleep(POST_LOGIN_VERIFY_DELAY_SECONDS)
        elif wait_after_login(POST_LOGIN_VERIFY_DELAY_SECONDS):
            return None

    verified_status = query_status()
    authenticated = portal_status_is_online(verified_status)
    public_online = internet_is_online() if authenticated else False
    if authenticated and public_online:
        logging.info("登录成功，校园网认证和公网访问均已通过")
        return CHECK_INTERVAL_SECONDS
    if authenticated:
        logging.warning("校园网认证已在线，但公网检测未通过，稍后重试")
        return RETRY_DELAY_SECONDS
    if not login_returned_success:
        logging.error("登录失败：%s", result_message(response))
        return RETRY_DELAY_SECONDS

    logging.error("登录接口返回成功，但校园网认证状态复查仍为离线")
    return RETRY_DELAY_SECONDS


def run_network_cycle(
    config: dict,
    wait_after_login=None,
    force_login: bool = False,
) -> int | None:
    """Run one status-first check/login cycle and return the next delay."""
    if not config.get("username") or not config.get("password"):
        logging.warning("尚未配置账号密码")
        return CHECK_INTERVAL_SECONDS

    if force_login:
        logging.info("程序启动，立即执行校园网登录")
        return login_and_verify(config, wait_after_login)

    status = query_status()
    if not portal_status_is_online(status):
        logging.info("校园网认证状态离线，立即开始登录")
        return login_and_verify(config, wait_after_login)

    if internet_is_online():
        logging.info("校园网认证和公网连接正常")
        return CHECK_INTERVAL_SECONDS

    logging.warning("校园网认证在线但公网不可达，重新执行登录")
    return login_and_verify(config, wait_after_login)


def run_worker() -> int:
    setup_logging()
    ctypes.set_last_error(0)
    mutex = kernel32.CreateMutexW(None, True, WORKER_MUTEX)
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel32.CloseHandle(mutex)
        return 0
    stop_event = kernel32.CreateEventW(None, True, False, STOP_EVENT)
    tray_ready_event = kernel32.CreateEventW(None, True, False, TRAY_READY_EVENT)
    check_now_event = kernel32.CreateEventW(None, False, False, CHECK_NOW_EVENT)
    if not stop_event or not tray_ready_event or not check_now_event:
        if stop_event:
            kernel32.CloseHandle(stop_event)
        if tray_ready_event:
            kernel32.CloseHandle(tray_ready_event)
        if check_now_event:
            kernel32.CloseHandle(check_now_event)
        kernel32.ReleaseMutex(mutex)
        kernel32.CloseHandle(mutex)
        raise ctypes.WinError(ctypes.get_last_error())
    kernel32.ResetEvent(tray_ready_event)
    kernel32.ResetEvent(check_now_event)
    tray = NativeTray(stop_event)
    tray.start()
    if tray.ready.wait(3.0) and tray.added:
        kernel32.SetEvent(tray_ready_event)
    else:
        logging.error("系统托盘初始化失败，后台程序将退出以避免无法找回")
        tray.close()
        if tray.thread:
            tray.thread.join(2.0)
        kernel32.CloseHandle(check_now_event)
        kernel32.CloseHandle(tray_ready_event)
        kernel32.CloseHandle(stop_event)
        kernel32.ReleaseMutex(mutex)
        kernel32.CloseHandle(mutex)
        return 1
    logging.info("%s %s 启动（轻量接口模式）", DISPLAY_NAME, APP_VERSION)
    startup_login_pending = True
    wait_handles = (wintypes.HANDLE * 2)(stop_event, check_now_event)
    try:
        while kernel32.WaitForSingleObject(stop_event, 0) != 0:
            config = load_config()
            try:
                delay = run_network_cycle(
                    config,
                    lambda seconds: kernel32.WaitForSingleObject(
                        stop_event, int(seconds * 1000)
                    ) == 0,
                    force_login=startup_login_pending,
                )
                if config.get("username") and config.get("password"):
                    startup_login_pending = False
                if delay is None:
                    break
            except (OSError, ValueError, urllib.error.URLError) as exc:
                logging.warning("校园网认证服务器暂不可达：%s", exc)
                delay = RETRY_DELAY_SECONDS
            except Exception:
                logging.exception("本轮登录检查失败")
                delay = RETRY_DELAY_SECONDS
            wait_result = kernel32.WaitForMultipleObjects(
                2,
                wait_handles,
                False,
                delay * 1000,
            )
            if wait_result == 0:
                break
    finally:
        logging.info("后台程序退出")
        tray.close()
        if tray.thread:
            tray.thread.join(2.0)
        kernel32.CloseHandle(check_now_event)
        kernel32.CloseHandle(tray_ready_event)
        kernel32.CloseHandle(stop_event)
        kernel32.ReleaseMutex(mutex)
        kernel32.CloseHandle(mutex)
    return 0


def configure() -> int:
    import tkinter as tk
    from tkinter import messagebox

    config = load_config()
    first_preferences_prompt = not bool(config.get("preferences_prompted", False))
    root = tk.Tk()
    root.title(f"{DISPLAY_NAME} - 设置")
    try:
        root.iconbitmap(default=str(bundled_icon_path()))
    except tk.TclError:
        pass
    root.resizable(True, True)
    root.minsize(520, 460)
    try:
        root.geometry(config.get("window_geometry", "680x560"))
    except tk.TclError:
        root.geometry("680x560")

    frame = tk.Frame(root, padx=28, pady=22)
    frame.pack(fill="both", expand=True)
    frame.grid_columnconfigure(1, weight=1)
    frame.grid_columnconfigure(2, weight=1)
    tk.Label(frame, text="校园网自动登录设置", font=("Microsoft YaHei UI", 16, "bold")).grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, 18)
    )
    tk.Label(frame, text="校园网账号").grid(row=1, column=0, sticky="w", pady=6)
    username = tk.Entry(frame, width=38)
    username.grid(row=1, column=1, columnspan=2, sticky="ew", pady=6)
    username.insert(0, config["username"])
    tk.Label(frame, text="校园网密码").grid(row=2, column=0, sticky="w", pady=6)
    password = tk.Entry(frame, width=38, show="●")
    password.grid(row=2, column=1, columnspan=2, sticky="ew", pady=6)
    password.insert(0, config["password"])
    show_password = tk.BooleanVar(value=False)
    tk.Checkbutton(frame, text="显示密码", variable=show_password, command=lambda: password.config(show="" if show_password.get() else "●")).grid(
        row=3, column=1, sticky="w")

    autostart = tk.BooleanVar(
        value=False if first_preferences_prompt else is_autostart_enabled()
    )
    shortcut = tk.BooleanVar(value=desktop_shortcut_path().exists())
    close_action = tk.StringVar(
        value="exit" if first_preferences_prompt else config.get("close_action", "exit")
    )
    tk.Checkbutton(frame, text="登录 Windows 后自动运行", variable=autostart).grid(row=4, column=0, columnspan=3, sticky="w", pady=(14, 2))
    tk.Checkbutton(frame, text="创建桌面设置快捷方式", variable=shortcut).grid(row=5, column=0, columnspan=3, sticky="w", pady=2)
    tk.Label(frame, text="点击窗口 × 时：").grid(row=6, column=0, sticky="w", pady=(12, 2))
    tk.Radiobutton(frame, text="隐藏到系统托盘（右下角通知区域）", variable=close_action, value="tray").grid(row=6, column=1, columnspan=2, sticky="w", pady=(12, 2))
    tk.Radiobutton(frame, text="退出后台程序", variable=close_action, value="exit").grid(row=7, column=1, sticky="w")

    status = tk.StringVar(value="后台状态：正在运行" if worker_is_running() else "后台状态：未运行")
    status_label = tk.Label(frame, textvariable=status, fg="#1267b2")
    status_label.grid(row=8, column=0, columnspan=3, sticky="w", pady=(18, 8))

    def store(show_message=True):
        if not username.get().strip() or not password.get():
            messagebox.showwarning(DISPLAY_NAME, "请填写校园网账号和密码。")
            return False
        try:
            save_config(
                username.get(),
                password.get(),
                close_action.get(),
                root.geometry(),
                preferences_prompted=True,
            )
            set_autostart(autostart.get())
            set_desktop_shortcut(shortcut.get())
            if show_message:
                messagebox.showinfo(DISPLAY_NAME, "设置已保存。")
            return True
        except Exception as exc:
            messagebox.showerror(DISPLAY_NAME, f"保存失败：{exc}")
            return False

    def run_now():
        if store(False):
            if ensure_worker_running():
                status.set("后台状态：正在运行（图标位于右下角通知区域）")
            else:
                status.set("后台状态：启动失败")
                messagebox.showerror(DISPLAY_NAME, "后台程序未能启动，请打开日志查看原因。")

    def stop_now():
        if stop_worker():
            status.set("后台状态：正在停止")
            root.after(800, lambda: status.set("后台状态：未运行" if not worker_is_running() else "后台状态：正在停止"))
        else:
            status.set("后台状态：未运行")

    def open_log():
        APP_DIR.mkdir(parents=True, exist_ok=True)
        LOG_PATH.touch(exist_ok=True)
        os.startfile(LOG_PATH)

    def close_window():
        if not store(False):
            return
        if close_action.get() == "exit":
            stop_worker()
        else:
            status.set("后台状态：正在启动托盘")
            root.update_idletasks()
            if not ensure_worker_running():
                messagebox.showerror(DISPLAY_NAME, "无法启动系统托盘后台程序，窗口将保持打开。")
                return
        root.destroy()

    buttons = tk.Frame(frame)
    buttons.grid(row=9, column=0, columnspan=3, sticky="ew")
    buttons.grid_columnconfigure(0, weight=1)
    buttons.grid_columnconfigure(1, weight=1)
    tk.Button(buttons, text="保存设置", command=store).grid(
        row=0, column=0, sticky="ew", padx=(0, 5), pady=(0, 5)
    )
    tk.Button(buttons, text="立即运行", command=run_now).grid(
        row=0, column=1, sticky="ew", padx=(5, 0), pady=(0, 5)
    )
    tk.Button(buttons, text="停止后台", command=stop_now).grid(
        row=1, column=0, sticky="ew", padx=(0, 5), pady=(5, 0)
    )
    tk.Button(buttons, text="打开日志", command=open_log).grid(
        row=1, column=1, sticky="ew", padx=(5, 0), pady=(5, 0)
    )
    close_button = tk.Button(frame, width=22, command=close_window)
    close_button.grid(row=10, column=0, columnspan=3, pady=(18, 0))

    def update_close_button(*_args):
        close_button.config(text="隐藏到系统托盘" if close_action.get() == "tray" else "退出程序")

    close_action.trace_add("write", update_close_button)
    update_close_button()

    def show_first_preferences():
        if config.get("preferences_prompted", False):
            return

        dialog = tk.Toplevel(root)
        dialog.title("首次使用设置")
        dialog.transient(root)
        dialog.resizable(False, False)
        try:
            dialog.iconbitmap(default=str(bundled_icon_path()))
        except tk.TclError:
            pass

        content = tk.Frame(dialog, padx=24, pady=20)
        content.pack(fill="both", expand=True)
        tk.Label(
            content,
            text="请选择首次使用偏好",
            font=("Microsoft YaHei UI", 13, "bold"),
        ).pack(anchor="w", pady=(0, 10))
        tk.Label(
            content,
            text="以下两项默认不启用，之后仍可在设置窗口中修改。",
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        startup_choice = tk.BooleanVar(value=False)
        tray_choice = tk.BooleanVar(value=False)
        tk.Checkbutton(
            content,
            text="登录 Windows 后自动运行（不需要管理员权限）",
            variable=startup_choice,
        ).pack(anchor="w", pady=4)
        tk.Checkbutton(
            content,
            text="关闭设置窗口时隐藏到系统托盘",
            variable=tray_choice,
        ).pack(anchor="w", pady=4)

        def apply_preferences(keep_defaults=False):
            if keep_defaults:
                startup_choice.set(False)
                tray_choice.set(False)
            autostart.set(startup_choice.get())
            close_action.set("tray" if tray_choice.get() else "exit")
            try:
                set_autostart(autostart.get())
                save_config(
                    username.get(),
                    password.get(),
                    close_action.get(),
                    root.geometry(),
                    preferences_prompted=True,
                )
            except Exception as exc:
                messagebox.showerror(
                    DISPLAY_NAME,
                    f"首次使用设置保存失败：{exc}",
                    parent=dialog,
                )
                return
            config["preferences_prompted"] = True
            dialog.grab_release()
            dialog.destroy()

        buttons = tk.Frame(content)
        buttons.pack(fill="x", pady=(16, 0))
        tk.Button(
            buttons,
            text="保持默认",
            width=14,
            command=lambda: apply_preferences(True),
        ).pack(side="left")
        tk.Button(
            buttons,
            text="确认选择",
            width=14,
            command=apply_preferences,
        ).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", lambda: apply_preferences(True))
        dialog.update_idletasks()
        x = root.winfo_rootx() + max(
            0, (root.winfo_width() - dialog.winfo_reqwidth()) // 2
        )
        y = root.winfo_rooty() + max(
            0, (root.winfo_height() - dialog.winfo_reqheight()) // 2
        )
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        dialog.focus_force()

    root.update_idletasks()
    root.minsize(
        max(520, frame.winfo_reqwidth()),
        max(460, frame.winfo_reqheight()),
    )
    root.protocol("WM_DELETE_WINDOW", close_window)
    username.focus_set()

    def check_on_open():
        if not config.get("preferences_prompted", False):
            root.after(250, check_on_open)
            return
        if username.get().strip() and password.get():
            status.set("后台状态：正在启动并立即检查校园网")
            root.update_idletasks()
            if ensure_worker_running():
                status.set("后台状态：正在运行（已触发立即登录检查）")
            else:
                status.set("后台状态：启动失败")

    if first_preferences_prompt:
        root.after(80, show_first_preferences)
    root.after(180, check_on_open)
    root.mainloop()
    return 0


def self_test(live: bool = False) -> int:
    example = 'cb({"result":1,"uid":"test"})'
    assert parse_jsonp(example)["uid"] == "test"
    assert _direct_opener() is not None
    result = {"version": APP_VERSION, "parser": "ok", "direct_proxy": "ok"}
    if live:
        status = query_status()
        result["portal"] = "online" if status.get("result") in (1, "1", "ok") else "offline"
        result["uid_present"] = bool(status.get("uid"))
        result["internet"] = "online" if internet_is_online() else "offline"
    print(json.dumps(result, ensure_ascii=False))
    return 0


def main() -> int:
    shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    parser = argparse.ArgumentParser()
    parser.add_argument("--configure", action="store_true")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.stop:
        stop_worker()
        return 0
    if args.self_test:
        return self_test(args.live)
    if args.configure:
        return configure()
    config = load_config()
    if not args.background and (not config["username"] or not config["password"]):
        return configure()
    return run_worker()


if __name__ == "__main__":
    raise SystemExit(main())
