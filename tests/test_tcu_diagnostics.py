import unittest
import subprocess
import sys
import threading
from unittest.mock import patch

from app.services.adb_capture import AdbCapture, LogcatBatch, adb_devices
from app.services.log_parser import parse_logs
from app.services.tcu_analysis import analyze, fingerprint, classify, add_language_model
from app.services.tcu_metadata import device_service


class TcuDiagnosticsTests(unittest.TestCase):
    def test_devices_include_unauthorized(self):
        with patch('app.services.adb_capture.subprocess.run') as run:
            run.return_value.stdout = 'List of devices attached\nTCU123 device product:tcu\nTCU456 unauthorized\n'
            self.assertEqual([d['state'] for d in adb_devices()], ['device', 'unauthorized'])

    def test_live_batch_holds_crash_across_flushes(self):
        batch = LogcatBatch()
        batch.add('2026-12-18 10:20:30.123  30  30 E AndroidRuntime: FATAL EXCEPTION: main', 1)
        batch.add('2026-12-18 10:20:30.124  40  40 W Modem: DNS timeout', 1.1)
        self.assertEqual(len(parse_logs(batch.drain(1.3))), 1)
        batch.add('2026-12-18 10:20:30.125  30  30 E AndroidRuntime: Process: com.example.tcu, PID: 30', 1.4)
        self.assertEqual(batch.drain(2), [])
        batch.add('2026-12-18 10:20:30.126  30  30 E AndroidRuntime: java.lang.NullPointerException', 2.1)
        traces = parse_logs(batch.drain(3.2))
        self.assertEqual(len(traces), 1)
        self.assertIn('NullPointerException', traces[0]['message'])
        self.assertEqual(device_service('TCU123', traces[0]['message'], {}), 'adb:TCU123/com.example.tcu')

    def test_capture_stream_publishes_and_stops(self):
        published = []
        received = threading.Event()

        def publish(payload):
            published.append(payload)
            received.set()

        real_popen = subprocess.Popen
        script = ("import time; print('2026-12-18 10:20:30.123  30  30 I Modem: connected', "
                  "flush=True); time.sleep(30)")

        def fake_adb(*args, **kwargs):
            return real_popen([sys.executable, '-c', script], **kwargs)

        capture = AdbCapture(publish)
        with patch('app.services.adb_capture.adb_devices', return_value=[{'serial': 'TCU123', 'state': 'device'}]), \
             patch('app.services.adb_capture.process_names', return_value={'30': 'com.example.modem'}), \
             patch('app.services.adb_capture.subprocess.Popen', side_effect=fake_adb):
            try:
                capture.start('TCU123')
                self.assertTrue(received.wait(10), capture.status())
                self.assertEqual(published[0]['device'], 'TCU123')
                event = parse_logs(published[0]['logs'])[0]
                self.assertEqual(event['log_level'], 'INFO')
                self.assertEqual(device_service('TCU123', event['message'], published[0]['processes']),
                                 'adb:TCU123/com.example.modem')
            finally:
                capture.stop()
        self.assertEqual(capture.status()['state'], 'idle')

    def test_language_model_is_optional_and_uses_evidence(self):
        result = {'category': 'Java/Kotlin crash', 'suspected_issue': 'Inspect stack',
                  'signature': 'RuntimeException', 'evidence': [{'id': 11, 'message': 'java.lang.RuntimeException'}],
                  'cross_application_evidence': [], 'following_evidence': [], 'anomaly_event_ids': [],
                  'ai_analysis': None, 'ai_status': 'Optional language model not configured.'}
        with patch.dict('os.environ', {}, clear=True):
            self.assertIsNone(add_language_model(dict(result))['ai_analysis'])
        try:
            import requests
        except ImportError:
            self.skipTest('requests dependency not installed')
        with patch.dict('os.environ', {'TCU_AI_ENDPOINT': 'http://localhost:11434/v1/chat/completions',
                                      'TCU_AI_MODEL': 'test-model'}, clear=True), patch('requests.post') as post:
            post.return_value.json.return_value = {'choices': [{'message': {'content': 'Inspect event 11'}}]}
            diagnosed = add_language_model(dict(result))
            self.assertEqual(diagnosed['ai_analysis'], 'Inspect event 11')
            self.assertIn('RuntimeException', post.call_args.kwargs['json']['messages'][1]['content'])
            post.side_effect = requests.ConnectionError('Unavailable')
            self.assertIn('failed', add_language_model(dict(result))['ai_status'])

    def test_process_resolution(self):
        message = 'Connectivity (pid=123, tid=456): DNS timeout'
        self.assertEqual(device_service('TCU123', message, {'123': 'com.example.modem'}), 'adb:TCU123/com.example.modem')
        self.assertEqual(device_service('TCU123', message, {}), 'adb:TCU123/pid-123')

    def test_evidence_and_recurrence(self):
        target = {'id': 3, 'timestamp': '2026-12-18T10:20:30', 'service': 'adb:TCU123/app', 'level': 'ERROR',
                  'message': 'AndroidRuntime (pid=10, tid=10): FATAL EXCEPTION: main\njava.lang.NullPointerException\n    at com.example.Main.run(Main.java:42)'}
        previous = {**target, 'id': 1, 'timestamp': '2026-12-18T10:20:28', 'service': 'adb:TCU123/modem', 'message': 'Modem (pid=20, tid=20): DNS timeout'}
        repeat = {**target, 'id': 2, 'timestamp': '2026-12-18T10:20:29', 'message': target['message'].replace('pid=10', 'pid=12')}
        result = analyze(target, [previous, repeat, target])
        self.assertEqual(result['category'], 'Java/Kotlin crash')
        self.assertEqual(result['occurrences_in_window'], 2)
        self.assertEqual(result['cross_application_evidence'][0]['id'], 1)
        self.assertEqual(fingerprint(target['message']), fingerprint(repeat['message']))
        self.assertIsNone(result['ai_analysis'])
        self.assertEqual(classify(previous['message'])[0], 'Connectivity failure')


if __name__ == '__main__':
    unittest.main()
