import datetime
import json
import os
import tempfile
import unittest
from unittest import mock

import login_failure
from login_failure import FailureStatus

T = datetime.datetime(2026, 12, 9, 10, 0)


def minutes(n):
    return datetime.timedelta(minutes=n)


class LoginFailureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, 'login_failure.json')
        patcher = mock.patch('login_failure.LOGIN_FAILURE_FILE', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_state(self, data):
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f)

    def test_first_failure_starts_streak(self):
        self.assertEqual(login_failure.record_failure(T, T + minutes(13)), FailureStatus(13, False))
        self.assertTrue(os.path.exists(self.path))

    def test_streak_counts_from_first_run_start(self):
        login_failure.record_failure(T, T + minutes(13))
        status = login_failure.record_failure(T + minutes(28), T + minutes(59))
        self.assertEqual(status.minutes, 59)
        self.assertIs(status.alert, False)

    def test_alerts_at_sixty_minutes(self):
        login_failure.record_failure(T, T + minutes(13))
        login_failure.record_failure(T + minutes(28), T + minutes(59))
        status = login_failure.record_failure(T + minutes(60), T + minutes(60))
        self.assertIs(status.alert, True)
        self.assertIs(login_failure.is_alerted(T + minutes(61)), True)

    def test_alert_is_sticky(self):
        login_failure.record_failure(T, T + minutes(60))
        with mock.patch('login_failure.LOGIN_FAILURE_ALERT_MINUTES', 1000):
            status = login_failure.record_failure(T + minutes(64), T + minutes(70))
        self.assertIs(status.alert, True)

    def test_previous_day_streak_restarts(self):
        yesterday = T - datetime.timedelta(days=1)
        self.assertIs(login_failure.record_failure(yesterday, yesterday + minutes(60)).alert, True)
        self.assertIs(login_failure.is_alerted(T), False)
        self.assertEqual(login_failure.record_failure(T, T + minutes(5)), FailureStatus(5, False))

    def test_corrupt_file_is_no_streak(self):
        for content in (b'', b'{not json'):
            with self.subTest(content=content):
                with open(self.path, 'wb') as f:
                    f.write(content)
                self.assertIs(login_failure.is_alerted(T), False)
                self.assertEqual(login_failure.record_failure(T, T + minutes(1)), FailureStatus(1, False))

    def test_clear_removes_streak(self):
        login_failure.record_failure(T, T + minutes(60))
        login_failure.clear()
        self.assertIs(login_failure.is_alerted(T + minutes(61)), False)
        login_failure.clear()

    def test_same_day_streak_before_alert_is_not_alerted(self):
        login_failure.record_failure(T, T + minutes(13))
        self.assertIs(login_failure.is_alerted(T + minutes(14)), False)

    def test_timezone_aware_timestamp_is_no_streak(self):
        self.write_state({'first_failure_at': '2026-12-09T09:00:00+09:00', 'alerted': False})
        self.assertIs(login_failure.is_alerted(T), False)
        self.assertEqual(login_failure.record_failure(T, T + minutes(1)), FailureStatus(1, False))

    def test_non_bool_alerted_is_no_streak(self):
        self.write_state({'first_failure_at': (T - minutes(1)).isoformat(), 'alerted': 'false'})
        self.assertIs(login_failure.is_alerted(T), False)
        self.assertEqual(login_failure.record_failure(T, T + minutes(1)), FailureStatus(1, False))

    def test_failed_write_keeps_previous_streak(self):
        login_failure.record_failure(T, T + minutes(13))
        with mock.patch('login_failure.json.dump', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                login_failure.record_failure(T + minutes(28), T + minutes(40))
        self.assertEqual(login_failure.record_failure(T + minutes(44), T + minutes(59)), FailureStatus(59, False))
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ['login_failure.json'])

    def test_clear_ignores_os_errors(self):
        login_failure.record_failure(T, T + minutes(1))
        with mock.patch('login_failure.os.remove', side_effect=PermissionError('denied')):
            with self.assertLogs('snuphya', level='WARNING'):
                login_failure.clear()


if __name__ == '__main__':
    unittest.main()
