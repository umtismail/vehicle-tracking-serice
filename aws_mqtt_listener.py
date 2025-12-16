import paho.mqtt.client as mqtt
from pymongo import MongoClient
from datetime import datetime
import json
import ssl

# MongoDB bağlantısı
mongo = MongoClient("mongodb://localhost:27017")
db = mongo.vehicle_tracking
positions_col = db.vehicle

# AWS MQTT
MQTT_BROKER = "Replace with your AWS broker address"
MQTT_PORT = 8883
MQTT_TOPIC = "esp32/pub"  # ESP32 topic

CA_CERT = "./rootCA.pem"
CLIENT_CERT = "./cert.crt"
CLIENT_KEY = "./private.key"

# MQTT bağlantı callback
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("AWS MQTT connected successfully")
        client.subscribe(MQTT_TOPIC)
        print(f"Subscribed to topic: {MQTT_TOPIC}")
    else:
        print(f"Failed to connect, return code: {rc}")

# MQTT mesaj callback
def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        print("Received data:", data)
        
        # MongoDB kaydı
        positions_col.insert_one({
            "vehicle_id": data.get("id"),
            "lat": float(data.get("latitude", 0)),
            "lng": float(data.get("longitude", 0)),
            "speed_knots": float(data.get("speed_knots", 0)),
            "track_angle": float(data.get("track_angle", 0)),
            "status": data.get("status"),
            "ts": datetime.utcnow()
        })
        print("Data saved to MongoDB")
    except Exception as e:
        print("Error processing message:", e)

# MQTT client
client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message

# TLS ayarları
client.tls_set(
    ca_certs=CA_CERT,
    certfile=CLIENT_CERT,
    keyfile=CLIENT_KEY,
    cert_reqs=ssl.CERT_REQUIRED,
    tls_version=ssl.PROTOCOL_TLSv1_2
)

# Broker bağlantısı
try:
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    print("Listening for messages... (Ctrl+C to exit)")
    client.loop_forever()
except Exception as e:
    print("Connection error:", e)
