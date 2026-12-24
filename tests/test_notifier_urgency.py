import unittest
from unittest import mock

import notifier
from models import AnnouncementCheck

GRAD_LINK = 'https://physics.snu.ac.kr/intranet/index.php?mid=board&bbsid=graduate&id=graduate'


def make_announcement(title='공지', link=GRAD_LINK):
    return {
        'title': title,
        'body': '본문',
        'link': link,
        'check_time': '2026-12-13 10:00',
        'view_count': 3,
    }


def make_result(recruitment=False, scholarship=False):
    return AnnouncementCheck(
        is_ta_or_proctor_recruitment=recruitment,
        is_scholarship=scholarship,
        reasoning='근거',
    )


class CheckIfUrgentTest(unittest.TestCase):
    def setUp(self):
        self.mocks = {}
        for name, target in [
            ('analyze', 'notifier.analyze_announcement_if_urgent'),
            ('summarize', 'batch.summarize_now'),
            ('email', 'notifier.send_announcement_email'),
            ('line', 'notifier.true_line.send_text'),
            ('todo', 'notifier.add_todolist'),
        ]:
            patcher = mock.patch(target)
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.mocks['summarize'].return_value = '1. 요약문'

    def run_check(self, result, announcement=None):
        announcement = announcement or make_announcement()
        self.mocks['analyze'].return_value = result
        return list(notifier.check_if_urgent([announcement]))

    def test_recruitment_is_most_important(self):
        announcement = make_announcement('TA 모집')
        handled = self.run_check(make_result(recruitment=True), announcement)
        self.assertEqual(handled, [announcement])
        subject, body, _ = self.mocks['email'].call_args.args
        self.assertEqual(subject, '[물천인트라넷][중요] TA 모집')
        self.assertIn('분류: 조교/감독관 모집', body)
        self.mocks['line'].assert_called_once()
        self.assertIn('분류: 조교/감독관 모집', self.mocks['line'].call_args.args[0])
        self.assertEqual(self.mocks['todo'].call_args.kwargs,
                         {'due_date': 'in 5 minutes', 'priority': 4})

    def test_scholarship_is_second_most_important(self):
        announcement = make_announcement('장학생 선발')
        handled = self.run_check(make_result(scholarship=True), announcement)
        self.assertEqual(handled, [announcement])
        subject, body, _ = self.mocks['email'].call_args.args
        self.assertEqual(subject, '[물천인트라넷][중요] 장학생 선발')
        self.assertIn('분류: 장학금', body)
        self.mocks['line'].assert_not_called()
        self.assertEqual(self.mocks['todo'].call_args.kwargs,
                         {'due_date': 'today', 'priority': 2})

    def test_recruitment_wins_over_scholarship(self):
        self.run_check(make_result(recruitment=True, scholarship=True))
        self.mocks['line'].assert_called_once()
        self.assertEqual(self.mocks['todo'].call_args.kwargs['priority'], 4)

    def test_recruitment_alerts_carry_the_summary(self):
        announcement = make_announcement('TA 모집')
        self.run_check(make_result(recruitment=True), announcement)
        self.mocks['summarize'].assert_called_once_with(announcement)
        self.assertTrue(self.mocks['email'].call_args.args[1].startswith('1. 요약문\n\n본문'))
        self.assertIn('1. 요약문', self.mocks['line'].call_args.args[0])
        self.assertTrue(self.mocks['todo'].call_args.args[1].startswith('1. 요약문\n\n'))

    def test_scholarship_alerts_carry_the_summary(self):
        self.run_check(make_result(scholarship=True), make_announcement('장학생 선발'))
        self.assertTrue(self.mocks['email'].call_args.args[1].startswith('1. 요약문\n\n본문'))
        self.assertTrue(self.mocks['todo'].call_args.args[1].startswith('1. 요약문\n\n'))

    def test_other_announcement_is_left_for_summary(self):
        handled = self.run_check(make_result())
        self.assertEqual(handled, [])
        self.mocks['summarize'].assert_not_called()
        self.mocks['email'].assert_not_called()
        self.mocks['line'].assert_not_called()
        self.mocks['todo'].assert_not_called()

    def test_undergraduate_only_announcement_is_not_analyzed(self):
        announcement = make_announcement(
            '학부 공지', link='https://physics.snu.ac.kr/intranet/index.php?id=undergraduate')
        handled = self.run_check(make_result(recruitment=True), announcement)
        self.assertEqual(handled, [])
        self.mocks['analyze'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
