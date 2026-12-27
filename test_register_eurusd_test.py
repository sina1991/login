from unittest import TestCase
from unittest.mock import patch

from gateway import render_nginx
from register_eurusd_test import add_link, add_route, check_reloaded_routes


class RegisterEurusdTest(TestCase):
    def test_existing_routes_and_project_markup_are_preserved(self):
        domain = "example.com"
        historical = "    location /hpr-historical-data/ { proxy_pass http://127.0.0.1:8769/; }\n"
        config = render_nginx(domain, historical)
        updated = add_route(config, domain)
        self.assertIn(historical, updated)
        self.assertIn("proxy_pass http://127.0.0.1:8779/;", updated)
        self.assertIn("proxy_set_header X-HPR-User $hpr_account;", updated)
        self.assertEqual(add_route(updated, domain), updated)

        portal = '<ul class="custom"><li><a href="/hpr-historical-data/">History</a></li></ul>'
        url = f"https://{domain}/hpr-eurusd-test/"
        new_portal = add_link(portal, url)
        self.assertIn(portal.removesuffix("</ul>"), new_portal)
        self.assertIn(url, new_portal)
        self.assertEqual(add_link(new_portal, url), new_portal)

    @patch("register_eurusd_test.time.sleep")
    @patch("register_eurusd_test.check_status")
    def test_waits_until_nginx_serves_new_routes(self, status, sleep):
        status.side_effect = [RuntimeError("old worker returned 404"), None, None]
        url = "https://example.com/hpr-eurusd-test/"
        check_reloaded_routes(url, ())
        sleep.assert_called_once_with(0.5)
        status.assert_called_with(url + "paper-chain/result", "401")
