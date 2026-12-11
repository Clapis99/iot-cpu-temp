import json, os, time
from datetime import datetime
import paho.mqtt.client as mqtt
import pymysql

MQTT_HOST = os.getenv("MQTT_HOST", "mosquitto")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "iot/classroom/cpu_temp")
DB = dict(host=os.getenv("DB_HOST", "mysql"), user=os.getenv("DB_USER", "iot"),
          password=os.getenv("DB_PASSWORD", "iotpass"),
          database=os.getenv("DB_NAME", "iot"), autocommit=True)

def db_connect():
    while True:
        try:
            return pymysql.connect(**DB)
        except Exception as e:
            print("DB not ready, retrying:", e, flush=True)
            time.sleep(5)

conn = db_connect()

def on_connect(client, userdata, flags, reason_code, properties):
    print("Connected to MQTT broker:", reason_code, flush=True)
    client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    global conn
    try:
        data = json.loads(msg.payload.decode())
        temp = float(data["temperature"])
        device = data.get("device", "unknown")
        ts = data.get("timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    except Exception as e:
        print("Bad message:", msg.payload, e, flush=True)
        return
    try:
        conn.ping(reconnect=True)
        with conn.cursor() as cur:
            cur.execute("INSERT INTO cpu_temperature (device, temperature, measured_at) "
                        "VALUES (%s, %s, %s)", (device, temp, ts))
        print(f"Stored: {device} {temp} C at {ts}", flush=True)
    except Exception as e:
        print("DB insert failed:", e, flush=True)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message
while True:
    try:
        client.connect(MQTT_HOST, MQTT_PORT, 60)
        break
    except Exception as e:
        print("MQTT not ready, retrying:", e, flush=True)
        time.sleep(5)
client.loop_forever()
