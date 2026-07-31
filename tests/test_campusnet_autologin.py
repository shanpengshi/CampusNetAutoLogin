import sys
import unittest
import uuid
import winreg
from pathlib import Path
from unittest.mock import patch


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import campusnet_autologin as app  # noqa: E402


class PreferenceDefaultsTests(unittest.TestCase):
    def test_first_run_defaults_disable_autostart_and_tray_close(self):
        config = app.default_config()
        self.assertEqual(config["close_action"], "exit")
        self.assertFalse(config["preferences_prompted"])

    def test_legacy_config_is_marked_for_first_preferences_prompt(self):
        legacy = b'{"username":"test","password":"secret","close_action":"tray"}'
        with (
            patch.object(app, "CONFIG_PATH") as config_path,
            patch.object(app, "unprotect", return_value=legacy),
        ):
            config_path.exists.return_value = True
            config_path.read_bytes.return_value = b"encrypted"
            config = app.load_config()
        self.assertFalse(config["preferences_prompted"])


class AutostartRegistryTests(unittest.TestCase):
    def setUp(self):
        unique = uuid.uuid4().hex
        self.base_key = rf"Software\CampusNetAutoLoginTests\{unique}"
        self.run_key = self.base_key + r"\Run"
        self.approval_key = self.base_key + r"\StartupApproved"
        self.expected_executable = Path(r"C:\Test Apps\CampusNetAutoLogin.exe")
        self.patchers = (
            patch.object(app, "RUN_KEY", self.run_key),
            patch.object(app, "STARTUP_APPROVED_RUN_KEY", self.approval_key),
            patch.object(
                app, "executable_path", return_value=self.expected_executable
            ),
        )
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()
        for key_path in (self.run_key, self.approval_key, self.base_key):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
            except FileNotFoundError:
                pass
        try:
            winreg.DeleteKey(
                winreg.HKEY_CURRENT_USER, r"Software\CampusNetAutoLoginTests"
            )
        except OSError:
            pass

    def test_enabling_clears_windows_disabled_approval_without_admin(self):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.run_key) as key:
            winreg.SetValueEx(
                key,
                app.APP_NAME,
                0,
                winreg.REG_SZ,
                f'"{self.expected_executable}" --background',
            )
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.approval_key) as key:
            winreg.SetValueEx(
                key,
                app.APP_NAME,
                0,
                winreg.REG_BINARY,
                b"\x03\x00\x00\x00" + (b"\x00" * 8),
            )

        self.assertFalse(app.is_autostart_enabled())
        app.set_autostart(True)

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.run_key) as key:
            value, _ = winreg.QueryValueEx(key, app.APP_NAME)
        self.assertEqual(
            value, f'"{self.expected_executable}" --background'
        )
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, self.approval_key
        ) as key:
            with self.assertRaises(FileNotFoundError):
                winreg.QueryValueEx(key, app.APP_NAME)
        self.assertTrue(app.is_autostart_enabled())

    def test_disabling_removes_run_and_stale_approval_values(self):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.run_key) as key:
            winreg.SetValueEx(key, app.APP_NAME, 0, winreg.REG_SZ, "old")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.approval_key) as key:
            winreg.SetValueEx(
                key, app.APP_NAME, 0, winreg.REG_BINARY, b"\x03\x00\x00\x00"
            )

        app.set_autostart(False)

        for key_path in (self.run_key, self.approval_key):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                with self.assertRaises(FileNotFoundError):
                    winreg.QueryValueEx(key, app.APP_NAME)


