"""Capture logcat from one explicitly selected, authorized ADB device."""
import queue
import subprocess
import threading
import time

from app.services.log_parser import ANDROID_LOG, _is_crash_start


def adb_devices():
    result = subprocess.run(["adb", "devices", "-l"], capture_output=True,
                            text=True, check=True, timeout=10)
    devices = []
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 2 and not line.startswith(("List of", "*")):
            devices.append({"serial": fields[0], "state": fields[1], "details": " ".join(fields[2:])})
    return devices


def process_names(serial):
    try:
        result = subprocess.run(["adb", "-s", serial, "shell", "ps", "-A", "-o", "PID,NAME"],
                                capture_output=True, text=True, check=True, timeout=4)
        return {pid: name for line in result.stdout.splitlines()
                if len(fields := line.split(maxsplit=1)) == 2
                for pid, name in [fields] if pid.isdigit()}
    except (OSError, subprocess.SubprocessError):
        return {}


class LogcatBatch:
    """Hold crash traces until their own stream is quiet, even with interleaved logs."""

    def __init__(self):
        self.pending = {}
        self.ready = []

    def add(self, line, now):
        match = ANDROID_LOG.fullmatch(line)
        if match:
            key = (match['pid'], match['tid'], match['tag'].strip())
            if _is_crash_start(key[2], match['message']):
                if key in self.pending:
                    self.ready.extend(self.pending.pop(key)[0])
                    self.ready.append("--------- crash boundary")
                self.pending[key] = ([line], now)
                return
            if key in self.pending and match['level'] in ('E', 'F', 'A'):
                lines, _ = self.pending[key]
                lines.append(line)
                self.pending[key] = (lines, now)
                if sum(map(len, lines)) >= 128_000:
                    self.ready.extend(self.pending.pop(key)[0])
                    self.ready.append("--------- crash boundary")
                return
        self.ready.append(line)

    def drain(self, now, force=False):
        for key, (lines, last) in list(self.pending.items()):
            if force or now - last >= 1:
                self.ready.extend(lines)
                self.ready.append("--------- crash boundary")
                del self.pending[key]
        ready, self.ready = self.ready, []
        return ready


class AdbCapture:
    def __init__(self, publish):
        self.publish = publish
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None
        self.serial = None
        self.state = "idle"
        self.error = None
        self.lines_sent = 0
        self.process = None

    def status(self):
        with self.lock:
            return {"serial": self.serial, "state": self.state, "error": self.error,
                    "lines_sent": self.lines_sent}

    def start(self, serial):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise RuntimeError("Stop the active capture before starting another.")
            if not any(d['serial'] == serial and d['state'] == 'device' for d in adb_devices()):
                raise ValueError("Select an authorized, connected ADB device.")
            self.serial = serial
            self.error = None
            self.lines_sent = 0
            self.state = "starting"
            self.stop_event.clear()
            self.thread = threading.Thread(target=self._run, args=(serial,), daemon=True)
            self.thread.start()
        return self.status()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.state = "stopping"
                if self.process and self.process.poll() is None:
                    self.process.terminate()
                thread = self.thread
            else:
                thread = None
        if thread:
            thread.join(timeout=8)
        return self.status()

    def _send(self, serial, lines, names):
        if lines:
            self.publish({"service": f"adb:{serial}", "logs": lines,
                          "device": serial, "processes": names})
            with self.lock:
                self.lines_sent += sum(not line.startswith("---------") for line in lines)

    def _run(self, serial):
        process = None
        batch = LogcatBatch()
        names = {}
        try:
            # -T 1 starts at the latest entry, then follows live output.
            process = subprocess.Popen(["adb", "-s", serial, "logcat", "-b", "all", "-v",
                                        "threadtime", "-v", "year", "-T", "1"],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            with self.lock:
                self.process = process
                self.state = "streaming" if not self.stop_event.is_set() else "stopping"
            names = process_names(serial)
            next_refresh = time.monotonic() + 10
            next_send = time.monotonic() + 0.5
            incoming = queue.Queue(maxsize=4096)

            def read_stdout():
                for line in iter(process.stdout.readline, b""):
                    while not self.stop_event.is_set():
                        try:
                            incoming.put(line, timeout=0.25)
                            break
                        except queue.Full:
                            continue
                    if self.stop_event.is_set():
                        return
                while not self.stop_event.is_set():
                    try:
                        incoming.put(None, timeout=0.25)
                        return
                    except queue.Full:
                        continue

            reader = threading.Thread(target=read_stdout, daemon=True)
            reader.start()
            try:
                while not self.stop_event.is_set():
                    try:
                        line = incoming.get(timeout=0.25)
                    except queue.Empty:
                        line = b""
                    if line is None:
                        break
                    now = time.monotonic()
                    if line:
                        batch.add(line.decode("utf-8", errors="replace").rstrip("\r\n"), now)
                    if now >= next_refresh:
                        names = process_names(serial)
                        next_refresh = now + 10
                    if now >= next_send or len(batch.ready) >= 500:
                        self._send(serial, batch.drain(now), names)
                        next_send = now + 0.5
                while not incoming.empty():
                    line = incoming.get_nowait()
                    if line:
                        batch.add(line.decode("utf-8", errors="replace").rstrip("\r\n"), time.monotonic())
            finally:
                requested_stop = self.stop_event.is_set()
                self.stop_event.set()
                if process.poll() is None:
                    process.terminate()
                reader.join(timeout=3)
            self._send(serial, batch.drain(time.monotonic(), force=True), names)
            if not requested_stop:
                raise RuntimeError("ADB logcat ended. Check the device connection and start capture again.")
            with self.lock:
                self.state = "idle"
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.error = str(exc)
        finally:
            if process:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                process.stdout.close()
            with self.lock:
                self.process = None
