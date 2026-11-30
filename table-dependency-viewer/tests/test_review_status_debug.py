import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'review_status_debug.sh'
CODE = SCRIPT.read_text().split("python -c '\n", 1)[1].split("\n' \"$REVIEW_MODE\"", 1)[0]
DONE, RUNNING, MISSING = 'a' * 32, 'b' * 32, 'c' * 32


class ReviewStatusDebugTests(unittest.TestCase):
    def run_diagnostic(self, mode, jobs):
        class Opener:
            def open(self, request, timeout):
                if request.full_url.endswith('/auth/login'):
                    return io.StringIO(json.dumps({'access_token': 'TEST_TOKEN_ONLY'}))
                job = request.full_url.rsplit('/', 1)[-1]
                if job == MISSING:
                    raise HTTPError(request.full_url, 404, 'not found', {}, io.BytesIO(b'{}'))
                if job == DONE:
                    body = {'job_id': job, 'status': 'completed', 'current_target': 'dds.finished',
                            'result': {'status': 'warning', 'mr': {'iid': 1, 'web_url': 'https://git.example/mr/1'}}}
                else:
                    body = {'job_id': job, 'status': 'running', 'current_target': 'dds.waiting',
                            'last_event': {'stage': 'running_file'}}
                return io.StringIO(json.dumps(body))
        output = io.StringIO()
        with patch.object(sys, 'argv', ['debug', mode, *jobs]), patch.object(sys, 'stdin', io.StringIO('reader@example.invalid\0TEST_PASSWORD_ONLY')), patch('urllib.request.build_opener', return_value=Opener()), contextlib.redirect_stdout(output):
            exec(compile(CODE, str(SCRIPT), 'exec'), {'__name__': '__main__'})
        result = output.getvalue()
        self.assertNotIn('TEST_PASSWORD_ONLY', result)
        self.assertNotIn('TEST_TOKEN_ONLY', result)
        return result

    def test_scan_finds_running_job_among_completed_and_missing(self):
        output = self.run_diagnostic('--scan', [DONE, RUNNING, MISSING])
        self.assertIn('АКТИВНЫЕ ПРОВЕРКИ: 1', output)
        active = json.loads(output.split('АКТИВНЫЕ ПРОВЕРКИ: 1\n', 1)[1].split('\nEmail инициатора', 1)[0])
        self.assertEqual([item['job_id'] for item in active], [RUNNING])
        self.assertIn('not_found', output)
        self.assertIn('https://git.example/mr/1', output)

    def test_single_job_mode_keeps_full_progress(self):
        output = self.run_diagnostic(RUNNING, [RUNNING])
        self.assertIn('"stage": "running_file"', output)
        self.assertIn('"current_target": "dds.waiting"', output)
        self.assertNotIn('АКТИВНЫЕ ПРОВЕРКИ:', output)

    def test_no_active_runs_is_explicit(self):
        self.assertIn('АКТИВНЫЕ ПРОВЕРКИ: 0', self.run_diagnostic('--scan', [DONE]))

    def test_old_job_is_not_hardcoded(self):
        self.assertNotIn('1158ace7b363465f9f40c191c1314deb', SCRIPT.read_text())
