"""Exercise the running local API, Kafka worker and database without an ADB device."""
from datetime import datetime, timedelta
import time
from uuid import uuid4

import requests

BASE = 'http://127.0.0.1:8000'


def request(method, path, **kwargs):
    response = requests.request(method, BASE + path, timeout=30, **kwargs)
    response.raise_for_status()
    return response


def main():
    serial = f'demo-{uuid4().hex[:8]}'
    now = datetime.now()
    stamp = lambda offset: (now + timedelta(seconds=offset)).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
    system_service = f'adb:{serial}/com.example.modem'
    crash_service = f'adb:{serial}/com.example.tcu'
    service_log = f'test-service-{serial}'
    request('GET', '/')
    assert 'TCU Diagnostics' in request('GET', '/tcu/dashboard').text
    request('POST', '/logs/upload', json={
        'service': service_log,
        'logs': [f'{now:%Y-%m-%d %H:%M:%S} ERROR smoke-test service failure'],
    })
    request('POST', '/logs/upload', json={
        'service': system_service,
        'logs': [f'{stamp(-30+i)}  20  20 I Modem: heartbeat state {i % 4}' for i in range(22)]
                + [f'{stamp(-2)}  20  20 W Modem: DNS timeout'],
    })
    request('POST', '/logs/upload', json={
        'service': crash_service,
        'logs': [f'{stamp(0)}  30  30 E AndroidRuntime: FATAL EXCEPTION: main',
                 f'{stamp(0)}  30  30 E AndroidRuntime: Process: com.example.tcu, PID: 30',
                 f'{stamp(0)}  30  30 E AndroidRuntime: java.lang.NullPointerException',
                 f'{stamp(0)}  30  30 E AndroidRuntime:     at com.example.Main.run(Main.java:42)'],
    })
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        events = request('GET', '/tcu/logs', params={'serial': serial}).json()
        legacy = request('GET', '/logs/', params={'service': service_log, 'level': 'ERROR'}).json()
        if len(events) >= 24 and legacy:
            break
        time.sleep(1)
    else:
        raise RuntimeError('Timed out waiting for logs. Check that Kafka and the consumer worker are running.')
    crashes = request('GET', '/tcu/logs', params={'serial': serial, 'level': 'ERROR',
                      'application': 'com.example.tcu', 'tag': 'AndroidRuntime', 'pid': '30', 'search': 'NullPointerException'}).json()
    assert len(events) == 24, events
    assert len(crashes) == 1 and 'Main.java:42' in crashes[0]['message'], crashes
    summary = request('GET', '/tcu/summary', params={'serial': serial}).json()
    assert summary['levels'] == {'INFO': 22, 'WARNING': 1, 'ERROR': 1}, summary
    result = request('POST', '/tcu/analyze', json={'event_id': crashes[0]['id']}).json()
    assert result['category'] == 'Java/Kotlin crash', result
    assert any('DNS timeout' in row['message'] for row in result['cross_application_evidence']), result
    assert result['ml_status'].startswith('Local TF-IDF'), result['ml_status']
    assert serial in request('GET', '/tcu/sources').json()
    print('PASS: upload, Kafka consumption, PostgreSQL, dashboard, filters, summary, correlation and local anomaly detection.')
    print(f'Open {BASE}/tcu/dashboard and refresh devices. Select stored source {serial}.')


if __name__ == '__main__':
    try:
        main()
    except requests.RequestException as exc:
        raise SystemExit(f"FAIL: API request failed: {exc}. Check that the API is running at {BASE}.") from exc
    except (AssertionError, RuntimeError) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
