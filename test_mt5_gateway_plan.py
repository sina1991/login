import sqlite3
import tempfile
import unittest
from pathlib import Path

from gateway import render_nginx, MT5_ROUTES
from mt5_gateway_plan import prepare, plan, MARKER

DOMAIN = "x.30na.top"
HPR = "    location ^~ /hpr/ { proxy_pass http://127.0.0.1:8766/; }\n"
PORTAL = '<ul><li><a href="/hpr/">HPR</a><ol><li>stage</li></ol></li></ul>'


class PlanTests(unittest.TestCase):
    def test_only_additions(self):
        site = "server { listen 80; }\n" + render_nginx(DOMAIN, HPR, True)
        updated, portal = prepare(site, PORTAL, DOMAIN)
        self.assertEqual(updated.replace("    " + MARKER + "\n" + MT5_ROUTES, ""), site)
        self.assertEqual(portal.replace('<li><a href="https://x.30na.top/linux-mt5/">Linux-MT5</a></li>', ""), PORTAL)
        self.assertIn("proxy_pass_request_headers off;", updated)
        self.assertIn("limit_except GET { deny all; }", updated)
        self.assertEqual(updated.count("location = /login {"), 1)
        with self.assertRaises(ValueError):
            prepare(updated, PORTAL, DOMAIN)

    def test_old_gateway_alias_and_conflicts(self):
        site = render_nginx(DOMAIN, HPR).replace("    location = /login { return 308 /login/; }\n", "")
        self.assertIn("location = /login { return 308 /login/; }", prepare(site, PORTAL, DOMAIN)[0])
        for bad in (site + site, site.replace(DOMAIN, "other.test"), site.replace("location = /oauth2/auth", "location = /auth")):
            with self.assertRaises(ValueError):
                prepare(bad, PORTAL, DOMAIN)

    def test_plan_no_live_mutation_and_registry_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site, portal, db = (root / x for x in ("site", "portal", "db"))
            site.write_text(render_nginx(DOMAIN, HPR))
            portal.write_text(PORTAL)
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE projects (project_id TEXT, title TEXT, url TEXT)")
            originals = [p.read_bytes() for p in (site, portal, db)]
            plan(DOMAIN, site, portal, db, root / "plan")
            self.assertEqual([p.read_bytes() for p in (site, portal, db)], originals)
            with sqlite3.connect(db) as conn:
                conn.execute("INSERT INTO projects VALUES (?, ?, ?)", ("linux-mt5", "old", "https://x.30na.top/old/"))
            with self.assertRaises(ValueError):
                plan(DOMAIN, site, portal, db, root / "conflict")
            self.assertFalse((root / "conflict").exists())
