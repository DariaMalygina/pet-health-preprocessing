import json
import paho.mqtt.client as mqtt

from app.clip_collector import ClipCollector
from app.config import settings

collector = ClipCollector(
    settings.MAIN_RTSP_URL,
    camera_name="cat_cam"
)

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT")
        client.subscribe("frigate/events")
    else:
        print(f"Failed to connect. Code: {rc}")

def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        after = payload.get("after")

        if not after:
            return

        if after.get("label") != "cat":
            return

        bbox = after.get("box")
        event_id = after.get("id")

        if bbox:
            collector.update_bbox(
                bbox=bbox,
                event_id=event_id
            )

    except Exception as e:
        print(f"MQTT error: {e}")

def start_mqtt():
    client = mqtt.Client()

    if settings.MQTT_USER:
        client.username_pw_set(
            settings.MQTT_USER,
            settings.MQTT_PASSWORD
        )

    client.on_connect = on_connect
    client.on_message = on_message

    client.connect(
        settings.MQTT_HOST,
        settings.MQTT_PORT,
        60
    )

    client.loop_forever()