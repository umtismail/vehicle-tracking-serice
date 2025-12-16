from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO
from pymongo import MongoClient
from bson.objectid import ObjectId
from datetime import datetime, timedelta
import paho.mqtt.client as mqtt
import threading
import ssl
import json

# =====================
# Flask & Socket.IO
# =====================
app = Flask(__name__)
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# =====================
# MongoDB
# =====================
mongo = MongoClient("mongodb://localhost:27017")
db = mongo.vehicle_tracking

vehicles_col = db.vehicle
routes_col = db.routes
trips_col = db.vehicle_trips  # her trip tek belge, positions listesi burada

# =====================
# Flask API
# =====================
@app.route("/api/routes")
def get_routes():
    return jsonify([{**r, "_id": str(r["_id"])} for r in routes_col.find()])

@app.route("/api/routes", methods=["POST"])
def save_route():
    data = request.json
    name = data.get("name")
    points = data.get("points", [])

    if not name or not points:
        return jsonify({"error": "Name ve points gerekli"}), 400

    last_route = routes_col.find_one(sort=[("route_id", -1)])
    next_id = 0
    if last_route and "route_id" in last_route:
        next_id = int(last_route["route_id"]) + 1

    route_doc = {
        "route_id": next_id,
        "name": name,
        "points": points,
        "created_at": datetime.utcnow()
    }

    routes_col.insert_one(route_doc)
    return jsonify({"status": "ok", "route_id": next_id})

@app.route("/api/vehicles")
def get_vehicles():
    return jsonify([{**v, "_id": str(v["_id"])} for v in vehicles_col.find()])

@app.route("/api/trips/start", methods=["POST"])
def start_trip():
    data = request.json
    route_id = data.get("route_id")
    try:
        route_obj_id = ObjectId(route_id)
    except:
        route_obj_id = route_id

    # Aynı gün için trip_id belirleme
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    last_trip_today = trips_col.find({
        "vehicle_id": str(data["vehicle_id"]),
        "route_id": route_obj_id,
        "start_time": {"$gte": today_start, "$lt": today_end}
    }).sort("trip_id", -1).limit(1)

    trip_id_number = 1
    last_trip_list = list(last_trip_today)
    if last_trip_list:
        last_trip = last_trip_list[0]
        trip_id_number = int(last_trip.get("trip_id", 0)) + 1

    trip = {
        "vehicle_id": str(data["vehicle_id"]),
        "route_id": route_obj_id,
        "start_time": datetime.utcnow(),
        "status": "ACTIVE",
        "positions": [],
        "trip_id": trip_id_number
    }
    trip_id = trips_col.insert_one(trip).inserted_id
    return jsonify({"trip_id": str(trip_id), "trip_number": trip_id_number})

@app.route("/api/trips/end", methods=["POST"])
def end_trip():
    trips_col.update_one(
        {"_id": ObjectId(request.json["trip_id"])},
        {"$set": {"status": "FINISHED", "end_time": datetime.utcnow()}}
    )
    return jsonify({"status": "ok"})

@app.route("/api/trips/history")
def trip_history():
    vehicle_id = request.args.get("vehicle_id")
    date = datetime.strptime(request.args.get("date"), "%Y-%m-%d")
    start = date
    end = date + timedelta(days=1)
    trips = trips_col.find({
        "vehicle_id": str(vehicle_id),
        "start_time": {"$gte": start, "$lt": end}
    })
    return jsonify([
        {
            **t,
            "_id": str(t["_id"]),
            "route_id": t.get("route_id"),
            "positions": t.get("positions", []),
            "trip_id": t.get("trip_id", 1)
        } 
        for t in trips
    ])

# =====================
# MQTT Ayarları
# =====================
MQTT_BROKER = "Replace with your AWS broker address"
MQTT_PORT = 8883
MQTT_TOPIC = "esp32/pub"
CA_CERT = "./rootCA.pem"
CLIENT_CERT = "./cert.crt"
CLIENT_KEY = "./private.key"

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("MQTT Connected!")
        client.subscribe(MQTT_TOPIC)
        print(f"Subscribed to topic: {MQTT_TOPIC}")
    else:
        print(f"MQTT connection failed with code {rc}")

def on_message(client, userdata, msg):
    try:
        payload = msg.payload.decode()
        data = json.loads(payload)

        vehicle_id = str(data.get('id', 'unknown'))
        lat = float(data.get('latitude', data.get('lat', 0)))
        lng = float(data.get('longitude', data.get('lng', 0)))
        speed = float(data.get('speed_knots', 0))
        track_angle = float(data.get('track_angle', 0))
        status = data.get("status", "D")

        if status != 'V':
            return

        route_id = data.get("route_id")
        try:
            route_obj_id = ObjectId(route_id)
        except:
            route_obj_id = route_id

        # Aktif trip bul
        trip = trips_col.find_one({
            "vehicle_id": vehicle_id,
            "route_id": route_obj_id,
            "status": "ACTIVE"
        })

        if not trip:
            # Aynı gün için trip_id belirle
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            today_end = today_start + timedelta(days=1)

            last_trip_today = trips_col.find({
                "vehicle_id": vehicle_id,
                "route_id": route_obj_id,
                "start_time": {"$gte": today_start, "$lt": today_end}
            }).sort("trip_id", -1).limit(1)

            trip_id_number = 1
            last_trip_list = list(last_trip_today)
            if last_trip_list:
                last_trip = last_trip_list[0]
                trip_id_number = int(last_trip.get("trip_id", 0)) + 1

            trip_doc = {
                "vehicle_id": vehicle_id,
                "route_id": route_obj_id,
                "start_time": datetime.utcnow(),
                "status": "ACTIVE",
                "positions": [],
                "trip_id": trip_id_number
            }
            trip_id = trips_col.insert_one(trip_doc).inserted_id
            print(f"Created new active trip for vehicle {vehicle_id} with trip_id {trip_id_number}")
        else:
            trip_id = trip["_id"]
            trip_id_number = trip.get("trip_id", 1)

        # positions listesine ekle
        trips_col.update_one(
            {"_id": trip_id},
            {"$push": {"positions": {
                "lat": lat,
                "lng": lng,
                "ts": datetime.utcnow()
            }}}
        )

        # Socket.IO ile frontend'e gönder
        socketio.emit('vehicle_update', {
            'id': vehicle_id,
            'lat': lat,
            'lng': lng,
            'speed_knots': speed,
            'track_angle': track_angle,
            'status': status,
            'route_id': route_obj_id,
            'trip_id': trip_id_number
        })

    except Exception as e:
        print("Error in MQTT callback:", e)

# =====================
# MQTT Client Başlat
# =====================
mqtt_client = mqtt.Client()
mqtt_client.tls_set(ca_certs=CA_CERT,
                    certfile=CLIENT_CERT,
                    keyfile=CLIENT_KEY,
                    tls_version=ssl.PROTOCOL_TLSv1_2)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)

threading.Thread(target=mqtt_client.loop_forever, daemon=True).start()

# =====================
# Test Route
# =====================
@app.route('/')
def index():
    return "MQTT to Socket.IO + MongoDB bridge is running"

# =====================
# Run Server
# =====================
if __name__ == '__main__':
    print("Starting Flask + Socket.IO server on port 5000...")
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
