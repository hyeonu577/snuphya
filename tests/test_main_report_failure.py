import datetime
import unittest
from unittest import mock

import cookie_manager
import main
from login_failure import FailureStatus

T = datetime.datetime(2026, 12, 9, 10, 0)


class ReportFailureTest(unittest.TestCase):
    def setUp(self):
        self.mocks = {}
        for name, target in [
            ('ping_fail', 'main.healthcheck.ping_fail'),
            ('ping_success', 'main.healthcheck.ping_success'),
            ('record_failure', 'main.login_failure.record_failure'),
        ]:
            patcher = mock.patch(target)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def test_login_failure_within_hour_pings_success(self):
        self.mocks['record_failure'].return_value = FailureStatus(13, False)
        with self.assertLogs('snuphya', level='WARNING') as logs:
            main.report_failure(cookie_manager.LoginError('Cannot find authcode'), T)
        self.mocks['ping_success'].assert_called_once()
        body = self.mocks['ping_success'].call_args.args[0]
        self.assertTrue(body.startswith('login failing for 13 min, alerting at 60 min'))
        self.assertIn('Cannot find authcode', body)
        self.mocks['ping_fail'].assert_not_called()
        self.assertIn('login failing for 13 min, alerting at 60 min', logs.output[0])

    def test_login_failure_after_hour_pings_fail(self):
        self.mocks['record_failure'].return_value = FailureStatus(61, True)
        main.report_failure(cookie_manager.LoginError('Cannot find authcode'), T)
        self.mocks['ping_fail'].assert_called_once()
        self.mocks['ping_success'].assert_not_called()

    def test_other_error_pings_fail_without_streak(self):
        main.report_failure(RuntimeError('boom'), T)
        self.mocks['ping_fail'].assert_called_once()
        self.mocks['record_failure'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
