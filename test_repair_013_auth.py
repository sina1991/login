from unittest import TestCase
from unittest.mock import patch
from repair_013_auth import ANCHOR, SIGNIN, signin_route, grant_bytes, authorized_subject, log_categories, probe_signin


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

    @patch('repair_013_auth.time.sleep')
    @patch('repair_013_auth.check_status')
    @patch('repair_013_auth.subprocess.check_output')
    def test_old_worker_404_retried(self, active, status, sleep):
        active.return_value=SIGNIN
        status.side_effect=[RuntimeError('old worker 404'), None, None]
        probe_signin('x.example')
        self.assertEqual(status.call_count,3)
        sleep.assert_called_once_with(0.5)
        self.assertIn('--noproxy',status.call_args.args)

    @patch('repair_013_auth.subprocess.check_output',return_value='no route')
    def test_inactive_gateway_rejected(self, config):
        with self.assertRaises(ValueError):
            probe_signin('x.example')
