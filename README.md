# Pet Health – Preprocessing Service

## What is this?

Part of the Pet Health pipeline for monitoring cat behavior and generating veterinary reports. 
This service captures video clips triggered by real-time cat detection events and transforms them into structured datasets for training a YOLOv8 scratching detection model.

---

## What It Does

- Connects to RTSP stream
- Subscribes to `frigate/events` via MQTT
- Records video clips when a cat is detected
- Saves full-frame videos to `/app/dataset`
- Uses prebuffer and postbuffer to avoid losing frames
- Videos are later converted into annotated frames for model training.

---

## Architecture

    RTSP Camera
       ↓
    Frigate (cat detection)
       ↓ MQTT (frigate/events)
    Preprocessing Service
       ↓
    dataset/*.mp4

---

## Dataset Goal

Target dataset for first iteration:

- ~100 scratching images  
- ~100 non-scratching images  
- Diverse angles, lighting
- Especially include non-scratching poses similar to scratching  
- 75% train / 25% test split

---

## Configuration

Environment variables:

    MQTT_HOST=
    MQTT_PORT=
    MQTT_USER=
    MQTT_PASSWORD=
    SUB_RTSP_URL=

---

## Run

    docker-compose up --build

---

## Next Steps

- Extract frames from clips  
- Annotate dataset (e.g., CVAT)  
- Train multiple YOLOv8n 
- Evaluate on test videos  
- Define scratch-event heuristic

---

## Status
 
Current stage: dataset collection for YOLOv8 training.