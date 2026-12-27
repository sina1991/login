import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gateway import HPR_ROUTES, render_nginx, render_portal


class GatewayTests(unittest.TestCase):
    def test_hpr_is_absent_until_registered(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "projects.sqlite3"
            domain = "example.com"

            def run(script, *args):
                subprocess.run([sys.executable, script, *args], check=True)

            run("registry.py", "--db", str(db), "init")
            run("gateway.py", "--db", str(db), "--domain", domain, "--output", str(root / "empty"))
            self.assertFalse((root / "empty/hpr.html").exists())
            self.assertNotIn("/linux-mt5/", (root / "empty/nginx.conf").read_text())
            run("registry.py", "--db", str(db), "register", "linux-mt5", "Linux-MT5", f"https://{domain}/linux-mt5/")
            run("gateway.py", "--db", str(db), "--domain", domain, "--output", str(root / "mt5"))
            route = (root / "mt5/nginx.conf").read_text().split("location ^~ /linux-mt5/ {")[1]
            for directive in ("auth_request /oauth2/auth;", "proxy_pass_request_headers off;",
                              "limit_except GET { deny all; }", "X-MT5-Subject $mt5_subject;",
                              "http://unix:/run/linux-mt5-dashboard.sock:/;"):
                self.assertIn(directive, route)
            self.assertIn("Linux-MT5", (root / "mt5/projects.html").read_text())
            self.assertNotIn("/hpr/", (root / "empty/nginx.conf").read_text())
            run("registry.py", "--db", str(db), "register", "hpr", "HPR", f"https://{domain}/hpr/")
            run("gateway.py", "--db", str(db), "--domain", domain, "--output", str(root / "active"))
            self.assertTrue((root / "active/hpr.html").is_file())
            self.assertIn(f"https://{domain}/hpr/", (root / "active/projects.html").read_text())

    def test_generated_ingress_checks_auth_before_proxying(self):
        config = render_nginx("example.com", HPR_ROUTES)
        self.assertEqual(config.count("auth_request /oauth2/auth;"), 3)
        self.assertIn("proxy_pass http://127.0.0.1:18080/api/v1/;", config)
        self.assertIn('proxy_set_header Cookie "";', config)
        self.assertIn("internal;", config)

    def test_portal_escapes_catalog_and_drops_other_schemes(self):
        page = render_portal([("<b>HPR</b>", 'https://example.com/"'),
                              ("unsafe", "javascript:alert(1)")])
        self.assertIn("&lt;b&gt;HPR&lt;/b&gt;", page)
        self.assertIn("&quot;", page)
        self.assertNotIn("javascript:", page)

    def test_research_routes_require_auth_for_pages_assets_and_api(self):
        from gateway import research_routes
        routes = research_routes()
        for path in ("/hpr/", "/research/", "/watch", "/watch/"):
            block = routes.split(f" {path} {{", 1)[1].split("}", 1)[0]
            self.assertIn("auth_request /oauth2/auth;", block)
            self.assertIn('proxy_set_header Cookie "";', block)
        self.assertIn("proxy_pass http://127.0.0.1:8766/;", routes)

    def test_test_project_has_an_independent_authenticated_prefix(self):
        from gateway import HPRTEST_ROUTES
        self.assertEqual(HPRTEST_ROUTES.count("auth_request /oauth2/auth;"), 2)
        self.assertEqual(HPRTEST_ROUTES.count("proxy_pass http://127.0.0.1:8767/;"), 2)
        self.assertIn('proxy_set_header X-HPR-Operator "";', HPRTEST_ROUTES)

    def test_gateway_registers_independent_research_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / 'projects.sqlite3'
            domain = 'example.com'
            subprocess.run([sys.executable, 'registry.py', '--db', str(db), 'init'], check=True)
            for project in ('hpr', 'hprtest', 'hpr-eurousd', 'hpr-historical-data', 'hpr-eurusd-test'):
                subprocess.run([sys.executable, 'registry.py', '--db', str(db), 'register',
                                project, project, f'https://{domain}/{project}/'], check=True)
            out = root / 'rendered'
            subprocess.run([sys.executable, 'gateway.py', '--db', str(db), '--domain', domain,
                            '--research', '--output', str(out)], check=True)
            portal = (out / 'projects.html').read_text()
            titles = ('HPR - Gold/USD', 'HPR - Euro/USD', 'HPR Test', 'HPR Historical Data')
            positions = [portal.index(title) for title in titles]
            self.assertEqual(positions, sorted(positions))
            route = f"https://{domain}/hpr-historical-data/research-pipeline/"
            stages = ("historical_data", "strategy_configuration", "backtest_quality",
                      "optimization", "scenario_selection", "oos", "robustness",
                      "final_validation", "forward_paper", "final_report")
            self.assertIn(f'href="{route}"', portal)
            links = [portal.index(f'href="{route}stages/{stage}"') for stage in stages]
            self.assertEqual(links, sorted(links))
            self.assertEqual(portal.count(route + "stages/"), len(stages))
            config = (out / 'nginx.conf').read_text()
            for project, port in (('hpr', 8766), ('hprtest', 8767), ('hpr-eurousd', 8768), ('hpr-historical-data', 8769), ('hpr-eurusd-test', 8779)):
                self.assertIn(f'https://{domain}/{project}/', portal)
                block = config.split(f'location = /{project}/ {{', 1)[1].split('}', 1)[0]
                self.assertIn('auth_request /oauth2/auth;', block)
                self.assertIn(f'proxy_pass http://127.0.0.1:{port}/;', block)

            historical = config.split('location ^~ /hpr-historical-data/ {', 1)[1].split('}', 1)[0]
            self.assertIn('auth_request /oauth2/auth;', historical)
            self.assertIn('proxy_set_header X-HPR-User $hpr_account;', historical)
            self.assertIn('client_max_body_size 16m;', historical)
            self.assertIn('proxy_read_timeout 600s;', historical)

    def test_strategy_guide_is_next_to_the_registered_local_test_project(self):
        from gateway import portal_projects
        domain = "example.com"
        hprtest = ("hprtest", "HPR Test", "https://example.com/hprtest/")
        other = ("other", "Other", "https://example.com/other/")
        links = portal_projects([other, hprtest], domain)
        self.assertEqual(links, [
            ("HPR Test", hprtest[2]),
            ("راهنمای کندلی HPR", hprtest[2] + "research/strategy-guides"),
            ("Other", other[2]),
        ])
        self.assertEqual(len(portal_projects([other], domain)), 1)
        self.assertEqual(len(portal_projects([hprtest], "unrelated.example")), 1)

    def test_research_routes_use_only_the_authenticated_subject(self):
        from gateway import HPRTEST_ROUTES, research_routes
        for routes, count in ((HPRTEST_ROUTES, 2), (research_routes(), 4)):
            self.assertEqual(routes.count('auth_request /oauth2/auth;'), count)
            self.assertEqual(routes.count('auth_request_set $hpr_account $upstream_http_x_auth_request_user;'), count)
            self.assertEqual(routes.count('proxy_set_header X-HPR-User $hpr_account;'), count)
            self.assertEqual(routes.count('proxy_set_header X-HPR-Operator "";'), count)
