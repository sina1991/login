import base64
import json
from pathlib import Path
import tempfile
import unittest

from bootstrap import provision
from gateway import render_nginx


class BootstrapTests(unittest.TestCase):
    def test_config_preserves_exact_callback_and_private_state(self):
        with tempfile.TemporaryDirectory() as directory:
            private = Path(directory) / "config"
            provision(private, "x.example.com", "operator@example.com")
            self.assertEqual(private.stat().st_mode & 0o777, 0o700)
            realm = json.loads((private / "30na-realm.json").read_text())
            self.assertFalse(realm["registrationAllowed"])
            self.assertEqual(realm["clients"][0]["redirectUris"],
                             ["https://x.example.com/oauth2/callback"])
            self.assertEqual(realm["clients"][0]["attributes"]["post.logout.redirect.uris"],
                             "https://x.example.com/login/")
            self.assertTrue(realm["users"][0]["credentials"][0]["temporary"])
            proxy = dict(line.split("=", 1) for line in (private / "proxy.env").read_text().splitlines())
            self.assertEqual(len(base64.urlsafe_b64decode(proxy["OAUTH2_PROXY_COOKIE_SECRET"])), 32)
            self.assertEqual(proxy["OAUTH2_PROXY_CLIENT_SECRET"], realm["clients"][0]["secret"])
            with self.assertRaises(FileExistsError):
                provision(private, "x.example.com", "other@example.com")

    def test_local_issuer_exposes_only_required_paths(self):
        config = render_nginx("x.example.com", "", local_issuer=True)
        self.assertIn("location ^~ /id/realms/30na/", config)
        self.assertIn("location ^~ /id/resources/", config)
        self.assertNotIn("/id/admin/", config)
        self.assertNotIn("/id/realms/master/", config)

    def test_identity_provider_inherits_headers_without_dropping_authorization(self):
        config = render_nginx("x.example.com", "", local_issuer=True)
        server_headers = config.split("    location", 1)[0]
        self.assertIn("proxy_set_header X-Forwarded-Proto https;", server_headers)
        self.assertNotIn("proxy_set_header Authorization", server_headers)
        keycloak_route = config.split("location ^~ /id/realms/30na/", 1)[1].split("}", 1)[0]
        self.assertNotIn("proxy_set_header", keycloak_route)
