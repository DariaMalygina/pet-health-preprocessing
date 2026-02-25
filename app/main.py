from app.mqtt_client import start_mqtt, collector
import threading


def frame_loop():
    while True:
        collector.read_frame()


def main():
    threading.Thread(target=start_mqtt, daemon=True).start()
    frame_loop()

if __name__ == "__main__":
        main()