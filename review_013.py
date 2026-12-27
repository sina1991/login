"""Owner-approved single 013 Projects slot; reuse the reversible review installer."""
import re
import review_27_15 as review
import temp_27_11 as old

ROUTE = '/linux-mt5/013.html'


def portal(text):
    """Replace only the two retired Linux-MT5 review cards and duplicate list links."""
    match = re.findall(r'<article class="yellow">.*?</article><article class="blue">.*?</article>', text, re.S)
    old.need(len(match) == 1, 'Expected exactly two original Linux-MT5 review cards')
    expected = '/linux-mt5-preview-27-13/linux-mt5-preview-27-13.html?profile='
    old.need(all(f'href="{expected}{p}"' in match[0] for p in ('yellow', 'blue')),
             'Unexpected previous dashboard links')
    card = ('<article class="yellow"><strong>OLD STYLE UI KIT · LIGHT</strong>'
            '<h2>Linux-MT5 · 013 Desktop</h2><p>Profile Yellow · Account Review</p>'
            f'<a href="{ROUTE}">Open Dashboard 013</a></article>')
    text = old.once(text, match[0], card)
    text = old.once(text, 'Shared Login / Projects · 27-13 · Connected profiles',
                    'Shared Login / Projects')
    # The original inventory may have the old operational Linux-MT5 link in
    # Other projects. Remove only known Linux-MT5 dashboard entries.
    text = re.sub(r'<li><a href="(?:https://[a-zA-Z0-9.-]+)?/(?:linux-mt5|linux-mt5-preview-27-13)/[^"]*">[^<]*</a></li>',
                  '', text)
    old.need(text.count(f'href="{ROUTE}"') == 1 and text.count('href="/user-management/"') == 1
             and text.count('href="/logout/"') == 1, 'Required Projects links missing')
    return text


if __name__ == '__main__':
    review.REVIEW_LABEL = '013 Desktop'
    review.ROUTES = ('013.html',)
    review.portal = portal
    review.main()