class NetworkCycleTests(unittest.TestCase):
    def setUp(self):
        self.config = {"username": "test-user", "password": "test-password"}

    def test_missing_credentials_waits_for_normal_interval(self):
        with (
            patch.object(app, "query_status") as status,
            patch.object(app, "internet_is_online") as internet,
            patch.object(app, "login") as login,
        ):
            delay = app.run_network_cycle({"username": "", "password": ""})
        self.assertEqual(delay, app.CHECK_INTERVAL_SECONDS)
        status.assert_not_called()
        internet.assert_not_called()
        login.assert_not_called()

    def test_startup_forces_login_even_when_connection_would_be_online(self):
        with (
            patch.object(app, "login", return_value={"result": 1}) as login,
            patch.object(
                app,
                "query_status",
                return_value={"result": 1, "uid": "test-user"},
            ),
            patch.object(app, "internet_is_online", return_value=True),
        ):
            delay = app.run_network_cycle(
                self.config,
                wait_after_login=lambda _seconds: False,
                force_login=True,
            )
        self.assertEqual(delay, app.CHECK_INTERVAL_SECONDS)
        login.assert_called_once_with("test-user", "test-password")

    def test_periodic_online_status_and_public_access_skip_login(self):
        with (
            patch.object(
                app,
                "query_status",
                return_value={"result": 1, "uid": "test-user"},
            ) as status,
            patch.object(app, "internet_is_online", return_value=True) as internet,
            patch.object(app, "login") as login,
        ):
            delay = app.run_network_cycle(self.config)
        self.assertEqual(delay, app.CHECK_INTERVAL_SECONDS)
        status.assert_called_once()
        internet.assert_called_once()
        login.assert_not_called()

    def test_offline_portal_status_triggers_login_even_if_probe_is_reachable(self):
        with (
            patch.object(app, "login", return_value={"result": 1}) as login,
            patch.object(
                app,
                "query_status",
                side_effect=[
                    {"result": 0},
                    {"result": 1, "uid": "test-user"},
                ],
            ),
            patch.object(app, "internet_is_online", return_value=True),
        ):
            delay = app.run_network_cycle(
                self.config, wait_after_login=lambda _seconds: False
            )
        self.assertEqual(delay, app.CHECK_INTERVAL_SECONDS)
        login.assert_called_once_with("test-user", "test-password")

    def test_authenticated_but_public_offline_reauthenticates(self):
        with (
            patch.object(app, "login", return_value={"result": 1}) as login,
            patch.object(
                app,
                "query_status",
                side_effect=[
                    {"result": 1, "uid": "test-user"},
                    {"result": 1, "uid": "test-user"},
                ],
            ),
            patch.object(app, "internet_is_online", side_effect=[False, True]),
        ):
            delay = app.run_network_cycle(
                self.config, wait_after_login=lambda _seconds: False
            )
        self.assertEqual(delay, app.CHECK_INTERVAL_SECONDS)
        login.assert_called_once()

    def test_login_rejection_and_offline_status_use_retry_interval(self):
        with (
            patch.object(
                app,
                "query_status",
                side_effect=[{"result": 0}, {"result": 0}],
            ),
            patch.object(
                app,
                "login",
                return_value={"result": 0, "msg": "rejected"},
            ),
            patch.object(app, "internet_is_online") as internet,
        ):
            delay = app.run_network_cycle(self.config)
        self.assertEqual(delay, app.RETRY_DELAY_SECONDS)
        internet.assert_not_called()

    def test_success_response_without_authentication_uses_retry_interval(self):
        with (
            patch.object(app, "login", return_value={"result": "ok"}),
            patch.object(app, "query_status", return_value={"result": 0}),
            patch.object(app, "internet_is_online") as internet,
        ):
            delay = app.run_network_cycle(
                self.config,
                wait_after_login=lambda _seconds: False,
                force_login=True,
            )
        self.assertEqual(delay, app.RETRY_DELAY_SECONDS)
        internet.assert_not_called()

    def test_stop_during_post_login_wait_ends_worker_cycle(self):
        with (
            patch.object(app, "login", return_value={"result": 1}),
            patch.object(app, "query_status") as status,
        ):
            delay = app.run_network_cycle(
                self.config,
                wait_after_login=lambda _seconds: True,
                force_login=True,
            )
        self.assertIsNone(delay)
        status.assert_not_called()


class TrayCommandTests(unittest.TestCase):
    def test_exit_command_signals_worker_stop_event(self):
        stop_event = app.kernel32.CreateEventW(None, True, False, None)
        self.assertTrue(stop_event)
        try:
            tray = app.NativeTray(stop_event)
            tray._handle_command(tray.ID_EXIT)
            self.assertEqual(app.kernel32.WaitForSingleObject(stop_event, 0), 0)
        finally:
            app.kernel32.CloseHandle(stop_event)

    def test_context_menu_event_is_supported(self):
        self.assertEqual(app.NativeTray.WM_CONTEXTMENU, 0x007B)


class ParserTests(unittest.TestCase):
    def test_jsonp_parser(self):
        self.assertEqual(
            app.parse_jsonp('dr123({"result":1,"uid":"test"})'),
            {"result": 1, "uid": "test"},
        )

    def test_jsonp_parser_rejects_html(self):
        with self.assertRaises(ValueError):
            app.parse_jsonp("<html>login page</html>")


if __name__ == "__main__":
    unittest.main()
