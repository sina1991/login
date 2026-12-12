from unittest import TestCase

from gateway import render_nginx
from register_eurusd_test import add_link, add_route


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
