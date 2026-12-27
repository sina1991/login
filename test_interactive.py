import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock
from http.server import HTTPServer
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlencode

import bootstrap
import interactive
import user_web
import user_admin


class InteractiveTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.enterContext(patch.object(user_web, "STATE", self.directory))
        self.enterContext(patch("interactive.dashboard_installed", return_value=False))
        self.enterContext(patch("sys.stdout", new=io.StringIO()))

    def test_owner_created_without_persisting_linux_password(self):
        private = self.directory / "config"
        bootstrap.provision(private, "x.example", "mt5-linux@x.example", interactive=True)
        self.assertFalse((private / "initial-account").exists())
        self.assertEqual(json.loads((private / "30na-realm.json").read_text())["users"], [])
        with patch("user_admin.access_token", return_value="test"), patch("user_admin.post", return_value=(201,b"")) as post:
            user_admin.create_user("x.example", {}, "mt5-linux@x.example", "fixture", username=interactive.USER)
        data = json.loads(post.call_args.args[2])
        self.assertEqual(data["username"], "mt5-linux")
        self.assertTrue(data["credentials"][0]["temporary"])
        self.assertEqual(data["requiredActions"], ["UPDATE_PASSWORD"])

    def test_dashboard_blocked_until_verified(self):
        with patch("builtins.input", side_effect=["2", ""]), patch("interactive.runtime_ready", return_value=False), patch("subprocess.run") as run:
            interactive.menu()
            run.assert_not_called()

    def test_all_orders_projects_and_stops_on_failure(self):
        with patch("builtins.input", side_effect=["a", ""]), patch("interactive.runtime_ready", side_effect=[False, True, True]), patch("interactive.install_runtime") as runtime, patch("subprocess.run") as run:
            interactive.menu()
            runtime.assert_called_once()
            run.assert_called_once_with([interactive.SLOTS, "mt5dashboard"], check=True)
        with patch("builtins.input", return_value="a"), patch("interactive.runtime_ready", return_value=False), patch("interactive.install_runtime", side_effect=subprocess.CalledProcessError(1, "fresh")), patch("subprocess.run") as run:
            with self.assertRaises(subprocess.CalledProcessError):
                interactive.menu()
            run.assert_not_called()

    def test_owner_proof_requires_current_browser_challenge(self):
        server = HTTPServer(("127.0.0.1", 0), user_web.Handler)
        server.operator = "mt5-linux@x.example"
        server.domain = server.allowed = "x.example"
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        (self.directory / "pending").write_text("current")
        for email, challenge, expected in (("other@x.example", "current", 403),
                                           (server.operator, "old", 403),
                                           (server.operator, "current", 200)):
            client = HTTPConnection(*server.server_address, timeout=3)
            client.request("POST", user_web.PATH, urlencode({"csrf": user_web.TOKEN, "approve": challenge}),
                           {"Origin":"https://x.example", "X-30NA-Owner-Email":email,
                            "X-30NA-User-Subject":"real-subject",
                            "Content-Type":"application/x-www-form-urlencoded"})
            response = client.getresponse()
            self.assertEqual(response.status, expected)
            response.read()
            client.close()
            self.assertEqual((self.directory / "approval").exists(), expected == 200)
        self.assertEqual((self.directory / "approval").read_text(), "current real-subject")

    def test_same_session_disable_and_demotion(self):
        email = "guest@x.example"
        record = {"id":"abc", "enabled":True, "emailVerified":True}
        response = Mock(status=202)
        response.getheader.side_effect = lambda key: email if key.endswith("Email") else "subject"
        handler = Mock()
        handler.headers = {"Cookie":"same-session", "X-30NA-Owner-Email":email}
        handler.server.operator = "owner@x.example"
        handler.path = user_web.PATH
        with patch("user_web.lookup", return_value=record), patch("user_web.manage"), patch("http.client.HTTPConnection") as proxy:
            proxy.return_value.getresponse.return_value = response
            user_web.change_account("x.example", email, "admin", "")
            self.assertTrue(user_web.Handler.authorized(handler))
            user_web.change_account("x.example", email, "member", "")
            self.assertFalse(user_web.Handler.authorized(handler))
            for action, expected in (("disable", 403), ("enable", 202)):
                user_web.change_account("x.example", email, action, "")
                user_web.Handler.session_check(handler)
                handler.send_response.assert_called_with(expected)

    def test_setup_one_password_and_browser_resume(self):
        private = self.directory / "private"
        owner = self.directory / "owner"
        marker = self.directory / "marker"
        with patch.multiple(interactive, PRIVATE=private, OWNER=owner, STATE=self.directory,
                            MARKER=marker, FRESH=self.directory / "fresh"):
            def gateway(domain, email):
                bootstrap.provision(private, domain, email, interactive=True)

            def confirm(_):
                challenge = (self.directory / "pending").read_text().strip()
                (self.directory / "approval").write_text(challenge + " browser-id")

            settings = {"domain": "x.example", "operator": "mt5-linux@x.example"}
            with patch("interactive.linux_account") as linux, patch("interactive.gateway", side_effect=gateway), \
                    patch("interactive.read_settings", return_value=settings), patch("interactive.create_user") as create, \
                    patch("builtins.input", side_effect=AssertionError("No username or domain prompt")), \
                    patch("getpass.getpass", return_value="fixture-secret") as prompt, patch("time.sleep", side_effect=confirm):
                interactive.setup("x.example")
                interactive.setup("x.example")
                prompt.assert_called_once()
                linux.assert_called_once_with("fixture-secret")
                create.assert_called_once_with("x.example", settings, "mt5-linux@x.example",
                                               "fixture-secret", username="mt5-linux")
                self.assertEqual(marker.read_text().strip(), "mt5-linux")
                self.assertEqual(owner.read_text().strip(), "MT5_LOGIN_SUBJECT=browser-id")
                self.assertNotIn("fixture-secret", self._output_text())

    def _output_text(self):
        import sys
        return sys.stdout.getvalue()

    def test_project_revocation_rechecks_same_cookie(self):
        handler = Mock()
        handler.headers = {"Cookie": "same-session", "X-30NA-Route": "/hpr/api/status"}
        response = Mock(status=202)
        email = "guest@x.example"
        response.getheader.side_effect = lambda key: email if key.endswith("Email") else "subject"
        with patch("user_web.lookup", return_value={"id": "abc"}), patch("user_web.projects", return_value={"hpr":"HPR"}), \
                patch("http.client.HTTPConnection") as proxy:
            proxy.return_value.getresponse.return_value = response
            for action, expected in (("deny", 403), ("allow", 202)):
                user_web.change_account("x.example", email, action, "", "hpr")
                user_web.Handler.session_check(handler)
                handler.send_response.assert_called_with(expected)

    def test_dashboard_access_grant_and_revocation_in_existing_session(self):
        handler = Mock()
        handler.headers = {"Cookie": "same-session", "X-30NA-Route": "/linux-mt5/api/status"}
        handler.server.operator = "owner@x.example"
        email = "guest@x.example"
        response = Mock(status=202)
        response.getheader.side_effect = lambda key: email if key.endswith("Email") else "guest-subject"
        with patch("user_web.projects", return_value={"linux-mt5": "Dashboard", "hpr": "HPR"}), \
                patch("user_web.read_settings", return_value={"MT5_LOGIN_SUBJECT": "private-binding"}), \
                patch("user_web.lookup", return_value={"id": "abc", "enabled": True, "emailVerified": True}), \
                patch("http.client.HTTPConnection") as proxy:
            proxy.return_value.getresponse.return_value = response
            user_web.Handler.session_check(handler)
            handler.send_response.assert_called_with(403)
            user_web.change_account("x.example", email, "full", "")
            user_web.Handler.session_check(handler)
            handler.send_response.assert_called_with(202)
            handler.send_header.assert_any_call("X-30NA-Dashboard-Binding", "private-binding")
            handler.send_header.assert_any_call("X-Auth-Request-User", "guest-subject")
            user_web.change_account("x.example", email, "limited", "")
            self.assertFalse(user_web.project_allowed(email, handler.server.operator, "hpr"))
            user_web.Handler.session_check(handler)
            handler.send_response.assert_called_with(403)
            user_web.change_account("x.example", email, "allow", "", "linux-mt5")
            user_web.Handler.session_check(handler)
            handler.send_response.assert_called_with(202)
            user_web.change_account("x.example", email, "deny", "", "linux-mt5")
            user_web.Handler.session_check(handler)
            handler.send_response.assert_called_with(403)

    def test_create_general_admin_from_browser(self):
        server = HTTPServer(("127.0.0.1", 0), user_web.Handler)
        server.operator = "owner@x.example"
        server.domain = server.allowed = "x.example"
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        delegated = "delegated@x.example"
        with patch("user_web.read_settings", return_value={}), patch("user_web.create_user"):
            client = HTTPConnection(*server.server_address, timeout=3)
            client.request("POST", user_web.PATH, urlencode({
                "csrf": user_web.TOKEN, "role": "admin", "verified": "yes",
                "email": delegated, "password": "test-password"}),
                {"Origin": "https://x.example", "X-30NA-Owner-Email": server.operator,
                 "Content-Type": "application/x-www-form-urlencoded"})
            response = client.getresponse()
            self.assertEqual(response.status, 201)
            self.assertNotIn(b"test-password", response.read())
            client.close()
        client = HTTPConnection(*server.server_address, timeout=3)
        client.request("GET", user_web.PATH, headers={"X-30NA-Owner-Email": delegated})
        response = client.getresponse()
        self.assertEqual(response.status, 200)
        response.read()
        client.close()

    def test_domain_prompt_retries_before_creating_an_account(self):
        with patch("builtins.input", side_effect=["https://x.30na.top/path", "X.30NA.TOP."]) as prompt:
            self.assertEqual(interactive.installation_domain(None), "x.30na.top")
        self.assertEqual(prompt.call_count, 2)
        self.assertEqual(interactive.installation_domain("x.30na.top"), "x.30na.top")
