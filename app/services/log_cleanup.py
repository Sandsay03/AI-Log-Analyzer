from app.database.db import SessionLocal
from app.database.models import Log
from datetime import datetime, timedelta

# Log cleanup service to delete old logs and manage storage
def cleanup_logs():

    db = SessionLocal()

    print("Running log cleanup...")

# Delete low-priority logs
    deleted_low_priority = db.query(Log).filter(
        Log.log_level.in_(["INFO", "DEBUG", "VERBOSE"]),
        ~Log.service.startswith("adb:")
    ).delete(synchronize_session=False)

# Delete WARNING & ERROR logs older than 7 days.
    seven_days_ago = datetime.utcnow() - timedelta(days=7)

    deleted_old_logs = (
        db.query(Log)
        .filter(
            ~Log.service.startswith("adb:"),
            Log.log_level.in_(["WARNING", "ERROR"]),
            Log.timestamp < seven_days_ago
        )
        .delete(synchronize_session=False)
    )

    deleted_tcu = db.query(Log).filter(
        Log.service.startswith("adb:"), Log.created_at < seven_days_ago
    ).delete(synchronize_session=False)

    db.commit()
    db.close()

    print(f"Deleted {deleted_low_priority} low-priority logs")
    print(f"Deleted {deleted_old_logs} old WARNING/ERROR logs")
    print(f"Deleted {deleted_tcu} TCU logs older than seven days")

if __name__ == "__main__":
    cleanup_logs()