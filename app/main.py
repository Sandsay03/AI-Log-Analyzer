from fastapi import FastAPI
from app.routers import logs, analytics, tcu
import os
from app.database.db import engine
from app.database.models import Base
from app.services.log_generator import start_log_generator
import threading
from app.services.alert_worker import start_alert_worker

# Create database tables
Base.metadata.create_all(bind=engine)

# Create FastAPI app
app = FastAPI(title="AI Log Analyzer")

# Include routers
app.include_router(logs.router)
app.include_router(analytics.router)
app.include_router(tcu.router)

# Start log generator on startup
@app.on_event("startup")
def startup_generator():

    if os.getenv("ENABLE_SIMULATED_LOGS", "0") == "1":
        thread = threading.Thread(target=start_log_generator, daemon=True)
        thread.start()

# Home route
@app.get("/")
def home():
    return {"message": "AI Log Analyzer Running"}


# Start alert worker on startup
@app.on_event("startup")
def start_workers():

    import threading

    thread = threading.Thread(target=start_alert_worker)

    thread.daemon = True

    thread.start()



@app.on_event("shutdown")
def stop_capture():
    tcu.capture.stop()
