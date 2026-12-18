import re

HEADER = re.compile(r"(?P<tag>.*?) \(pid=(?P<pid>\d+), tid=(?P<tid>\d+)\): (?P<body>.*)")
PROCESS = re.compile(r"(?:^|\n)Process: ([^,\n]+), PID: \d+")
NATIVE_PROCESS = re.compile(r">>> ([^<\n]+) <<<")
ANR_PROCESS = re.compile(r"\bANR in ([\w.:-]+)")


def metadata(message):
    header = HEADER.match(message)
    return header.groupdict() if header else {"tag": None, "pid": None, "tid": None, "body": message}


def device_service(device, message, processes):
    fields = metadata(message)
    reported = PROCESS.search(message) or NATIVE_PROCESS.search(message) or ANR_PROCESS.search(message)
    app = reported[1].strip() if reported else processes.get(fields["pid"])
    return f"adb:{device}/{app or 'pid-' + (fields['pid'] or 'unknown')}"
