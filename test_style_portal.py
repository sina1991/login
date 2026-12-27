"""Offline compatibility of the appearance-only portal change."""
import unittest

from gateway import HPR_ROUTES, render_nginx
from style_portal import LOGIN, LINK, transform


class PortalStyle(unittest.TestCase):
    def test_installer_http_prefix(self):
        from gateway import MT5_ROUTES, render_portal, USER_MANAGEMENT_LINK
        from install_mt5_preview import patch
        from temp_27_11 import gateway
        domain = 'example.com'
        http = ('server {\n    listen 80;\n    listen [::]:80;\n    server_name example.com;\n'
                '    location / { return 308 https://example.com$request_uri; }\n}\n')
        tls = render_nginx(domain, HPR_ROUTES + MT5_ROUTES, True)
        portal = render_portal([('Linux-MT5', 'https://example.com/linux-mt5/')], True)
        site, _ = patch(http + tls, portal.replace('<ul>', '<ul>'+USER_MANAGEMENT_LINK), domain, False)
        styled = transform(site, domain, False)
        self.assertEqual(transform(styled, domain, True), site)
        for owner in (False, True):
            updated = gateway(styled, domain, owner)
            self.assertTrue(updated.startswith(http))
            self.assertEqual(updated.count('location = /linux-mt5/api/accounts {'), int(owner))
        for bad in (site + tls, site.replace('listen 80;', 'listen 443 ssl;'),
                    http + tls.replace('server_name example.com;', 'server_name other.test;')):
            with self.assertRaises(ValueError):
                transform(bad, domain, False)

    def test_roundtrip(self):
        domain = 'example.com'
        for interactive in (True, False):
            site = render_nginx(domain, HPR_ROUTES, local_issuer=True, interactive=interactive)
            legacy = transform(site, domain, False, legacy=True)
            self.assertEqual(transform(legacy, domain, True, legacy=True), site)
            updated = transform(site, domain, False)
            self.assertEqual(updated.count(LINK), 2)
            realm = updated.split(LOGIN)[1].split('    }')[0]
            self.assertIn('proxy_set_header Accept-Encoding "";', realm)
            for line in site.split('    location ', 1)[0].splitlines():
                if 'proxy_set_header' in line:
                    self.assertIn(line.strip(), realm)
            self.assertEqual(transform(updated, domain, True), site)
            with self.assertRaises(ValueError):
                transform(site.replace('X-Real-IP', 'X-Other-IP'), domain, False)
