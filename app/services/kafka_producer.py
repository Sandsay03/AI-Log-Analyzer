from kafka import KafkaProducer
import json

# Kafka producer setup
producer = KafkaProducer(
    bootstrap_servers='localhost:9092',
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)    

TOPIC_NAME = 'logs_topic'

# Send log to Kafka
def send_log(log_data: dict):
    producer.send(TOPIC_NAME, value=log_data)
    producer.flush()