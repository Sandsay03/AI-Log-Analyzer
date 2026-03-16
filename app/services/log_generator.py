import random
import time
import requests
from datetime import datetime
from app.services.kafka_producer import send_log

# Simulated log generator for testing purposes
services = [
    "auth-service",
    "payment-service",
    "order-service",
    "notification-service"
]

messages = {
    "INFO": [
        "User login success",
        "Request processed",
        "Cache updated",
        "Order placed successfully"
    ],
    "WARNING": [
        "CPU usage high",
        "Disk space running low",
        "Slow database response"
    ],
    "ERROR": [
        "Database connection failed",
        "Payment transaction failed",
        "Service unavailable",
        "Timeout error"
    ]
}

# Log levels
levels = ["INFO", "WARNING", "ERROR"]

# Function to generate a random log entry
def generate_log():

    level = random.choice(levels)

    message = random.choice(messages[level])

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    log = f"{timestamp} {level} {message}"

    return log

# Main function to start generating logs and sending to API
def start_log_generator():

    while True:

        service = random.choice(services)

        logs = [generate_log() for _ in range(random.randint(1, 3))]

        for log in logs:
            print(f"Generated log for {service}: {log}")
        kafka_message = {
            "service": service,
            "logs": logs
        }

        try:

            send_log(kafka_message)

            print(f"Sent logs for {service} to API")

        except Exception as e:

            print("Failed to send logs:", e)

        time.sleep(5)