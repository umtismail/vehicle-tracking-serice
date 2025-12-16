# mqtt_to_socketio.py
from flask import Flask
from flask_cors import CORS
from flask_socketio import SocketIO
import paho.mqtt.client as mqtt
import json
import threading
import ssl

# =====================
# Flask & Socket.IO
# =====================
app = Flask(__name__)
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# =====================
# MQTT Ayarları
# =====================
MQTT_BROKER = "Replace with your AWS broker address"
MQTT_PORT = 8883
MQTT_TOPIC = "esp32/pub"

CA_CERT = "./rootCA.pem"
CLIENT_CERT = "./cert.crt"
CLIENT_KEY = "./private.key"

# =====================
# MQTT Callbacks
# =====================
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("MQTT Connected!")
        client.subscribe(MQTT_TOPIC)
        print(f"Subscribed to topic: {MQTT_TOPIC}")
    else:
        print(f"MQTT connection failed with code {rc}")

def on_message(client, userdata, msg):
    payload = msg.payload.decode()
    try:
        data = json.loads(payload)
        lat = float(data.get('latitude', 0))
        lng = float(data.get('longitude', 0))
        vehicle_id = data.get('id', 'unknown')
        route_id=data.get("route_id")
        status = 'V' if data.get('fix_quality', 0) > 0 else 'D'

        # Log
        print(f"MQTT -> Socket.IO: {vehicle_id} {lat},{lng}")

        # Socket.IO emit
        socketio.emit('vehicle_update', {
            'id': vehicle_id,
            'lat': lat,
            'lng': lng,
            'status': status,
            'route_id':route_id
        })
    except Exception as e:
        print(f"Error parsing MQTT message: {e}")

# =====================
# MQTT Client
# =====================
mqtt_client = mqtt.Client()
mqtt_client.tls_set(ca_certs=CA_CERT,
                    certfile=CLIENT_CERT,
                    keyfile=CLIENT_KEY,
                    tls_version=ssl.PROTOCOL_TLSv1_2)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)

# Start MQTT loop in background
threading.Thread(target=mqtt_client.loop_forever, daemon=True).start()

# =====================
# Test Route
# =====================
@app.route('/')
def index():
    return "MQTT to Socket.IO bridge is running"

# =====================
# Run Flask-SocketIO
# =====================
if __name__ == '__main__':
    print("Starting Flask + Socket.IO server on port 5000...")
    socketio.run(app, host='0.0.0.0', port=5000)

