from unittest import TestCase
from unittest.mock import patch
from repair_013_auth import ANCHOR, SIGNIN, signin_route, grant_bytes, authorized_subject, log_categories


class Repair013(TestCase):
    def test_exact_signin_idempotent_restore(self):
        original='server {\n'+ANCHOR+'\n}'
        out=signin_route(original)
        self.assertIn(SIGNIN,out)
        self.assertEqual(signin_route(out),out)
        self.assertEqual(signin_route(out,True),original)
        with self.assertRaises(ValueError):
            signin_route('server {}')

    def test_grant_is_exact_actor_not_role(self):
        self.assertIn(b'MT5_ACCOUNT_DELEGATES=uuid-123',grant_bytes('uuid-123'))
        with self.assertRaises(ValueError):
            grant_bytes('x\nExecStart=anything')

    def test_redacted_categories(self):
        self.assertEqual(log_categories(['Error redeeming code invalid_grant token=secret',
                                        'CSRF cookie error','normal event']),
                         {'authorization_code_redemption':1,'csrf_cookie_or_state':1,'session_cookie':1})

    @patch('repair_013_auth.lookup')
    @patch('repair_013_auth.flag')
    @patch('repair_013_auth.read_settings')
    def test_exact_keycloak_owner_and_new_admin(self, settings, flag, lookup):
        settings.side_effect=[{'domain':'x.example','operator':'owner@x.example'},{'MT5_LOGIN_SUBJECT':'owner-id'}]
        lookup.side_effect=[{'id':'owner-id'},{'id':'new-id','enabled':True,'emailVerified':True}]
        flag.return_value.is_file.return_value=True
        flag.return_value.exists.return_value=False
        self.assertEqual(authorized_subject('x.example','new'),'new-id')
