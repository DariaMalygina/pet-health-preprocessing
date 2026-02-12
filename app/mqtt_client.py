import json
import paho.mqtt.client as mqtt

from app.config import settings


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT")
        client.subscribe("frigate/events")
    else:
        print(f"Failed to connect to MQTT. Code: {rc}")


def on_message(client, userdata, msg):
    try:
        payload_raw = msg.payload.decode()
        payload = json.loads(payload_raw)

        print(f"Received: {payload}")

        # Здесь позже будет:
        # segmenter.handle(payload)

    except json.JSONDecodeError:
        print("Received invalid JSON payload")
    except Exception as e:
        print(f"Error processing message: {e}")


def start_mqtt():
    client = mqtt.Client()

    # если будет авторизация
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