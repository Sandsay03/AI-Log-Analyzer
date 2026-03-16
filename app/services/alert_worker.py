import time
from app.services.alert_service import check_error_spike

# Alert worker to check for error spikes and trigger alerts
def start_alert_worker():

    while True:

        check_error_spike()

        time.sleep(30)