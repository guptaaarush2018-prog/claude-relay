"""Run with: python3 -m unittest discover workbench/tests"""
import os
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin')


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name

    def put(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', newline='') as f:
            f.write(text)

    def get(self, name):
        with open(os.path.join(self.dir, name), newline='') as f:
            return f.read()

    def run_tool(self, tool, *args, stdin=''):
        done = subprocess.run([os.path.join(BIN, tool), *args], cwd=self.dir, input=stdin, capture_output=True, text=True)
        self.assertEqual(done.stderr, '')
        return done.returncode, done.stdout


def block(old, new, everywhere=False):
    part = lambda text: text + '\n' if text else ''
    return f'<<<<<<<{" all" if everywhere else ""}\n{part(old)}=======\n{part(new)}>>>>>>>\n'


class CodeEdit(Case):
    def test_edits_several_files_and_creates_one(self):
        self.put('a.js', 'const a = 1\nconst b = 2\n')
        self.put('b.py', 'x = 1\ny = x\n')
        code, out = self.run_tool('code-edit', stdin='@@@ a.js\n' + block('const a = 1', 'const a = 10') + block('const b = 2', 'const b = 20')
                                  + '@@@ b.py\n' + block('x', 'z', True) + '@@@ new/c.json\n' + block('', '{"ok": true}'))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.get('a.js'), 'const a = 10\nconst b = 20\n')
        self.assertEqual(self.get('b.py'), 'z = 1\ny = z\n')
        self.assertEqual(self.get('new/c.json'), '{"ok": true}\n')
        self.assertIn('3 check(s) passed', out)

    def test_one_bad_block_writes_nothing(self):
        self.put('a.js', 'function f() {\n    return 1\n}\n')
        code, out = self.run_tool('code-edit', stdin='@@@ a.js\n' + block('function f() {', 'function g() {') + block('  return 1', '  return 2\n') + block('  return 3', 'x'))
        self.assertEqual(code, 2)
        self.assertIn('return 1', self.get('a.js'))
        self.assertIn('function f', self.get('a.js'))

    def test_miss_shows_the_real_text(self):
        self.put('a.js', 'function f() {\n\treturn 1\n}\n')
        code, out = self.run_tool('code-edit', stdin='@@@ a.js\n' + block('function f() {\n  return 1', 'x'))
        self.assertEqual(code, 2)
        self.assertIn('only the spacing differs', out)
        self.assertIn('2| \treturn 1', out)

    def test_repeated_text_needs_all(self):
        self.put('a.txt', 'a\nb\na\n')
        code, out = self.run_tool('code-edit', stdin='@@@ a.txt\n' + block('a', 'c'))
        self.assertEqual(code, 2)
        self.assertIn('lines 1, 3', out)

    def test_deleting_lines_leaves_no_gap(self):
        self.put('a.txt', 'one\ntwo\nthree\n')
        self.assertEqual(self.run_tool('code-edit', stdin='@@@ a.txt\n' + block('two', ''))[0], 0)
        self.assertEqual(self.get('a.txt'), 'one\nthree\n')

    def test_keeps_windows_line_ends(self):
        self.put('a.txt', 'one\r\ntwo\r\nthree\r\n')
        self.run_tool('code-edit', stdin='@@@ a.txt\n' + block('one\ntwo', '1\n2'))
        self.assertEqual(self.get('a.txt'), '1\r\n2\r\nthree\r\n')

    def test_will_not_overwrite_and_dry_run_does_not_write(self):
        self.put('a.txt', 'one\n')
        self.assertEqual(self.run_tool('code-edit', stdin='@@@ a.txt\n' + block('', 'new'))[0], 2)
        self.assertEqual(self.run_tool('code-edit', '--dry-run', stdin='@@@ a.txt\n' + block('one', 'two'))[0], 0)
        self.assertEqual(self.get('a.txt'), 'one\n')

    def test_failed_check_is_reported(self):
        self.put('a.py', 'x = 1\n')
        code, out = self.run_tool('code-edit', '--check', 'echo custom; exit 4', stdin='@@@ a.py\n' + block('x = 1', 'x = ('))
        self.assertEqual(code, 1)
        self.assertIn('FAILED syntax a.py', out)
        self.assertIn('custom', out)
        self.assertIn('2 of 2 checks failed', out)

    def test_bad_input_is_explained(self):
        for text in ('', 'hello', '<<<<<<<\n', '@@@ a\n<<<<<<<\nx\n'):
            code, out = self.run_tool('code-edit', stdin=text)
            self.assertEqual(code, 2)
            self.assertIn('Nothing was written', out)


class CodeFind(Case):
    def test_whole_definition_and_uses(self):
        self.put('a.ts', '// Adds.\nexport function add(\n  a: number,\n): number {\n  if (a) {\n    return 1\n  }\n\n  return a\n}\nconst z = add(1)\n')
        code, out = self.run_tool('code-find', 'add')
        self.assertEqual(code, 0)
        self.assertIn('--- a.ts:1-10', out)
        self.assertIn('  return a\n}\n', out)
        self.assertIn('11: const z = add(1)', out)

    def test_python_and_lua(self):
        self.put('a.py', '@wrap\ndef run(\n    a,\n):\n    return a\n\n\nrun(1)\n')
        self.put('b.lua', 'function M.run(a)\n\tif a then\n\t\treturn 1\n\tend\nend\n\nM.run(2)\n')
        out = self.run_tool('code-find', 'run')[1]
        self.assertIn('--- a.py:1-5', out)
        self.assertIn('--- b.lua:1-5', out)
        self.assertIn('2 definition(s), 2 use(s)', out)

    def test_member_of_one_class(self):
        self.put('a.js', 'class Wolf {\n  update() {\n    this.howl()\n  }\n}\nclass Bird {\n  update() {\n    this.fly()\n  }\n}\n')
        out = self.run_tool('code-find', 'Wolf.update')[1]
        self.assertIn('howl', out)
        self.assertNotIn('fly', out)

    def test_calls_are_not_definitions(self):
        self.put('a.js', 'go(1)\nif (go(2)) {\n}\nconst x = { go }\n')
        self.assertIn('0 definition(s), 3 use(s)', self.run_tool('code-find', 'go')[1])

    def test_not_found(self):
        self.put('a.js', 'x\n')
        self.assertEqual(self.run_tool('code-find', 'nothing')[0], 1)


if __name__ == '__main__':
    unittest.main()
