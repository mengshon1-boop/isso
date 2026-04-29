# -*- encoding: utf-8 -*-

import unittest

from isso.html import Sanitizer


class TestHTML(unittest.TestCase):
    def test_sanitizer(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('Look: <img src="..." />', "Look: "),
            (
                '<a href="http://example.org/">Ha</a>',
                [
                    '<a href="http://example.org/" rel="nofollow noopener">Ha</a>',
                    '<a rel="nofollow noopener" href="http://example.org/">Ha</a>',
                ],
            ),
            ('<a href="sms:+1234567890">Ha</a>', "<a>Ha</a>"),
            ("ld.so", "ld.so"),
            ("/usr/lib/x86_64-linux-gnu/libc/memcpy-preload.so", "/usr/lib/x86_64-linux-gnu/libc/memcpy-preload.so"),
            ('<p style="visibility: hidden;">Test</p>', "<p>Test</p>"),
            ('<code class="language-cpp">Test</code>', '<code class="language-cpp">Test</code>'),
            ('<code class="test language-cpp">Test</code>', "<code>Test</code>"),
            ('<script>alert("Onoe")</script>', 'alert("Onoe")'),
        ]

        for markup, expected in examples:
            if isinstance(expected, list):
                self.assertIn(sanitizer.sanitize(markup), expected)
            else:
                self.assertEqual(sanitizer.sanitize(markup), expected)

    def test_sanitizer_extensions(self):
        sanitizer = Sanitizer(elements=["img"], attributes=["src"])
        examples = [('<img src="cat.gif" />', '<img src="cat.gif">'), ('<script src="doge.js"></script>', "")]

        for element, expected in examples:
            self.assertEqual(sanitizer.sanitize(element), expected)

    def test_xss_javascript_protocol(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('<a href="javascript:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="JAVASCRIPT:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="JaVaScRiPt:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="javascript:alert(1)">Click</a>', "<a>Click</a>"),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("javascript:", result.lower())
            self.assertNotIn("alert(", result)
            self.assertEqual(result, expected)

    def test_xss_event_handlers(self):
        sanitizer = Sanitizer(elements=["img"], attributes=["src"])
        examples = [
            ('<img src="x" onerror="alert(1)">', '<img src="x">'),
            ('<img src="x" onload="alert(1)">', '<img src="x">'),
            ('<img src="x" onclick="alert(1)">', '<img src="x">'),
            ('<img src="x" onmouseover="alert(1)">', '<img src="x">'),
            ('<p onclick="alert(1)">Test</p>', "<p>Test</p>"),
            ('<a href="http://example.com" onclick="alert(1)">Click</a>', None),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("onerror", result.lower())
            self.assertNotIn("onload", result.lower())
            self.assertNotIn("onclick", result.lower())
            self.assertNotIn("onmouseover", result.lower())
            self.assertNotIn("alert(", result)
            if expected is not None:
                self.assertEqual(result, expected)

    def test_xss_script_tags(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('<script>alert(1)</script>', "alert(1)"),
            ('<SCRIPT>alert(1)</SCRIPT>', "alert(1)"),
            ('<script type="text/javascript">alert(1)</script>', "alert(1)"),
            ('<script src="evil.js"></script>', ""),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("<script", result.lower())
            self.assertNotIn("</script", result.lower())
            self.assertEqual(result, expected)

    def test_xss_dangerous_protocols(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('<a href="data:text/html,<script>alert(1)</script>">Click</a>', "<a>Click</a>"),
            ('<a href="vbscript:msgbox(1)">Click</a>', "<a>Click</a>"),
            ('<a href="livescript:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="mocha:alert(1)">Click</a>', "<a>Click</a>"),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("data:", result.lower())
            self.assertNotIn("vbscript:", result.lower())
            self.assertNotIn("livescript:", result.lower())
            self.assertNotIn("alert(", result)
            self.assertEqual(result, expected)

    def test_xss_html_entity_bypass(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('<a href="javascript&#58;alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="javascript&#0058;alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="java&#115;cript:alert(1)">Click</a>', "<a>Click</a>"),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("javascript", result.lower())
            self.assertNotIn("alert(", result)
            self.assertEqual(result, expected)

    def test_legitimate_content_preserved(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ("<p>This is a normal paragraph</p>", "<p>This is a normal paragraph</p>"),
            (
                '<a href="http://example.com">Normal link</a>',
                [
                    '<a href="http://example.com" rel="nofollow noopener">Normal link</a>',
                    '<a rel="nofollow noopener" href="http://example.com">Normal link</a>',
                ],
            ),
            (
                '<a href="https://example.com/page?query=1">Secure link</a>',
                [
                    '<a href="https://example.com/page?query=1" rel="nofollow noopener">Secure link</a>',
                    '<a rel="nofollow noopener" href="https://example.com/page?query=1">Secure link</a>',
                ],
            ),
            (
                '<a href="mailto:test@example.com">Email link</a>',
                '<a href="mailto:test@example.com">Email link</a>',
            ),
            ("<pre><code>print('Hello')</code></pre>", "<pre><code>print('Hello')</code></pre>"),
            ("<blockquote>This is a quote</blockquote>", "<blockquote>This is a quote</blockquote>"),
            ("<ul><li>Item 1</li><li>Item 2</li></ul>", "<ul><li>Item 1</li><li>Item 2</li></ul>"),
            ("<ol><li>First</li><li>Second</li></ol>", "<ol><li>First</li><li>Second</li></ol>"),
            ("<strong>Bold text</strong>", "<strong>Bold text</strong>"),
            ("<em>Italic text</em>", "<em>Italic text</em>"),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            if isinstance(expected, list):
                self.assertIn(result, expected)
            else:
                self.assertEqual(result, expected)

    def test_xss_whitespace_bypass(self):
        sanitizer = Sanitizer(elements=[], attributes=[])
        examples = [
            ('<a href="java\nscript:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="java\rscript:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href="java\tscript:alert(1)">Click</a>', "<a>Click</a>"),
            ('<a href=" javascript:alert(1)">Click</a>', "<a>Click</a>"),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("javascript", result.lower())
            self.assertNotIn("alert(", result)

    def test_xss_complex_attacks(self):
        sanitizer = Sanitizer(elements=["img"], attributes=["src"])
        examples = [
            (
                '<p><img src=x onerror="alert(1)">test</p>',
                '<p><img src="x">test</p>',
            ),
            (
                '<a href="http://example.com" onmouseover="alert(1)">test</a>',
                None,
            ),
        ]

        for markup, expected in examples:
            result = sanitizer.sanitize(markup)
            self.assertNotIn("onerror", result.lower())
            self.assertNotIn("onload", result.lower())
            self.assertNotIn("onmouseover", result.lower())
            self.assertNotIn("alert(", result)
            if expected is not None:
                self.assertEqual(result, expected)
