import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import http_bench


class FakeResponse:
    def __init__(self, events):
        self.events = events

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        for event in self.events:
            if isinstance(event, bytes):
                yield event
            else:
                yield ('data: ' + json.dumps(event) + '\n\n').encode()
        yield b'data: [DONE]\n\n'


def successful_events():
    return [
        {'choices': [{'delta': {'reasoning_content': 'think'}, 'finish_reason': None}]},
        {'choices': [{'delta': {'content': 'answer'}, 'finish_reason': 'stop'}]},
        {'choices': [], 'usage': {'prompt_tokens': 131072, 'completion_tokens': 2,
                                  'prompt_tokens_details': {'cached_tokens': 0}}},
    ]


class DrafterRequestTest(unittest.TestCase):
    def test_explicit_drafter_is_sent_and_recorded(self):
        captured = {}

        def open_request(request, timeout):
            captured['request'] = request
            return FakeResponse(successful_events())

        with tempfile.TemporaryDirectory() as directory, patch(
                'http_bench.urllib.request.urlopen', side_effect=open_request):
            result = http_bench.request(
                'http://127.0.0.1:18080', 'model', 'prompt', 'result.json', 256, 30,
                Path(directory), reasoning_effort='medium', drafter='off')

        body = json.loads(captured['request'].data)
        self.assertEqual(body['drafter'], 'off')
        self.assertEqual(body['reasoning_effort'], 'medium')
        self.assertEqual(body['chat_template_kwargs'],
                         {'enable_thinking': True, 'preserve_thinking': True})
        self.assertEqual(result['requested_drafter'], 'off')
        self.assertEqual(result['finish_reason'], 'stop')

    def test_halogen_serial_drafter_and_absent_cache_are_supported(self):
        captured = {}

        def open_request(request, timeout):
            captured['request'] = request
            events = successful_events()
            events[-1]['usage'].pop('prompt_tokens_details')
            return FakeResponse(events)

        with tempfile.TemporaryDirectory() as directory, patch(
                'http_bench.urllib.request.urlopen', side_effect=open_request):
            result = http_bench.request(
                'http://127.0.0.1:18083', 'halogen-qwen4-35b-a3b', 'prompt', 'result.json',
                256, 30, Path(directory), reasoning_effort='medium', drafter='serial')

        body = json.loads(captured['request'].data)
        self.assertEqual(body['drafter'], 'serial')
        self.assertEqual(result['cached_tokens'], 0)
        self.assertEqual(result['finish_reason'], 'stop')

    def test_cli_accepts_halogen_serial_drafter(self):
        result = {
            'prompt_tokens': 131094,
            'http_error': None,
        }
        argv = [
            'http_bench.py', '--base', 'http://127.0.0.1:18083',
            '--model', 'halogen-qwen4-35b-a3b', '--prompt',
            str(Path(http_bench.ROOT / 'campaign' / 'prompt_rsa_128k.txt')),
            '--out', 'result.json', '--reasoning-effort', 'medium',
            '--drafter', 'serial', '--output-dir', tempfile.gettempdir(),
        ]
        with patch('sys.argv', argv), patch('http_bench.request', return_value=result) as request:
            try:
                returncode = http_bench.main()
            except SystemExit as exc:
                returncode = exc.code

        self.assertEqual(returncode, 0)
        self.assertEqual(request.call_args.kwargs['drafter'], 'serial')


class OverallDeadlineTest(unittest.TestCase):
    def test_keepalive_events_cannot_extend_the_request_deadline(self):
        def open_request(request, timeout):
            return FakeResponse([
                {'choices': [{'delta': {'reasoning_content': 'first'}, 'finish_reason': None}]},
                b'data: {"choices": [], "strix": {"keepalive": true}}\n\n',
                b'data: {"choices": [], "strix": {"keepalive": true}}\n\n',
            ])

        with tempfile.TemporaryDirectory() as directory, patch(
                'http_bench.urllib.request.urlopen', side_effect=open_request), patch(
                'http_bench.time.time', side_effect=[100.0, 100.1, 111.0, 111.1, 111.2]):
            result = http_bench.request(
                'http://127.0.0.1:18080', 'model', 'prompt', 'result.json', 256, 10,
                Path(directory), reasoning_effort='medium')
            saved = json.loads((Path(directory) / 'result.json').read_text())

        self.assertIn('Overall request deadline exceeded: 10 seconds', result['http_error'])
        self.assertIsNone(result['prompt_tokens'])
        self.assertEqual(saved['http_error'], result['http_error'])


if __name__ == '__main__':
    unittest.main()
