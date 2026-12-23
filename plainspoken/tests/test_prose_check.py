"""Run with: python3 -m unittest discover plainspoken/tests"""
import os
import subprocess
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'prose-check')


def check(text, *args):
    done = subprocess.run([TOOL, '-', *args], input=text, capture_output=True, text=True)
    assert done.stderr == '', done.stderr
    return done.returncode, done.stdout


class ProseCheck(unittest.TestCase):
    def test_plain_text_is_clean(self):
        code, out = check("I tried the old loop first. It retried three times with a fixed wait, which was fine "
                          "until a downstream service slowed down and every client retried at once.\n")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('clean'))

    def test_flags_words_phrases_and_dashes_with_line_numbers(self):
        code, out = check("Intro line.\nWe leverage a robust cache — it's worth noting it helps.\n")
        self.assertEqual(code, 1)
        for part in ('line 2: "leverage" -> use', 'line 2: "robust"', 'line 2: dash', "it's worth noting"):
            self.assertIn(part, out)

    def test_ignores_code(self):
        code, _ = check("Run this:\n\n```\nleverage --robust -- seamless\n```\n\nThen call `utilize()`.\n")
        self.assertEqual(code, 0)

    def test_flags_uniform_short_sentences(self):
        _, out = check(' '.join(['The code is old and messy.'] * 10))
        self.assertIn('same length', out)
        self.assertIn('average', out)

    def test_flags_headers_and_bullets_in_short_text(self):
        text = "## Summary\n\nThis fixes retries.\n\n## Changes\n\n- one\n- two\n- three\n- four\n"
        _, out = check(text)
        self.assertIn('header(s)', out)
        self.assertIn('of lines are bullets', out)

    def test_flags_framing_and_sign_offs(self):
        _, out = check("Unfortunately, it fails.\nIt's not a bug, it's a feature.\nThis isn't just a fix.\n"
                       "Let me know if you have any questions.\n")
        for part in ('line 1', '"it\'s not X', '"not just X"', 'sign-off'):
            self.assertIn(part, out)

    def test_quiet_and_missing_file(self):
        _, out = check('We leverage it.\n', '--quiet')
        self.assertEqual(out.count('\n'), 1)
        done = subprocess.run([TOOL, '/no/such/file'], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)


if __name__ == '__main__':
    unittest.main()
