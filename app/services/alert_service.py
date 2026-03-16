from app.database.db import SessionLocal
from app.database.models import Log
from datetime import datetime, timedelta, timezone

# Error spike detection
ERROR_THRESHOLD = 10

def check_error_spike():

    db = SessionLocal()

    one_minute_ago = datetime.now(timezone.utc) - timedelta(minutes=1)

    error_count = db.query(Log).filter(
        Log.log_level == "ERROR",
        Log.created_at >= one_minute_ago
    ).count()

    db.close()

    if error_count > ERROR_THRESHOLD:
        trigger_alert(error_count)

# Function to trigger an alert (for demonstration, we just print it)
def trigger_alert(count):

    print("🚨 ALERT: High error rate detected!")
    print(f"{count} errors occurred in the last minute")