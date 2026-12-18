from datetime import timedelta
from pathlib import Path
import subprocess

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func

from app.database.db import SessionLocal
from app.database.models import Log
from app.services.adb_capture import AdbCapture, adb_devices
from app.services.kafka_producer import send_log
from app.services.tcu_analysis import analyze, add_language_model, classify
from app.services.tcu_metadata import metadata

router = APIRouter(prefix='/tcu', tags=['TCU diagnostics'])
capture = AdbCapture(send_log)


class CaptureRequest(BaseModel):
    serial: str


class AnalysisRequest(BaseModel):
    event_id: int
    use_language_model: bool = False


def serialize(row):
    fields = metadata(row.message)
    return {'id': row.id, 'timestamp': row.timestamp.isoformat(), 'service': row.service,
            'level': row.log_level, 'message': row.message, 'tag': fields['tag'],
            'pid': fields['pid'], 'tid': fields['tid'],
            'category': classify(row.message)[0] if row.log_level in ('ERROR', 'WARNING') else None}


def on_device(query, serial):
    return query.filter(Log.service.startswith(f'adb:{serial}/', autoescape=True))


@router.get('/dashboard', include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).resolve().parents[1] / 'static' / 'tcu.html')


@router.get('/devices')
def devices():
    try:
        return adb_devices()
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, f'ADB unavailable: {exc}') from exc


@router.get('/sources')
def stored_sources():
    with SessionLocal() as db:
        services = db.query(Log.service).filter(Log.service.startswith('adb:')).distinct().all()
        return sorted({service[0].removeprefix('adb:').split('/', 1)[0] for service in services if '/' in service[0]})


@router.get('/capture')
def capture_status():
    return capture.status()


@router.post('/capture/start')
def start_capture(request: CaptureRequest):
    try:
        return capture.start(request.serial)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, f'ADB unavailable: {exc}') from exc


@router.post('/capture/stop')
def stop_capture():
    return capture.stop()


@router.get('/logs')
def live_logs(serial: str, level: str = '', application: str = '', tag: str = '',
              pid: str = '', search: str = '', after_id: int = 0,
              limit: int = Query(100, ge=1, le=500)):
    with SessionLocal() as db:
        query = on_device(db.query(Log), serial)
        if level:
            query = query.filter(Log.log_level == level)
        if application:
            query = query.filter(Log.service == f'adb:{serial}/{application}')
        if tag:
            query = query.filter(Log.message.startswith(f'{tag} (pid=', autoescape=True))
        if pid:
            query = query.filter(Log.message.contains(f'(pid={pid}, tid=', autoescape=True))
        if search:
            query = query.filter(Log.message.icontains(search, autoescape=True))
        if after_id:
            rows = query.filter(Log.id > after_id).order_by(Log.id).limit(limit).all()
        else:
            rows = list(reversed(query.order_by(Log.id.desc()).limit(limit).all()))
        return [serialize(row) for row in rows]


@router.get('/summary')
def summary(serial: str):
    with SessionLocal() as db:
        rows = on_device(db.query(Log.log_level, func.count(Log.id)), serial).group_by(Log.log_level).all()
        apps = on_device(db.query(Log.service).distinct(), serial).order_by(Log.service).all()
        return {'levels': dict(rows), 'applications': [app[0].split('/', 1)[1] for app in apps]}


@router.post('/analyze')
def diagnose(request: AnalysisRequest):
    with SessionLocal() as db:
        target = db.get(Log, request.event_id)
        if not target or not target.service.startswith('adb:'):
            raise HTTPException(404, 'TCU event not found.')
        serial = target.service.removeprefix('adb:').split('/', 1)[0]
        query = on_device(db.query(Log), serial)
        before = query.filter(Log.timestamp >= target.timestamp - timedelta(minutes=2), Log.id != target.id,
                              Log.timestamp <= target.timestamp).order_by(Log.timestamp.desc(), Log.id.desc()).limit(200).all()
        after = query.filter(Log.timestamp > target.timestamp, Log.timestamp <= target.timestamp + timedelta(minutes=2)).order_by(Log.timestamp, Log.id).limit(100).all()
        result = analyze(serialize(target), [serialize(row) for row in reversed(before)] + [serialize(target)] + [serialize(row) for row in after])
    return add_language_model(result) if request.use_language_model else result
