from kafka import KafkaProducer
import json
import os

# Kafka producer setup
producer = KafkaProducer(
    bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
    max_block_ms=10000,
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)    

TOPIC_NAME = 'logs_topic'

# Send log to Kafka
def send_log(log_data: dict):
    producer.send(TOPIC_NAME, value=log_data).get(timeout=10)