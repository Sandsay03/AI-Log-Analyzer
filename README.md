# AI Log Analyzer

A Python log analytics and TCU diagnostics platform using FastAPI, Apache Kafka,
PostgreSQL and scikit-learn. It accepts backend service logs and Android Logcat
logs, stores structured events, and provides a live diagnostics dashboard with
crash classification, cross-application correlation and optional language-model
assistance.

## Supported logs and features

- Backend service logs with timestamps and `INFO`, `WARNING` or `ERROR` levels.
- Android Logcat `threadtime` logs, including Java/Kotlin stack traces, native
  `DEBUG` crash dumps, and logged ANR, connectivity and IPC failures.
- Live ADB capture from an authorized TCU, per-device and per-application filtering,
  multiline crash grouping, error recurrence and anomaly detection.
- REST API, web dashboard, error counts, retention cleanup and error-spike alerts.

```mermaid
flowchart LR
    A[ADB / Logcat] --> B[FastAPI]
    L[Service or exported logs] --> B
    B --> C[Kafka]
    C --> D[Consumer and parser]
    D --> E[PostgreSQL]
    E --> F[Dashboard and analytics]
    F --> G[Evidence and optional AI analysis]
```

## 1. Prerequisites

- Python 3.10 or newer (Python 3.12 recommended)
- Docker Engine or Docker Desktop, with Docker Compose v2
- Git
- Android SDK Platform Tools (`adb` on PATH) for live capture; optional for testing
  uploaded logs

Run the Python application on the workstation with ADB. Docker Compose provides the
Kafka and PostgreSQL infrastructure.

## 2. Clone and install

```bash
git clone https://github.com/Sandsay03/AI-Log-Analyzer.git
cd AI-Log-Analyzer
python -m venv .venv
```

Activate the virtual environment.

Linux/macOS:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies and run the automated tests:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## 3. Start the infrastructure

```bash
docker compose up -d --wait
docker compose ps
```

Both services should be healthy. Kafka uses `localhost:9092`, and PostgreSQL uses
`localhost:5432` with the local demo credentials `postgres` / `1234` and database
`postgres`. PostgreSQL data persists in the Compose volume.

If you use an existing PostgreSQL instance, start only Kafka with
`docker compose up -d --wait kafka` and set `DATABASE_URL` to that instance's
SQLAlchemy connection URL. For a different Compose password, set
`POSTGRES_PASSWORD` before starting PostgreSQL and set the corresponding
`DATABASE_URL` in both Python terminals. The default settings are for local
workstation development. `KAFKA_BOOTSTRAP_SERVERS` can also override the default.

## 4. Start the Python services

In terminal 1 (activate the virtual environment first):

```bash
python run.py
```

Keep the API running. It automatically creates the database table on startup.
Open the Swagger API documentation at <http://127.0.0.1:8000/docs>.

In terminal 2 (activate the same virtual environment):

```bash
python -m app.workers.log_worker
```

Keep the consumer running so Kafka messages are parsed and saved to PostgreSQL.
The worker commits offsets after storing a batch. It uses the `ai-log-analyzer`
consumer group, which initially reads from the beginning of the topic and may
replay a retained batch if interrupted between database storage and offset commit.

