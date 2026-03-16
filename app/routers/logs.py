from app.database.models import Log
from fastapi import APIRouter
from app.schemas.log_schema import LogInput
from app.services.log_parser import parse_log
from app.database.models import Log
from app.database.db import SessionLocal
from app.services.kafka_producer import send_log

# Logs router for receiving and querying logs
router = APIRouter(prefix="/logs", tags=["logs"])

# @router.post("/upload")

# def upload_logs(data: LogInput):

#     db = SessionLocal()

#     parsed_logs = []

#     for log in data.logs:
#         parsed = parse_log(log)

#         if parsed:
#             db_log = Log(
#                 timestamp=parsed["timestamp"],
#                 service=data.service,
#                 log_level=parsed["log_level"],
#                 message=parsed["message"]
#             )
#             db.add(db_log)
#             parsed_logs.append(parsed)
#     db.commit()
#     db.close()
#     return {
#         "status": "success",
#         "parsed_logs": parsed_logs
#     }

# Get logs with optional filtering
@router.get("/")
def get_logs(level: str = None, service: str = None):

    db = SessionLocal()

    query = db.query(Log)

    if level:
        query = query.filter(Log.log_level == level)

    if service:
        query = query.filter(Log.service == service)

    logs = query.limit(50).all()

    db.close()

    result = []

    for log in logs:
        result.append({
            "timestamp": log.timestamp,
            "service": log.service,
                "level": log.log_level,
            "message": log.message
        })

    return result


# Upload logs to Kafka
@router.post("/upload")
def upload_log(payload: LogInput):

    for log in payload.logs:
        send_log({
            "service": payload.service,
            "message": log
        })

    return {"status": "logs sent to kafka"}