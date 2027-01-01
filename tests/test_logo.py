"""Keep report artwork self-contained and identical across distributions."""
import unittest
import xml.etree.ElementTree as ET

import bundle
import praxislint as pl


class Logo(unittest.TestCase):
    def test_offline_artwork(self):
        files = dict(bundle.files())
        for name, dark in [('logo.svg', False), ('logo-dark.svg', True)]:
            svg = pl.logo(dark=dark)
            self.assertEqual(svg, files[f'{bundle.REVIEW}/scripts/{name}'].decode().strip())
            root = ET.fromstring(svg)
            self.assertEqual(root.get('aria-label'), 'PraxisLint')
            for element in root.iter():
                self.assertIn(element.tag.split('}')[-1], {'svg', 'g', 'path', 'circle'})
                self.assertFalse(any(k.startswith('on') or k.endswith('href') or 'url(' in v
                                     for k, v in element.items()))

    def test_briefs_and_catalog_use_the_packaged_logo(self):
        for name in ['catalog.html', 'examples/orders/report.en.html', 'examples/orders/report.ru.html']:
            page = (pl.ROOT / name).read_text(encoding='utf8')
            self.assertEqual(page.count(pl.logo(dark=True)), 1, name)
