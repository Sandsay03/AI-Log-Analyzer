from kafka import KafkaConsumer
import json

from app.database.db import SessionLocal
from app.database.models import Log
from app.services.log_parser import parse_log
from app.services.log_cleanup import cleanup_logs

# Global counter to track number of processed logs
log_counter = 0

# Kafka consumer setup
consumer = KafkaConsumer(
    'logs_topic',
    bootstrap_servers='localhost:9092',
    value_deserializer=lambda v: json.loads(v.decode('utf-8'))
)

def receive_log():
    global log_counter
    
    print("Log Worker started, waiting for messages...")

    for logs in consumer:
        log_data = logs.value
        service = log_data.get("service")
        print("RAW MESSAGE FROM KAFKA:", log_data)

        if "logs" in log_data:
            for log_line in log_data["logs"]:
                process_single_log(service, log_line)
                log_counter += 1

# Run cleanup every 100 logs
        if log_counter >= 100:
            cleanup_logs()
            log_counter = 0

# Process single log line and save to database
def process_single_log(service, log_line):

    parsed = parse_log(log_line)

    if parsed:
        db = SessionLocal()
        db_log = Log(
            timestamp=parsed["timestamp"],
            service=service,
            log_level=parsed["log_level"],
            message=parsed["message"]
        )
        db.add(db_log)
        db.commit()
        db.close()


if __name__ == "__main__":
    try:

        receive_log()

    except KeyboardInterrupt:
        print("\nWorker stopped manually.")