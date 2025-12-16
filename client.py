import paho.mqtt.client as mqtt
import ssl

# MQTT Broker settings
BROKER = "Replace with your AWS broker address"  
PORT = 8883  # Secure MQTT port
TOPIC = "esp32/pub"

# Certificate paths - update these paths to your certificate locations
CA_CERT = "./rootCA.pem"
CLIENT_CERT = "./cert.crt"
CLIENT_KEY = "./private.key"


# Callback when client connects to broker
def on_connect(client:mqtt.Client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT Broker!")
        client.subscribe(TOPIC)
        print(f"Subscribed to topic: {TOPIC}")
    else:
        print(f"Failed to connect, return code {rc}")

# Callback when message is received
def on_message(client, userdata, msg):
    print(f"Topic: {msg.topic}")
    print(f"Message: {msg.payload.decode()}")
    print("-" * 40)

# Callback for connection issues
def on_disconnect(client, userdata, rc):
    if rc != 0:
        print(f"Unexpected disconnection. Return code: {rc}")

# Create MQTT client
client = mqtt.Client()

# Attach callbacks
client.on_connect = on_connect
client.on_message = on_message
client.on_disconnect = on_disconnect

# Configure TLS/SSL
try:
    client.tls_set(
        ca_certs=CA_CERT,
        certfile=CLIENT_CERT,
        keyfile=CLIENT_KEY,
        cert_reqs=ssl.CERT_REQUIRED,
        tls_version=ssl.PROTOCOL_TLSv1_2
    )
    print("TLS/SSL configured successfully")
except Exception as e:
    print(f"Error configuring TLS: {e}")
    exit(1)

# Connect to broker
print(f"Connecting to broker: {BROKER}...")
try:
    client.connect(BROKER, PORT, 60)
    
    # Start loop to process callbacks
    print("Listening for messages... (Press Ctrl+C to exit)")
    client.loop_forever()
except Exception as e:
    print(f"Connection error: {e}")
    exit(1)
