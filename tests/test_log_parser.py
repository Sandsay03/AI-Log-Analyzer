import unittest
from datetime import datetime

from app.services.log_parser import parse_log, parse_logs


class LogParserTests(unittest.TestCase):
    def test_existing_service_log(self):
        self.assertEqual(parse_log("2026-12-18 10:20:30 ERROR Database connection failed"), {
            "timestamp": datetime(2026, 12, 18, 10, 20, 30),
            "log_level": "ERROR",
            "message": "Database connection failed",
        })

    def test_android_crash_with_interleaved_logs(self):
        logs = [
            "--------- beginning of crash",
            "2026-12-18 10:20:30.123  1234  1234 E AndroidRuntime: FATAL EXCEPTION: main",
            "2026-12-18 10:20:30.124  1234  1234 E AndroidRuntime: Process: com.example.app, PID: 1234",
            "2026-12-18 10:20:30.125  9999  9999 W Other: unrelated warning",
            "2026-12-18 10:20:30.126  1234  1234 E AndroidRuntime: java.lang.NullPointerException",
            "2026-12-18 10:20:30.127  1234  1234 E AndroidRuntime:     at com.example.MainActivity.onCreate(MainActivity.java:42)",
            "2026-12-18 10:20:30.128  1234  1234 E AndroidRuntime: Caused by: java.lang.IllegalStateException",
            "2026-12-18 10:20:30.129  1234  1234 E AndroidRuntime: FATAL EXCEPTION: worker",
            "2026-12-18 10:20:30.130  1234  1234 E AndroidRuntime: java.lang.RuntimeException",
        ]
        events = parse_logs(logs)
        self.assertEqual(len(events), 3)
        self.assertEqual(events[0]["timestamp"], datetime(2026, 12, 18, 10, 20, 30, 123000))
        self.assertEqual([event["log_level"] for event in events], ["ERROR", "WARNING", "ERROR"])
        self.assertIn("Process: com.example.app, PID: 1234", events[0]["message"])
        self.assertIn("MainActivity.java:42", events[0]["message"])
        self.assertIn("Caused by: java.lang.IllegalStateException", events[0]["message"])
        self.assertIn("FATAL EXCEPTION: worker", events[2]["message"])

    def test_yearless_android_priorities(self):
        for priority, level in [("V", "VERBOSE"), ("D", "DEBUG"), ("I", "INFO"),
                                ("W", "WARNING"), ("E", "ERROR"), ("F", "ERROR"), ("A", "ERROR")]:
            with self.subTest(priority=priority):
                event = parse_log(f"12-18 10:20:30.123  123  456 {priority} MyTag: sample")
                self.assertEqual(event["timestamp"].year, datetime.now().year)
                self.assertEqual(event["log_level"], level)
                self.assertEqual(event["message"], "MyTag (pid=123, tid=456): sample")

    def test_native_logcat_dump(self):
        dump = "\n".join([
            "2026-12-18 10:20:30.123  100  200 F DEBUG   : *** *** ***",
            "2026-12-18 10:20:30.124  100  200 F DEBUG   : signal 11 (SIGSEGV)",
            "2026-12-18 10:20:30.125  100  200 F DEBUG   : backtrace:",
            "2026-12-18 10:20:30.126  100  200 F DEBUG   :     #00 pc 00001234 libexample.so",
        ])
        events = parse_logs([dump])
        self.assertEqual(len(events), 1)
        self.assertIn("SIGSEGV", events[0]["message"])
        self.assertIn("libexample.so", events[0]["message"])

    def test_unprefixed_stack_trace_continuation(self):
        event = parse_log("2026-12-18 10:20:30 ERROR java.lang.RuntimeException\n"
                          "    at com.example.MainActivity(MainActivity.java:42)")
        self.assertIn("MainActivity.java:42", event["message"])

    def test_malformed_log_does_not_abort_batch(self):
        self.assertIsNone(parse_log("2026-99-18 10:20:30 ERROR invalid timestamp"))
        self.assertIsNone(parse_log("unsupported log"))
        events = parse_logs(["2026-99-18 10:20:30.123  123  456 E Tag: invalid",
                             "2026-12-18 10:20:30 INFO healthy"])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["message"], "healthy")


if __name__ == "__main__":
    unittest.main()
