"""Exercise the CI range validator against fabricated local Git history only."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'check-scan-range.sh'


class ScanRangeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Synthetic Fixture')
        self.git('config', 'user.email', 'synthetic@example.test')
        self.base = self.commit('base')
        self.head = self.commit('head')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True, stderr=subprocess.STDOUT).strip()

    def commit(self, label):
        self.git('commit', '--allow-empty', '-qm', label)
        return self.git('rev-parse', 'HEAD')

    def check_range(self, event, base, head):
        output = self.root / 'outputs'
        output.unlink(missing_ok=True)
        env = {**os.environ, 'EVENT_NAME': event, 'EVENT_BASE': base, 'EVENT_HEAD': head, 'GITHUB_OUTPUT': str(output)}
        result = subprocess.run(['bash', str(SCRIPT)], cwd=self.repo, env=env, text=True, capture_output=True, timeout=5)
        return result, output.read_text() if output.exists() else ''

    def test_push_uses_previous_commit(self):
        result, output = self.check_range('push', self.base, self.head)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output, f'base={self.base}\nhead={self.head}\n')

    def test_diverged_pull_request_scans_from_common_ancestor(self):
        self.git('checkout', '-qb', 'base-branch', self.base)
        advanced_base = self.commit('base advanced')
        self.git('checkout', '-q', 'main')
        result, output = self.check_range('pull_request', advanced_base, self.head)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output, f'base={self.base}\nhead={self.head}\n')
        rejected, output = self.check_range('push', advanced_base, self.head)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(output, '')

    def test_invalid_missing_same_or_mismatched_sha_fail_closed(self):
        cases = [('push', '0'*40, self.head), ('push', 'f'*40, self.head),
                 ('push', self.head, self.head), ('push', self.head, self.base),
                 ('push', 'not-a-sha', self.head), ('unsupported', self.base, self.head)]
        for event, base, head in cases:
            with self.subTest(event=event, base=base, head=head):
                result, output = self.check_range(event, base, head)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(output, '')

    def test_pr_whose_head_is_already_in_base_has_no_range(self):
        advanced = self.commit('base advanced')
        self.git('checkout', '-q', self.head)
        result, output = self.check_range('pull_request', advanced, self.head)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output, '')


if __name__ == '__main__':
    unittest.main()