Open the [TCU Diagnostics dashboard](http://127.0.0.1:8000/tcu/dashboard).

## 5. Test without a TCU

The unit tests work without a real device or running Kafka/PostgreSQL:

```bash
python -m unittest discover -s tests -v
```

With both Python services and Docker infrastructure running, use a third terminal
(with the virtual environment active) for the end-to-end smoke test:

```bash
python scripts/smoke_test.py
```

Expected output begins with `PASS`. The script uploads one synthetic backend
error and synthetic TCU events consisting of 22 informational records, one modem
warning and one Java crash with a grouped stack trace. It checks the API, worker,
database, dashboard delivery, filters, severity counts, cross-application
correlation and local anomaly scoring. It does not send logs to a language model.

Refresh devices on the dashboard and select the printed `demo-...` stored source.
Filter for `ERROR`, select the Java crash and choose **Analyze evidence** to
inspect its stack trace and preceding modem warning. Each run creates a distinct
synthetic source to avoid mixing sample data with real TCU logs.

You can also test manually through Swagger using `POST /logs/upload`:

```json
{
  "service": "example-service",
  "logs": [
    "2026-12-18 10:20:30 ERROR Database connection failed"
  ]
}
```

For manual testing, replace the example timestamp with the current date and time.
After the consumer processes the message, retrieve it at
`GET /logs/?level=ERROR&service=example-service`.

## 6. Test with a real TCU over ADB

1. Connect and authorize your TCU using USB or your existing ADB connection.
2. Run `adb devices -l`. The device should have the state `device`.
3. On the dashboard, choose **Refresh devices**, select the TCU and choose
   **Start capture**. The application follows all Logcat buffers from the latest
   available entry.
4. Reproduce the issue on your TCU. Ensure events appear on the dashboard and
   filter by application, tag, PID, severity or message content.
5. Select an error or warning to inspect the trace and choose **Analyze evidence**.
6. Choose **Stop capture** when finished. Stored logs remain accessible by choosing
   the stored source, even after disconnecting the TCU.

One live capture is supported per API process. If the device disconnects, reconnect
it, refresh devices and restart capture. App attribution uses crash process names
and `adb shell ps`; a process that exits before identification may be shown as
`pid-<number>`. Live capture requires no corrective actions on the device.

### Upload an existing crash log

Collect the crash buffer using ADB:

```bash
adb logcat -b crash -d -v threadtime -v year > android-crash.log
```

Upload the file as a JSON body through `POST /logs/upload`, for example from Python:

```python
from pathlib import Path
import requests

response = requests.post(
    "http://127.0.0.1:8000/logs/upload",
    json={
        "service": "com.example.app",
        "logs": [Path("android-crash.log").read_text(encoding="utf-8")],
    },
    timeout=30,
)
response.raise_for_status()
```

Use `GET /logs/?level=ERROR&service=com.example.app` to retrieve the stored crashes.
To inspect imported logs through the TCU dashboard, use a service name formatted
`adb:<device-or-import-name>/<application-name>` when uploading.
Include all lines of a crash in the same request. Yearless Logcat timestamps use
the server's current year. Standalone ANR trace and native tombstone files and
symbolication of obfuscated stack frames require further processing.

## 7. Evidence analysis and AI (optional language model)

The dashboard's **Analyze evidence** uses known failure patterns, error fingerprints
and a two-minute event correlation window. TF-IDF and Isolation Forest locally
score unusual messages when at least 20 preceding events are available. This
analysis runs without an external model or API key.

For natural-language root cause hypotheses, configure an OpenAI-compatible
chat-completions endpoint and model before starting the API. Example for an existing
local inference server on port 11434 (replace the model name):

Linux/macOS:

```bash
export TCU_AI_ENDPOINT=http://127.0.0.1:11434/v1/chat/completions
export TCU_AI_MODEL=your-installed-model-name
# export TCU_AI_API_KEY=your-api-key  # only for endpoints requiring authentication
python run.py
```

Windows PowerShell:

```powershell
$env:TCU_AI_ENDPOINT = "http://127.0.0.1:11434/v1/chat/completions"
$env:TCU_AI_MODEL = "your-installed-model-name"
python run.py
```

Select a stored error and choose **Ask configured AI model**. Selected and
correlated log excerpts are sent to that configured endpoint only on this explicit
request. Use a local inference server when logs must remain on the workstation.
Use the resulting hypotheses and event IDs to investigate the issue; verify
inferences using the underlying log evidence.

## API reference

| Method and path | Purpose |
|---|---|
| `POST /logs/upload` | Upload service or Android logs |
| `GET /logs/` | Retrieve logs with optional severity and service filters |
| `GET /analytics/summary` | Total log, error and warning counts |
| `GET /analytics/top-errors` | Most frequent exact error messages |
| `GET /tcu/dashboard` | TCU diagnostics visualization |
| `GET /tcu/devices` | Discover ADB devices |
| `GET /tcu/sources` | Discover stored TCU sources |
| `POST /tcu/capture/start` | Start capture (`{"serial":"device-serial"}`) |
| `GET /tcu/capture` | Current capture status |
| `POST /tcu/capture/stop` | Stop capture |
| `GET /tcu/logs?serial=device-serial` | Query filtered TCU logs |
| `GET /tcu/summary?serial=device-serial` | Severity counts and applications |
| `POST /tcu/analyze` | Evidence and optional AI (`{"event_id":123,"use_language_model":false}`) |

## Retention and optional demo generator

TCU events of all severities are retained for seven days from ingestion. Ordinary
service `INFO`, `DEBUG` and `VERBOSE` entries are removed by cleanup; service
`WARNING` and `ERROR` events older than seven days are also removed. Cleanup runs
after every 100 stored events. The alert worker reports high error rates locally.

Simulated service logs are disabled by default. Set `ENABLE_SIMULATED_LOGS=1` before
starting the API to enable the original simulated log generator.

## Stop and troubleshoot

Stop the API and consumer with Ctrl+C, then stop the Docker services:

```bash
docker compose down
```

- Database connection error: check `docker compose ps`, verify port 5432 and the
  configured PostgreSQL credentials, and restart the API.
- Kafka connection error: inspect `docker compose logs kafka` and make sure broker
  port 9092 is available.
- Empty dashboard: start the consumer in a separate terminal and confirm the
  selected device or stored source and active filters.
- ADB unauthorized/offline: authorize or reconnect the TCU and refresh devices.
- AI response unavailable: verify that the configured inference endpoint and
  model are running. Basic evidence analysis remains available.

The API and dashboard use the local binding (`127.0.0.1`) by default. The ADB control
endpoints have no remote authentication, so keep them on the local development
workstation. The included Dockerfile can build the Python application separately;
the host Python workflow described above is the supported setup for connecting ADB.
