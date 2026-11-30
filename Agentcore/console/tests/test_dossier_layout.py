"""The archive page owns its scroll and the sidebar search filters in place."""
from pathlib import Path
import unittest


class DossierLayoutTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).parents[1] / 'static'

    def test_page_owns_scroll_and_uses_an_icon_refresh(self):
        html = (self.root / 'dossier.html').read_text()
        css = (self.root / 'dossier.css').read_text()
        self.assertIn('id="dossier-refresh"', html)
        self.assertIn('aria-label="刷新档案"', html)
        self.assertIn('<svg class="ic"', html)
        self.assertNotIn('>刷新</button>', html)
        self.assertIn('body[data-view="dossier"] { overflow: hidden; }', css)
        self.assertIn('.dossier { height: 100%; overflow-y: auto;', css)

    def test_sidebar_search_filters_in_place_with_a_separate_more_link(self):
        source = (self.root / 'ui.js').read_text()
        self.assertIn("id=\"rail-archive-find\"", source)
        self.assertIn("id=\"rail-archive-search\"", source)
        self.assertIn('ui-archive-more', source)
        self.assertIn("filterContacts(conversations,{channel:archiveChannel,query:archiveQuery})", source)
        self.assertNotIn('href="/dossier" aria-label="查看全部私信档案"', source)

    def test_platform_marks_cover_common_inboxes_and_have_a_neutral_fallback(self):
        source = (self.root / 'archive-model.js').read_text()
        for platform in ('instagram', 'tiktok', 'youtube', 'x', 'xiaohongshu', 'meta', 'linkedin', 'wechat', 'web'):
            self.assertIn(f"id:'{platform}'", source)
        self.assertIn("color:'#E4405F'", source)
        self.assertIn("color:'#FF2442'", source)
        self.assertIn("color:'var(--platform-ink, currentColor)'", source)
        self.assertIn('platformCatalog', source)

    def test_platform_switcher_is_borderless_and_compact(self):
        css = (self.root / 'refinement.css').read_text()
        self.assertIn('.platform-button { position:relative; display:grid; place-items:center; flex:none; width:30px; height:30px; padding:0; border:0;', css)
        self.assertIn('.platform-switcher { display:flex; flex-wrap:nowrap; gap:2px;', css)
        self.assertIn('overflow-x:auto;', css)
        self.assertIn('.platform-button[aria-pressed=true] { color:var(--text); background:var(--fill-active); }', css)
        self.assertNotIn('border-color:var(--text-3)', css)


if __name__ == '__main__':
    unittest.main()
