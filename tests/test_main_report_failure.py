import datetime
import io
import unittest
from unittest import mock

import cookie_manager
import main
from login_failure import FailureStatus

T = datetime.datetime(2026, 12, 9, 10, 0)
NOTE = 'login failing for 13 min, alerting at 60 min'


class ReportFailureTest(unittest.TestCase):
    def setUp(self):
        self.mocks = {}
        for name, target in [
            ('ping_fail', 'main.healthcheck.ping_fail'),
            ('ping_success', 'main.healthcheck.ping_success'),
            ('record_failure', 'main.login_failure.record_failure'),
            ('is_alerted', 'main.login_failure.is_alerted'),
            ('clear', 'main.login_failure.clear'),
        ]:
            patcher = mock.patch(target)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.mocks['is_alerted'].return_value = False
        self.console = io.StringIO()
        patcher = mock.patch.object(main.stream_handler, 'stream', self.console)
        patcher.start()
        self.addCleanup(patcher.stop)
        main.log_collector.flush_lines()

    def test_login_failure_within_hour_pings_success(self):
        self.mocks['record_failure'].return_value = FailureStatus(13, False)
        main.report_failure(cookie_manager.LoginError('Cannot find authcode'), T)
        self.mocks['ping_success'].assert_called_once()
        body = self.mocks['ping_success'].call_args.args[0]
        self.assertTrue(body.startswith(NOTE))
        self.assertEqual(body.count(NOTE), 1)
        self.assertIn('Cannot find authcode', body)
        self.mocks['ping_fail'].assert_not_called()
        self.assertIn(NOTE, self.console.getvalue())

    def test_login_failure_after_hour_pings_fail(self):
        self.mocks['record_failure'].return_value = FailureStatus(61, True)
        main.report_failure(cookie_manager.LoginError('Cannot find authcode'), T)
        self.mocks['ping_fail'].assert_called_once()
        body = self.mocks['ping_fail'].call_args.args[0]
        self.assertIn('LoginError: Cannot find authcode', body)
        self.mocks['ping_success'].assert_not_called()

    def test_streak_error_falls_back_to_fail(self):
        self.mocks['record_failure'].side_effect = OSError('read-only file system')
        main.report_failure(cookie_manager.LoginError('Cannot find authcode'), T)
        self.mocks['ping_fail'].assert_called_once()
        self.mocks['ping_success'].assert_not_called()

    def test_other_error_pings_fail_without_streak(self):
        main.report_failure(RuntimeError('boom'), T)
        self.mocks['ping_fail'].assert_called_once()
        self.mocks['record_failure'].assert_not_called()

    def test_snu_server_error_pings_success_without_streak(self):
        main.report_failure(cookie_manager.LoginError('SNU server error'), T)
        self.mocks['ping_success'].assert_called_once()
        self.mocks['ping_fail'].assert_not_called()
        self.mocks['record_failure'].assert_not_called()

    def test_snu_server_error_keeps_alerted_check_down(self):
        self.mocks['is_alerted'].return_value = True
        main.report_failure(cookie_manager.LoginError('SNU server error'), T)
        self.mocks['ping_success'].assert_not_called()
        self.mocks['ping_fail'].assert_not_called()

    def test_successful_run_clears_streak(self):
        main.report_success()
        self.mocks['clear'].assert_called_once_with()
        self.mocks['ping_success'].assert_called_once()


if __name__ == '__main__':
    unittest.main()
