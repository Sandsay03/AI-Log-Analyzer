import re
from datetime import datetime


SERVICE_LOG = re.compile(
    r"(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) "
    r"(?P<level>INFO|ERROR|WARNING) (?P<message>.*)"
)

# Android's adb logcat -v threadtime format, with the optional year modifier.
ANDROID_LOG = re.compile(
    r"(?P<timestamp>(?:\d{4}-)?\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{1,6})"
    r"\s+(?P<pid>\d+)\s+(?P<tid>\d+)\s+(?P<level>[VDIWEFA])"
    r"\s+(?P<tag>[^:]+): ?(?P<message>.*)"
)

ANDROID_LEVELS = {
    "V": "VERBOSE",
    "D": "DEBUG",
    "I": "INFO",
    "W": "WARNING",
    "E": "ERROR",
    "F": "ERROR",
    "A": "ERROR",
}


def _parse_timestamp(timestamp):
    if len(timestamp.split(" ", 1)[0]) == 5:
        timestamp = f"{datetime.now().year}-{timestamp}"
    date_format = "%Y-%m-%d %H:%M:%S"
    if "." in timestamp:
        date_format += ".%f"
    return datetime.strptime(timestamp, date_format)


def _parse_line(line):
    match = SERVICE_LOG.fullmatch(line)
    if match:
        try:
            return {
                "timestamp": _parse_timestamp(match["timestamp"]),
                "log_level": match["level"],
                "message": match["message"],
            }, None, match["message"]
        except ValueError:
            return None, None, None

    match = ANDROID_LOG.fullmatch(line)
    if match:
        try:
            timestamp = _parse_timestamp(match["timestamp"])
        except ValueError:
            return None, None, None

        tag = match["tag"].strip()
        message = match["message"]
        level = ANDROID_LEVELS[match["level"]]
        key = (match["pid"], match["tid"], tag)
        return {
            "timestamp": timestamp,
            "log_level": level,
            "message": f"{tag} (pid={match['pid']}, tid={match['tid']}): {message}",
        }, key, message

    return None, None, None


def _is_crash_start(tag, message):
    return (
        tag == "AndroidRuntime" and message.startswith("FATAL EXCEPTION:")
        or tag == "DEBUG" and message.startswith("*** ***")
    )


def _is_stack_continuation(line):
    return line.startswith((" ", "\t", "Caused by:", "Suppressed:"))


def parse_logs(logs):
    """Parse a batch of service messages or Android logcat lines into events.

    Android crash headers and their following lines are grouped by PID, TID
    and tag, so interleaved messages from other processes stay separate.
    """
    events = []
    active_crashes = {}
    last_event = None

    for log in logs:
        for line in log.splitlines():
            if line.startswith("---------"):
                active_crashes.clear()
                last_event = None
                continue
            if not line.strip():
                last_event = None
                continue

            event, key, message = _parse_line(line)
            if event is None:
                if last_event is not None and _is_stack_continuation(line):
                    last_event["message"] += "\n" + line
                else:
                    last_event = None
                continue

            if key is not None:
                if event["log_level"] == "ERROR" and _is_crash_start(key[2], message):
                    active_crashes[key] = event
                elif key in active_crashes and event["log_level"] == "ERROR":
                    last_event = active_crashes[key]
                    last_event["message"] += "\n" + message
                    continue
                else:
                    active_crashes.pop(key, None)

            events.append(event)
            last_event = event

    return events


def parse_log(log_line):
    events = parse_logs([log_line])
    return events[0] if events else None
