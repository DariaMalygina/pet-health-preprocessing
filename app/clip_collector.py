import cv2
import os
import time
import threading
from collections import deque

DATASET_DIR = "/app/dataset"
os.makedirs(DATASET_DIR, exist_ok=True)

#Если кадра нет 5 сек, OpenCV сразу выкинет ошибку, а не будет висеть полминуты.
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|stimeout;5000000"


class ClipCollector:
    def __init__(
            self,
            rtsp_url,
            fps=10,
            prebuffer_seconds=7,
            postbuffer_seconds=10,
            start_stable_frames=2,
            max_clip_seconds=20,  # Изменили лимит на 20 секунд
            camera_name="cat_cam"
    ):
        self.rtsp_url = rtsp_url
        self.fps = fps
        self.camera_name = camera_name

        print(f"Connecting to {self.rtsp_url}...")
        self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        while not self.cap.isOpened():
            print("Stream not ready yet. Waiting 3 seconds...")
            time.sleep(3)
            self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        print("Successfully connected to stream!")

        # Используем RLock для предотвращения взаимной блокировки (Deadlock)
        self.lock = threading.RLock()

        # ---------- PREBUFFER ----------
        self.prebuffer_size = fps * prebuffer_seconds
        self.prebuffer = deque(maxlen=self.prebuffer_size)

        # ---------- TIMING & POSTBUFFER ----------
        self.postbuffer_seconds = postbuffer_seconds
        self.last_bbox_time = 0.0  # Будем хранить реальное время последнего MQTT-сообщения

        # ---------- START DEBOUNCE ----------
        self.start_stable_frames = start_stable_frames
        self.bbox_stable_counter = 0

        # ---------- MAX DURATION ----------
        self.max_clip_frames = fps * max_clip_seconds
        self.recorded_frames = 0

        # ---------- WATCHDOG ----------
        self.last_frame_time = time.time()
        self.frame_timeout_seconds = 5

        # ---------- STATE ----------
        self.recording = False
        self.writer = None
        self.current_event_id = None

    # ================= MQTT UPDATE =================

    def update_bbox(self, bbox, event_id=None):
        if bbox is None:
            return

        with self.lock:
            self.last_bbox_time = time.time()  # Фиксируем реальное время
            self.bbox_stable_counter += 1

            if not self.recording:
                if self.bbox_stable_counter >= self.start_stable_frames:
                    self.start_recording(event_id)

    # ================= START =================

    def start_recording(self, event_id):
        self.recording = True
        self.current_event_id = event_id
        self.recorded_frames = 0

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

        # Безопасная копия prebuffer. При бесшовном рестарте это создаст 2-секундное перекрытие!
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
        self.recorded_frames = 0

    # ================= RECONNECT =================

    def reconnect(self):
        print("Reconnecting RTSP...")
        self.cap.release()
        time.sleep(1)
        self.cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
        self.last_frame_time = time.time()

    # ================= FRAME LOOP =================

    def read_frame(self):
        # watchdog
        if time.time() - self.last_frame_time > self.frame_timeout_seconds:
            self.reconnect()
            return

        ret, frame = self.cap.read()

        if not ret:
            print("Frame read failed")
            self.reconnect()
            return

        self.last_frame_time = time.time()

        # всегда наполняем prebuffer
        self.prebuffer.append(frame)

        with self.lock:
            if self.recording:
                self.writer.write(frame)
                self.recorded_frames += 1

                # 1. Проверка на отсутствие кошки (Postbuffer) по реальному времени
                time_since_last_bbox = time.time() - self.last_bbox_time
                if time_since_last_bbox >= self.postbuffer_seconds:
                    print(f"No cat detected for {self.postbuffer_seconds}s. Stopping.")
                    self.stop_recording()
                    return

                # 2. Проверка на лимит видео (20 секунд)
                if self.recorded_frames >= self.max_clip_frames:
                    print(f"Max clip duration ({self.max_clip_frames / self.fps}s) reached.")
                    event_id_copy = self.current_event_id
                    self.stop_recording()

                    # Если кошка все еще тут, сразу начинаем новое видео
                    # Благодаря записи пребуфера мы получим перекрытие кадров на стыке
                    if time.time() - self.last_bbox_time < self.postbuffer_seconds:
                        print("Cat still present, seamless restart with overlap...")
                        self.start_recording(event_id_copy)
                    return