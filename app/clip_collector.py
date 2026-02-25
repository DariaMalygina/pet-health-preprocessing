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
        prebuffer_seconds=2,
        postbuffer_seconds=3,
        start_stable_frames=5,
        max_clip_seconds=30,
        camera_name="cat_cam"
    ):
        self.rtsp_url = rtsp_url
        self.fps = fps
        self.camera_name = camera_name

        self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        if not self.cap.isOpened():
            raise RuntimeError("Cannot open RTSP stream")

        self.lock = threading.Lock()

        # ---------- PREBUFFER ----------
        self.prebuffer_size = fps * prebuffer_seconds
        self.prebuffer = deque(maxlen=self.prebuffer_size)

        # ---------- POSTBUFFER ----------
        self.postbuffer_frames = fps * postbuffer_seconds
        self.no_bbox_frames = 0

        # ---------- START DEBOUNCE ----------
        self.start_stable_frames = start_stable_frames
        self.bbox_stable_counter = 0

        # ---------- MAX DURATION ----------
        self.max_clip_frames = fps * max_clip_seconds
        self.recorded_frames = 0

        # ---------- STATE ----------
        self.recording = False
        self.writer = None
        self.current_event_id = None
        self.bbox_recent = False

    # ================= MQTT UPDATE =================

    def update_bbox(self, bbox, event_id=None):
        if bbox is None:
            return

        with self.lock:
            self.bbox_recent = True
            self.bbox_stable_counter += 1

            if not self.recording:
                if self.bbox_stable_counter >= self.start_stable_frames:
                    self.start_recording(event_id)

    # ================= START =================

    def start_recording(self, event_id):
        self.recording = True
        self.current_event_id = event_id
        self.recorded_frames = 0
        self.no_bbox_frames = 0

        timestamp = int(time.time())
        safe_event_id = str(event_id).replace(".", "_")

        filename = (
            f"{DATASET_DIR}/"
            f"{self.camera_name}_"
            f"{safe_event_id}_"
            f"{timestamp}.mp4"
        )

        width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self.writer = cv2.VideoWriter(
            filename,
            fourcc,
            self.fps,
            (width, height)
        )

        print(f"Started recording: {filename}")

        # ---- write prebuffer safely ----
        with self.lock:
            prebuffer_copy = list(self.prebuffer)

        for frame in prebuffer_copy:
            self.writer.write(frame)
            self.recorded_frames += 1

    # ================= STOP =================

    def stop_recording(self):
        if self.writer:
            self.writer.release()
            self.writer = None

        print("Stopped recording")

        self.recording = False
        self.current_event_id = None
        self.bbox_stable_counter = 0
        self.no_bbox_frames = 0
        self.recorded_frames = 0

    # ================= FRAME LOOP =================

    def read_frame(self):
        ret, frame = self.cap.read()

        if not ret:
            print("RTSP reconnect...")
            self.cap.release()
            time.sleep(1)
            self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
            return

        # всегда наполняем prebuffer
        self.prebuffer.append(frame)

        with self.lock:
            if self.recording:
                self.writer.write(frame)
                self.recorded_frames += 1

                # postbuffer логика
                if self.bbox_recent:
                    self.no_bbox_frames = 0
                else:
                    self.no_bbox_frames += 1

                # stop по postbuffer
                if self.no_bbox_frames >= self.postbuffer_frames:
                    self.stop_recording()
                    return

                # защита от слишком длинных файлов
                if self.recorded_frames >= self.max_clip_frames:
                    print("Max clip duration reached")
                    self.stop_recording()
                    return

            # сбрасываем флаг bbox после обработки кадра
            self.bbox_recent = False