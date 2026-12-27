"""Offline compatibility of the appearance-only portal change."""
import unittest

from gateway import HPR_ROUTES, render_nginx
from style_portal import LOGIN, LINK, transform


class PortalStyle(unittest.TestCase):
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
