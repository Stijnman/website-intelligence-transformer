"""Synthetic HTML parser regressions, without importing UI/network app code."""
import ast
from dataclasses import dataclass
from pathlib import Path
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse
import unittest
from bs4 import BeautifulSoup

SOURCE = Path(__file__).resolve().parents[1] / 'app.py'


def analyzer():
    tree = ast.parse(SOURCE.read_text())
    names = {'PageIntel', 'analyze_html', '_http_link_host'}
    nodes = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names]
    namespace = {'__name__': __name__, 'dataclass': dataclass, 'List': List, 'Optional': Optional, 'BeautifulSoup': BeautifulSoup,
                 're': re, 'urljoin': urljoin, 'urlparse': urlparse}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace['analyze_html']


class LinkValidationTests(unittest.TestCase):
    def analyze(self, anchors):
        html = '<html><title>Synthetic page</title><body>' + ''.join(f'<a href="{href}">Sample</a>' for href in anchors) + '</body></html>'
        return analyzer()('https://example.test/page', html, 200, len(html.encode()))

    def test_malformed_links_do_not_abort_analysis(self):
        result = self.analyze(['http://[broken', 'https://other.test:bad/path', 'https://', 'https:bad', '/valid'])
        self.assertEqual((result.internal_links, result.external_links), (1, 0))
        self.assertEqual(result.status_code, 200)

    def test_skip_non_http_empty_and_credential_bearing_links(self):
        result = self.analyze(['', ' ', '#fragment', 'MAILTO:sample@example.test', 'TEL:123', 'javascript:void(0)',
                               'data:text/plain,sample', 'ftp://example.test/file', 'https://fixture:placeholder@example.test/', '/valid'])
        self.assertEqual((result.internal_links, result.external_links), (1, 0))

    def test_hostname_case_and_default_port_are_normalized(self):
        result = self.analyze(['/path', 'https://EXAMPLE.test:443/path', '//example.TEST/path', 'https://external.test/path', 'https://example.test:8443/path'])
        self.assertEqual((result.internal_links, result.external_links), (3, 2))

    def test_valid_relative_and_absolute_links_still_count(self):
        result = self.analyze(['relative', '/root', 'https://other.test/path'])
        self.assertEqual((result.internal_links, result.external_links), (2, 1))


if __name__ == '__main__':
    unittest.main()
