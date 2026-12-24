import unittest
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2

import batch


def make_message(text='1. 요약', stop_reason='end_turn'):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type='thinking', thinking=''),
                 SimpleNamespace(type='text', text=text)])


class SummarizeNowTest(unittest.TestCase):
    def setUp(self):
        self.announcement = {'hash': 'abc', 'title': 'TA 모집', 'body': '본문'}
        patcher = mock.patch('batch.get_anthropic_client')
        self.create = patcher.start().return_value.messages.create
        self.addCleanup(patcher.stop)

    def test_returns_summary_text(self):
        self.create.return_value = make_message('1. 조교를 모집합니다.')
        self.assertEqual(batch.summarize_now(self.announcement), '1. 조교를 모집합니다.')

    def test_sends_the_same_request_as_the_batch(self):
        self.create.return_value = make_message()
        batch.summarize_now(self.announcement)
        sent = dict(self.create.call_args.kwargs)
        sent.pop('timeout')
        self.assertEqual(sent, batch.generate_batch_request(self.announcement)['params'])

    def test_unfinished_response_gives_error_text(self):
        self.create.return_value = make_message('1. 잘린', stop_reason='max_tokens')
        self.assertEqual(batch.summarize_now(self.announcement), '요약 중 오류 발생')

    def test_api_error_gives_error_text(self):
        self.create.side_effect = anthropic.APIConnectionError(
            request=httpx2.Request('POST', 'https://api.anthropic.com/v1/messages'))
        self.assertEqual(batch.summarize_now(self.announcement), '요약 중 오류 발생')


if __name__ == '__main__':
    unittest.main()
