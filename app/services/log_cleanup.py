from app.database.db import SessionLocal
from app.database.models import Log
from datetime import datetime, timedelta

# Log cleanup service to delete old logs and manage storage
def cleanup_logs():

    db = SessionLocal()

    print("Running log cleanup...")

# Delete INFO logs 
    deleted_info = db.query(Log).filter(Log.log_level == "INFO").delete()

# Delete WARNING & ERROR logs older than 7 days.
    seven_days_ago = datetime.utcnow() - timedelta(days=7)

    deleted_old_logs = (
        db.query(Log)
        .filter(
            Log.log_level.in_(["WARNING", "ERROR"]),
            Log.timestamp < seven_days_ago
        )
        .delete()
    )

    db.commit()
    db.close()

    print(f"Deleted {deleted_info} INFO logs")
    print(f"Deleted {deleted_old_logs} old WARNING/ERROR logs")

if __name__ == "__main__":
    cleanup_logs()