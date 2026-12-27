import unittest
from pathlib import Path
from review_013 import portal


class Review013Tests(unittest.TestCase):
    def setUp(self):
        self.text = Path(__file__).with_name('projects-27-11.html').read_text().replace(
            '<!--OTHER-->', '<li><a href="https://x.example/linux-mt5/">Old MT5</a></li>'
            '<li><a href="https://x.example/other/">Other</a></li>')

    def test_one_slot_preserve_user_management_and_other_projects(self):
        result = portal(self.text)
        self.assertEqual(result.count('href="/linux-mt5/013.html"'), 1)
        self.assertNotIn('?profile=', result)
        self.assertNotIn('https://x.example/linux-mt5/', result)
        self.assertNotIn('Profile Blue', result)
        self.assertIn('href="/user-management/"', result)
        self.assertIn('href="/logout/"', result)
        self.assertIn('https://x.example/other/', result)

    def test_no_unknown_replacement(self):
        with self.assertRaises(ValueError):
            portal('<html/>')
