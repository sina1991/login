"""Offline review portal checks; no VPS or engine action."""
import unittest
from pathlib import Path
from review_27_15 import portal

class ReviewTests(unittest.TestCase):
    def test_links_and_preservation(self):
        text=Path(__file__).with_name('projects-27-11.html').read_text().replace('<!--OTHER-->','<li><a href="/example/">Example</a></li>')
        out=portal(text)
        for profile in ('blue','yellow'):
            for mode in ('','-mobile'):
                self.assertIn(f'/linux-mt5/2715-{profile}{mode}.html',out)
        for route in ('/user-management/','/logout/','/example/'):
            self.assertIn(route,out)
        self.assertNotIn('?profile=',out)
    def test_reject_unknown_template(self):
        with self.assertRaises(ValueError):portal('<html/>')
