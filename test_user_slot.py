from http.client import HTTPConnection
from http.server import HTTPServer
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from gateway import PROJECTS_LOGOUT_LINK, render_nginx, USER_MANAGEMENT_LINK
from user_slot_plan import patch as patch_slot
from user_web import Handler, PATH, TOKEN


class UserSlotTests(unittest.TestCase):
    def test_patch_preserves_other_links_and_is_repeatable(self):
        site = render_nginx("example.test", "", local_issuer=True)
        portal = "<ul><li>Existing app</li></ul>"
        result = patch_slot(site, portal)
        self.assertEqual(patch_slot(*result), result)
        self.assertEqual(result[0], site)
        self.assertIn("<ul>" + USER_MANAGEMENT_LINK + "<li>Existing app", result[1])

    def test_only_owner_can_submit_same_origin_form(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.operator = "owner@example.test"
        server.domain = server.allowed = "example.test"
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def post(user, origin, name="new@example.test"):
            conn = HTTPConnection(*server.server_address, timeout=4)
            try:
                conn.request("POST", PATH, urlencode({"csrf": TOKEN, "email": name,
                                                     "password": "1234", "verified": "yes"}),
                             {"Origin": origin, "X-30NA-Owner-Email": user,
                              "Content-Type": "application/x-www-form-urlencoded"})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()

        with patch("user_web.read_settings", return_value={}), patch("user_web.create_user") as create:
            self.assertEqual(post("other@example.test", "https://example.test")[0], 403)
            self.assertEqual(post("owner@example.test", "https://other.example")[0], 403)
            create.assert_not_called()
            code, body = post("owner@example.test", "https://example.test", "new")
            self.assertEqual(code, 201)
            self.assertNotIn(b"1234", body)
            create.assert_called_once_with("example.test", {}, "new@example.test", "1234")

    def test_legacy_dashboard_upgrade_keeps_other_routes(self):
        from gateway import AUTH_PROXY, HPR_ROUTES, LEGACY_AUTH_PROXY, LEGACY_MT5_BINDING, MT5_BINDING, MT5_ROUTES

        original = render_nginx("example.test", HPR_ROUTES + MT5_ROUTES, local_issuer=True)
        old_site = original.replace(AUTH_PROXY, LEGACY_AUTH_PROXY).replace(MT5_BINDING, LEGACY_MT5_BINDING)
        from gateway import LOGOUT_ROUTE
        old_site = old_site.replace(LOGOUT_ROUTE, "")
        old_site = old_site.replace("        proxy_set_header X-30NA-Route $request_uri;\n", "")
        portal = "<ul>" + USER_MANAGEMENT_LINK + "<li>Existing app</li></ul>"
        updated_portal = PROJECTS_LOGOUT_LINK + portal
        self.assertEqual(patch_slot(old_site, portal), (original, updated_portal))

    def test_existing_users_fill_all_management_selectors(self):
        from user_web import account_email, management_forms, project_form

        email = account_email("user001", "example.test")
        self.assertEqual(email, "user001@example.test")
        self.assertEqual(account_email("USER001@example.test", "example.test"), email)
        with self.assertRaises(ValueError):
            account_email("other@else.test", "example.test")
        option = f'<option value="{email}">{email}</option>'
        with patch("user_web.projects", return_value={"linux-mt5": "Linux-MT5"}):
            body = management_forms(option) + project_form(option)
        self.assertEqual(body.count('<select name="email" required>'), 3)
        self.assertEqual(body.count(option), 3)
