"""Offline bounded-startup and exact issuer checks; no Docker or network."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent

class KeycloakReadinessTests(unittest.TestCase):
    def test_wait_checks_exact_issuer_and_bounds_retries(self):
        mock = r'''
set -euo pipefail
source "$1"
curl() {
    n=$(cat "$count")
    n=$((n+1))
    printf '%s' "$n" > "$count"
    case "$mode:$n" in
      transient:1) return 52 ;;
      transient:2) echo '{"issuer":"https://other.example/id/realms/30na"}' ;;
      transient:*) echo '{"issuer":"https://x.example/id/realms/30na"}' ;;
      wrong:*) echo '{"issuer":"https://other.example/id/realms/30na"}' ;;
      malformed:*) echo 'not JSON' ;;
      down:*) return 7 ;;
    esac
}
'''
        mock += '\ncount="$2"\nmode="$3"\nwait_for_keycloak x.example 4 0\n'
        with tempfile.TemporaryDirectory() as tmp:
            count = Path(tmp)/"count"
            for mode, code, calls in (("transient",0,3),("wrong",1,4),("malformed",1,4),("down",1,4)):
                with self.subTest(mode=mode):
                    count.write_text("0")
                    result = subprocess.run(["bash","-c",mock,"test",str(ROOT/"scripts/wait-for-keycloak.sh"),str(count),mode],
                                            capture_output=True,text=True)
                    self.assertEqual(result.returncode,code,result.stderr)
                    self.assertEqual(int(count.read_text()),calls)
                    self.assertEqual("Keycloak realm ready" in result.stdout, code == 0)
                    self.assertNotIn("other.example",result.stdout)

    def test_install_checks_readiness_before_publishing_gateway(self):
        text = (ROOT/"install.sh").read_text()
        self.assertLess(text.index('wait_for_keycloak "$domain"'),text.index('python3 gateway.py'))
        self.assertLess(text.index('Unauthenticated portal check failed.'),text.index('touch "$private/ready"'))
        self.assertNotIn('docker compose down',text)
