from fastapi import APIRouter
from sqlalchemy import func
from app.database.db import SessionLocal
from app.database.models import Log

# Analytics router for log summaries and insights
router = APIRouter(prefix="/analytics", tags=["Analytics"])

# Get log summary
@router.get("/summary")
def get_summary():

    db = SessionLocal()

    total = db.query(func.count(Log.id)).scalar()

    errors = db.query(func.count(Log.id)).filter(Log.log_level == "ERROR").scalar()

    warnings = db.query(func.count(Log.id)).filter(Log.log_level == "WARNING").scalar()

    db.close()
    return {
        "total_logs": total,
        "errors": errors,
        "warnings": warnings,
    }

# Get top errors
@router.get("/top-errors")
def top_errors():

    db = SessionLocal()

    results = db.query(
        Log.message,
        func.count(Log.id).label("count")
    ).filter(
        Log.log_level == "ERROR"
    ).group_by(
        Log.message
    ).order_by(
        func.count(Log.id).desc()
    ).limit(5).all()

    db.close()

    return [
        {"message": r.message, "count": r.count}
        for r in results
    ]