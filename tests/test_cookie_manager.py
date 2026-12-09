import datetime
import json
import os
import tempfile
import unittest
from unittest import mock

import cookie_manager


class LoginAndGetCookiesTest(unittest.TestCase):
    def setUp(self):
        self.driver = mock.MagicMock()
        self.driver.get_cookies.return_value = [{'name': 'a', 'value': 'b'}]
        self.mocks = {}
        for name, target in [
            ('get_driver', 'cookie_manager.scraper.get_driver'),
            ('snu_login', 'cookie_manager.snulogin.snu_login'),
            ('save_cookies', 'cookie_manager.save_cookies'),
            ('heartbeat', 'cookie_manager.healthcheck.heartbeat'),
            ('clear', 'cookie_manager.login_failure.clear'),
            ('is_alerted', 'cookie_manager.login_failure.is_alerted'),
            ('logger', 'cookie_manager.logger'),
        ]:
            patcher = mock.patch(target)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.mocks['get_driver'].return_value = self.driver
        self.mocks['is_alerted'].return_value = False

    def test_raises_login_error_after_retries(self):
        self.mocks['snu_login'].side_effect = Exception('Cannot find authcode')
        with self.assertRaises(cookie_manager.LoginError) as ctx:
            cookie_manager.login_and_get_cookies()
        self.assertEqual(self.mocks['get_driver'].call_count, 3)
        self.assertEqual(str(ctx.exception.__cause__), 'Cannot find authcode')
        self.mocks['clear'].assert_not_called()

    def test_login_error_keeps_snu_server_error_text(self):
        self.mocks['snu_login'].side_effect = Exception('SNU server error')
        with self.assertRaises(cookie_manager.LoginError) as ctx:
            cookie_manager.login_and_get_cookies()
        self.assertIn('SNU server error', str(ctx.exception))

    def test_success_clears_streak(self):
        self.assertEqual(cookie_manager.login_and_get_cookies(), {'a': 'b'})
        self.mocks['clear'].assert_called_once_with()

    def test_cookie_save_error_is_not_a_login_error(self):
        self.mocks['save_cookies'].side_effect = PermissionError('cookies.json is read-only')
        with self.assertRaises(PermissionError):
            cookie_manager.login_and_get_cookies()
        self.assertEqual(self.mocks['get_driver'].call_count, 1)

    def test_heartbeat_skipped_when_alerted(self):
        self.mocks['is_alerted'].return_value = True
        cookie_manager.login_and_get_cookies()
        self.mocks['heartbeat'].assert_not_called()

    def test_heartbeat_used_for_later_login_of_the_day(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cookie_file = os.path.join(tmp.name, 'cookies.json')
        with open(cookie_file, 'w', encoding='utf-8') as f:
            json.dump({'cookies': {'a': 'b'}, 'saved_at': str(datetime.datetime.now())}, f)
        with mock.patch('cookie_manager.COOKIE_FILE', cookie_file):
            cookie_manager.login_and_get_cookies()
        self.mocks['heartbeat'].assert_called_once()


if __name__ == '__main__':
    unittest.main()
