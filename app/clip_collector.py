import cv2
import os
import time
import threading
from collections import deque

DATASET_DIR = "/app/dataset"
os.makedirs(DATASET_DIR, exist_ok=True)

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"


class ClipCollector:
    def __init__(
        self,
        rtsp_url,
        fps=10,
        clip_seconds=4,
        stride_seconds=2,
        sub_resolution=(896, 512),
        main_resolution=(2560, 1440),
        bbox_scale=1.8,
        camera_name="cat_cam"
    ):
        self.rtsp_url = rtsp_url
        self.fps = fps
        self.camera_name = camera_name

        self.clip_length = fps * clip_seconds
        self.stride_frames = fps * stride_seconds

        self.buffer = deque(maxlen=self.clip_length)

        self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        if not self.cap.isOpened():
            raise RuntimeError("Cannot open RTSP stream")

        self.scale_x = main_resolution[0] / sub_resolution[0]
        self.scale_y = main_resolution[1] / sub_resolution[1]
        self.bbox_scale = bbox_scale

        self.lock = threading.Lock()

        self.last_bbox = None
        self.clip_roi = None
        self.frames_since_last_save = 0

        # TTL — если bbox не приходит N кадров → считаем объект ушёл
        self.bbox_ttl = 0
        self.ttl_max = 100  # ~10 секунд при 10 fps

        self.object_active = False

        self.current_event_id = None
        self.window_index = 0

    # ---------------- MQTT UPDATE ----------------

    def update_bbox(self, bbox, event_id=None):
        if bbox is None:
            return

        x1, y1, x2, y2 = bbox

        x1 = int(x1 * self.scale_x)
        x2 = int(x2 * self.scale_x)
        y1 = int(y1 * self.scale_y)
        y2 = int(y2 * self.scale_y)

        with self.lock:
            self.last_bbox = (x1, y1, x2, y2)
            self.bbox_ttl = self.ttl_max
            self.object_active = True

            if self.current_event_id is None:
                self.current_event_id = event_id
                self.window_index = 0

    # ---------------- EXPAND BBOX ----------------

    def expand_bbox(self, x1, y1, x2, y2, frame_w, frame_h):
        box_w = x2 - x1
        box_h = y2 - y1

        cx = x1 + box_w // 2
        cy = y1 + box_h // 2

        new_w = int(box_w * self.bbox_scale)
        new_h = int(box_h * self.bbox_scale)

        x1 = cx - new_w // 2
        y1 = cy - new_h // 2
        x2 = cx + new_w // 2
        y2 = cy + new_h // 2

        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(frame_w, x2)
        y2 = min(frame_h, y2)

        return x1, y1, x2, y2

    # ---------------- FRAME LOOP ----------------

    def read_frame(self):
        ret, frame = self.cap.read()

        if not ret:
            print("RTSP reconnect...")
            self.cap.release()
            time.sleep(1)
            self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
            return

        h, w = frame.shape[:2]

        with self.lock:
            if self.bbox_ttl > 0:
                self.bbox_ttl -= 1
            else:
                self.object_active = False
                self.last_bbox = None
                self.clip_roi = None
                self.buffer.clear()
                self.frames_since_last_save = 0
                self.current_event_id = None
                self.window_index = 0

            current_bbox = self.last_bbox
            active = self.object_active

        # фиксируем ROI один раз
        if active and current_bbox and self.clip_roi is None:
            x1, y1, x2, y2 = current_bbox
            self.clip_roi = self.expand_bbox(x1, y1, x2, y2, w, h)
            self.frames_since_last_save = 0
            print("ROI locked")

        # sliding window
        if active and self.clip_roi:
            x1, y1, x2, y2 = self.clip_roi

            crop = frame[y1:y2, x1:x2]
            crop = cv2.resize(crop, (224, 224))
            self.buffer.append(crop)

            if len(self.buffer) == self.clip_length:
                self.frames_since_last_save += 1

                if self.frames_since_last_save >= self.stride_frames:
                    self.save_clip()
                    self.frames_since_last_save = 0

    # ---------------- SAVE ----------------

    def save_clip(self):
        if not self.current_event_id:
            return

        self.window_index += 1
        safe_event_id = str(self.current_event_id).replace(".", "_")

        filename = (
            f"{DATASET_DIR}/"
            f"{self.camera_name}_"
            f"{safe_event_id}_"
            f"win{self.window_index:02d}.mp4"
        )

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(filename, fourcc, self.fps, (224, 224))

        for frame in self.buffer:
            writer.write(frame)

        writer.release()

        print(f"Saved clip: {filename}")
