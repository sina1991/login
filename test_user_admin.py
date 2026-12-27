import json
import unittest
from unittest.mock import patch

from user_admin import create_user


class UserAdminTests(unittest.TestCase):
    def test_creates_ordinary_user_with_temporary_password(self):
        admin = {"KC_BOOTSTRAP_ADMIN_USERNAME": "bootstrap-admin",
                 "KC_BOOTSTRAP_ADMIN_PASSWORD": "admin-fixture"}
        with patch("user_admin.post", side_effect=[(200, b'{"access_token":"token"}'), (201, b"")]) as post:
            create_user("example.test", admin, "mt5-linux@example.test", "temporary-fixture")
        self.assertEqual(post.call_args_list[0].args[1], "/id/realms/master/protocol/openid-connect/token")
        _, endpoint, payload, _, token = post.call_args_list[1].args
        user = json.loads(payload)
        self.assertEqual(endpoint, "/id/admin/realms/30na/users")
        self.assertEqual(token, "token")
        self.assertEqual(user["username"], "mt5-linux@example.test")
        self.assertTrue(user["credentials"][0]["temporary"])
        self.assertNotIn("realmRoles", user)

    def test_duplicate_user_is_not_modified(self):
        admin = {"KC_BOOTSTRAP_ADMIN_USERNAME": "admin", "KC_BOOTSTRAP_ADMIN_PASSWORD": "fixture"}
        with patch("user_admin.post", side_effect=[(200, b'{"access_token":"token"}'), (409, b"private")]) as post:
            with self.assertRaisesRegex(ValueError, "already exists"):
                create_user("example.test", admin, "user@example.test", "temporary")
        self.assertEqual(post.call_count, 2)

    def test_listing_walks_keycloak_pages_with_one_token(self):
        from urllib.parse import parse_qs
        from user_admin import list_user_emails

        first = [{"email": f"user{index:02}@example.test"} for index in range(50)]
        second = [{"email": "DISABLED@example.test", "enabled": False}, {"email": "other@else.test"}]
        with patch("user_admin.read_settings", return_value={}), \
                patch("user_admin.access_token", return_value="token") as auth, \
                patch("user_admin.manage", side_effect=[first, second]) as query:
            emails = list_user_emails("example.test", "example.test")
        self.assertEqual(len(emails), 51)
        self.assertIn("disabled@example.test", emails)
        self.assertEqual([parse_qs(call.args[2].removeprefix("?"))["first"][0]
                          for call in query.call_args_list], ["0", "50"])
        auth.assert_called_once()

    def test_upgrade_allows_local_logout_return_without_losing_client_attributes(self):
        from user_admin import configure_logout_return

        client = {"id": "test-client", "clientId": "30na-gateway", "attributes": {
            "pkce.code.challenge.method": "S256", "post.logout.redirect.uris": "https://example.test/other",
        }}
        with patch("user_admin.read_settings", return_value={"domain": "example.test"}), \
                patch("user_admin.access_token", return_value="token"), \
                patch("user_admin.post", side_effect=[
                    (200, json.dumps([client]).encode()), (200, json.dumps(client).encode()), (204, b"")
                ]) as request:
            configure_logout_return()
        update = request.call_args.args
        self.assertEqual(update[1], "/id/admin/realms/30na/clients/test-client")
        self.assertEqual(update[-1], "PUT")
        self.assertEqual(json.loads(update[2])["attributes"], {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": "https://example.test/other##https://example.test/login/",
        })
