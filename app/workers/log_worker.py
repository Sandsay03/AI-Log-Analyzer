from kafka import KafkaConsumer
import json
import os

from app.database.db import SessionLocal
from app.database.models import Log
from app.services.log_parser import parse_logs
from app.services.log_cleanup import cleanup_logs
from app.services.tcu_metadata import device_service

# Global counter to track number of processed logs
log_counter = 0

# Kafka consumer setup
consumer = KafkaConsumer(
    'logs_topic',
    bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
    group_id="ai-log-analyzer",
    auto_offset_reset="earliest",
    enable_auto_commit=False,
    value_deserializer=lambda v: json.loads(v.decode('utf-8'))
)

def receive_log():
    global log_counter
    
    print("Log Worker started, waiting for messages...")

    for logs in consumer:
        log_data = logs.value
        service = log_data.get("service")

        log_lines = log_data.get("logs")
        if log_lines is None and "message" in log_data:
            # Accept Kafka messages sent by older versions of the upload API.
            log_lines = [log_data["message"]]
        if log_lines is not None:
            log_counter += process_logs(service, log_lines, log_data.get("device"), log_data.get("processes", {}))

        # Commit only after the database transaction succeeds.
        consumer.commit()

        # Run cleanup every 100 stored events.
        if log_counter >= 100:
            cleanup_logs()
            log_counter = 0


# Process the whole batch so multiline crashes become a single database row.
def process_logs(service, log_lines, device=None, processes=None):
    parsed_logs = parse_logs(log_lines)
    if not parsed_logs:
        return 0

    with SessionLocal() as db:
        for parsed in parsed_logs:
            db.add(Log(
                timestamp=parsed["timestamp"],
                service=device_service(device, parsed["message"], processes or {}) if device else service,
                log_level=parsed["log_level"],
                message=parsed["message"]
            ))
        db.commit()

    return len(parsed_logs)


def process_single_log(service, log_line):
    return process_logs(service, [log_line])


if __name__ == "__main__":
    try:

        receive_log()

    except KeyboardInterrupt:
        print("\nWorker stopped manually.")
    finally:
        consumer.close()