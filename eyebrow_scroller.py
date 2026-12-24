"""
Eyebrow Reel Scroller
=====================
Free, local face & eyebrow tracking app using MediaPipe FaceLandmarker + OpenCV.
Raise your eyebrows in front of your webcam to scroll to the next reel
(Instagram Reels, YouTube Shorts, TikTok, etc.).

Features:
- Real-time MediaPipe Face Landmarker tracking (478 landmarks) with
  browInnerUp / browOuterUpLeft / browOuterUpRight blendshape scoring.
- Smoothed eyebrow score with a configurable response smoothing, so small
  facial movements do not trigger scrolls.
- Hysteresis: a scroll fires on the rising edge (score crosses the
  Sensitivity threshold) and only re-arms once the score falls below
  RELEASE_RATIO * threshold.
- Cooldown between scrolls, target window picker (Streamtube / YouTube /
  any visible window), scroll method (mouse wheel or Down Arrow),
  scroll history and a manual "Scroll Now" button.
"""

import ctypes
import ctypes.wintypes as wintypes
import os
import sys
import time
import urllib.request
import tkinter as tk
from tkinter import ttk

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
from PIL import Image, ImageTk


def _resolve_model_path():
    """Locate face_landmarker.task in both script mode and frozen EXE mode."""
    if getattr(sys, "frozen", False):
        # PyInstaller onefile: bundled resources live in sys._MEIPASS.
        meipass = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        bundled = os.path.join(meipass, "face_landmarker.task")
        if os.path.exists(bundled):
            return bundled
        # Fall back to a copy next to the EXE (downloaded on first run if needed).
        return os.path.join(os.path.dirname(sys.executable), "face_landmarker.task")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_landmarker.task")


MODEL_PATH = _resolve_model_path()
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

# MediaPipe FaceMesh eyebrow landmark indices
LEFT_BROW_IDX = [70, 63, 105, 66, 107]
RIGHT_BROW_IDX = [336, 296, 334, 293, 300]
LEFT_EYE_IDX = [33, 133, 159, 145]
RIGHT_EYE_IDX = [362, 263, 386, 374]

# Tuning constants
RELEASE_RATIO = 0.6  # score must fall below threshold * RELEASE_RATIO to re-arm

# Theme
BG = "#121216"
PANEL = "#18181b"
PANEL_ALT = "#1f1f24"
TRACK = "#27272a"
TEXT = "#e4e4e7"
MUTED = "#a1a1aa"
ACCENT = "#4ade80"
ACCENT_HI = "#22c55e"
WARN = "#f59e0b"
DANGER = "#ef4444"
GREEN = "#22c55e"

# ==============================================================================
# WIN32 SENDINPUT (Mouse Wheel & Arrow Key for scrolling reels)
# ==============================================================================
user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_KEYUP = 0x0002
VK_DOWN = 0x28


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


def list_visible_windows(exclude_title="Eyebrow Reel Scroller"):
    """Return list of (hwnd, title) for visible top-level windows."""
    windows = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if title and exclude_title not in title:
                rect = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    if (rect.right - rect.left) > 200 and (rect.bottom - rect.top) > 150:
                        windows.append((hwnd, title))
        return True

    user32.EnumWindows(enum_cb, 0)
    return windows


def find_target_hwnd(selection):
    """Find HWND matching 'Auto (Streamtube / YouTube)' or a specific window title."""
    windows = list_visible_windows()
    if selection == "Auto (Streamtube / YouTube)":
        for kw in ("streamtube", "youtube"):
            for hwnd, title in windows:
                if kw in title.lower():
                    return hwnd
        return None
    if selection == "Active Window (Any)":
        return None
    for hwnd, title in windows:
        if title == selection or selection.lower() in title.lower():
            return hwnd
    return None


def focus_and_hover_window(hwnd):
    """Restore/focus target window and move cursor to its center so wheel/keys hit it."""
    if not hwnd:
        return
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    rect = wintypes.RECT()
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        cx = (rect.left + rect.right) // 2
        cy = (rect.top + rect.bottom) // 2
        user32.SetCursorPos(cx, cy)


def scroll_mouse_wheel(amount=-3):
    """Scroll the mouse wheel by `amount` notches (negative = scroll down)."""
    delta = ctypes.c_uint32(amount * 120).value
    inp = INPUT(
        type=INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=MOUSEINPUT(dx=0, dy=0, mouseData=delta, dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=0)
        ),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def press_down_arrow():
    """Send a Down Arrow press/release pair (works on YouTube Shorts / TikTok / Reels)."""
    down = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=VK_DOWN, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
        ),
    )
    up = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=VK_DOWN, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        ),
    )
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(down))
    time.sleep(0.03)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(up))


def ensure_model():
    if not os.path.exists(MODEL_PATH):
        print(f"Downloading MediaPipe FaceLandmarker model to {MODEL_PATH}...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)


# ==============================================================================
# MAIN APPLICATION
# ==============================================================================
class EyebrowScrollerApp:
    def __init__(self):
        ensure_model()

        self.root = tk.Tk()
        self.root.title("Eyebrow Reel Scroller")
        self.root.configure(bg=BG)
        self.root.resizable(True, True)
        self.root.geometry("960x660")

        # State
        self.scrolling_enabled = False
        self.scroll_count = 0
        self.brow_held = False
        self.last_scroll_time = 0.0
        self.smoothed_score = 0.0
        self.start_time = time.monotonic()
        self.last_frame_time = None
        self.scroll_log = []

        # Tk variables
        self.threshold_var = tk.DoubleVar(value=0.40)
        self.cooldown_var = tk.DoubleVar(value=1.0)
        self.smoothing_var = tk.DoubleVar(value=0.60)
        self.method_var = tk.StringVar(value="Mouse Wheel")
        self.target_var = tk.StringVar(value="Auto (Streamtube / YouTube)")
        self.topmost_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Tracking paused (preview active)")
        self.score_var = tk.StringVar(value="Brow Raise: 0.00")
        self.count_var = tk.StringVar(value="Scrolled: 0")
        self.meta_var = tk.StringVar(value="Camera: starting...")
        self.fps_var = tk.StringVar(value="0.0 FPS")
        self.last_trigger_var = tk.StringVar(value="Last scroll: --:--:--")
        self.sens_value_var = tk.StringVar(value="0.40")
        self.cooldown_value_var = tk.StringVar(value="1.0")
        self.smoothing_value_var = tk.StringVar(value="0.60")
        self.threshold_value_var = tk.StringVar(value="0.40")

        # Keep slider value labels in sync with the variables
        def _sync_threshold(*_):
            v = self.threshold_var.get()
            self.sens_value_var.set(f"{v:.2f}")
            self.threshold_value_var.set(f"{v:.2f}")

        def _sync_cooldown(*_):
            self.cooldown_value_var.set(f"{self.cooldown_var.get():.1f}")

        def _sync_smoothing(*_):
            self.smoothing_value_var.set(f"{self.smoothing_var.get():.2f}")

        _sync_threshold()
        _sync_cooldown()
        _sync_smoothing()
        self.threshold_var.trace_add("write", _sync_threshold)
        self.cooldown_var.trace_add("write", _sync_cooldown)
        self.smoothing_var.trace_add("write", _sync_smoothing)

        self.root.attributes("-topmost", self.topmost_var.get())

        # Initialize MediaPipe FaceLandmarker
        base_opts = mp_python.BaseOptions(model_asset_path=MODEL_PATH)
        options = mp_vision.FaceLandmarkerOptions(
            base_options=base_opts,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_face_blendshapes=True,
        )
        self.landmarker = mp_vision.FaceLandmarker.create_from_options(options)

        # Open webcam
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(0)

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._update_frame()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = self.root

        # Header
        header = tk.Frame(root, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="Eyebrow Reel Scroller", bg=BG, fg="#f4f4f5", font=("Segoe UI", 14, "bold")).pack(side="left", padx=14, pady=10)
        tk.Label(header, textvariable=self.status_var, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=14)

        # Main split: preview (left) + control panel (right)
        main = tk.Frame(root, bg=BG)
        main.pack(fill="x", expand=True)

        left = tk.Frame(main, bg=BG)
        left.pack(side="left", fill="both", expand=True)

        self.video_label = tk.Label(left, bg="#000000")
        self.video_label.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        meta_row = tk.Frame(left, bg=BG)
        meta_row.pack(fill="x", padx=12)
        tk.Label(meta_row, textvariable=self.meta_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")

        right = tk.Frame(main, bg=BG)
        right.pack(side="right", fill="y", padx=12)

        panel = tk.Frame(right, bg=PANEL)
        panel.pack(fill="x")

        # Primary toggle button
        self.toggle_btn = tk.Button(
            panel, text="Start Scrolling", command=self.toggle_scrolling,
            bg=ACCENT, fg="#052e16", activebackground=ACCENT_HI,
            font=("Segoe UI", 10, "bold"), bd=0, padx=14, pady=6, cursor="hand2",
        )
        self.toggle_btn.pack(fill="x", padx=12, pady=(10, 4))

        # Target app row
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Target App:", bg=PANEL, fg="#d4d4d8", font=("Segoe UI", 9)).pack(side="left")
        tk.Button(row, text="Refresh", command=self._refresh_windows, bg=TRACK, fg=TEXT, bd=0, padx=8, cursor="hand2").pack(side="right", padx=(4, 0))
        self.target_combo = ttk.Combobox(row, textvariable=self.target_var, state="readonly", width=24)
        self.target_combo.pack(side="right")

        # Scroll method row
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Scroll Method:", bg=PANEL, fg="#d4d4d8", font=("Segoe UI", 9)).pack(side="left")
        method_menu = ttk.Combobox(row, textvariable=self.method_var, values=("Mouse Wheel", "Down Arrow"), state="readonly", width=14)
        method_menu.pack(side="right")

        # Sensitivity row
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Sensitivity:", bg=PANEL, fg="#d4d4d8", font=("Segoe UI", 9)).pack(side="left")
        self.sens_scale = tk.Scale(row, from_=0.15, to=0.80, resolution=0.01, orient="horizontal", variable=self.threshold_var, bg=PANEL, fg=TEXT, highlightthickness=0, troughcolor=TRACK, length=150)
        self.sens_scale.pack(side="right", padx=(6, 0))
        self.sens_value = tk.Label(row, textvariable=self.sens_value_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
        self.sens_value.pack(side="right")

        # Cooldown row
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Cooldown (s):", bg=PANEL, fg="#d4d4d8", font=("Segoe UI", 9)).pack(side="left")
        self.cooldown_scale = tk.Scale(row, from_=0.4, to=3.0, resolution=0.1, orient="horizontal", variable=self.cooldown_var, bg=PANEL, fg=TEXT, highlightthickness=0, troughcolor=TRACK, length=120)
        self.cooldown_scale.pack(side="right", padx=(6, 0))
        self.cooldown_value = tk.Label(row, textvariable=self.cooldown_value_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
        self.cooldown_value.pack(side="right")

        # Response smoothing row
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=2)
        tk.Label(row, text="Response Smoothing:", bg=PANEL, fg="#d4d4d8", font=("Segoe UI", 9)).pack(side="left")
        self.smoothing_scale = tk.Scale(row, from_=0.30, to=0.95, resolution=0.01, orient="horizontal", variable=self.smoothing_var, bg=PANEL, fg=TEXT, highlightthickness=0, troughcolor=TRACK, length=150)
        self.smoothing_scale.pack(side="right", padx=(6, 0))
        self.smoothing_value = tk.Label(row, textvariable=self.smoothing_value_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
        self.smoothing_value.pack(side="right")

        # Keep window on top checkbox
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(4, 0))
        tk.Checkbutton(
            row, text="Keep window on top", variable=self.topmost_var,
            command=lambda: self.root.attributes("-topmost", self.topmost_var.get()),
            bg=PANEL, fg="#d4d4d8", selectcolor=TRACK,
            activebackground=PANEL, activeforeground=TEXT, font=("Segoe UI", 9),
        ).pack(side="left")

        # Manual scroll button
        self.scroll_now_btn = tk.Button(panel, text="Scroll Now", command=self._trigger_scroll, bg=TRACK, fg=TEXT, bd=0, padx=10, pady=4, cursor="hand2")
        self.scroll_now_btn.pack(fill="x", padx=12, pady=(4, 0))

        # Scroll history
        hist_label = tk.Label(panel, text="Scroll History", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        hist_label.pack(anchor="w", padx=12, pady=(6, 0))
        self.history = tk.Listbox(panel, height=7, width=36, bg=PANEL_ALT, fg=TEXT, bd=1, relief="solid", selectmode="none")
        self.history.pack(fill="x", padx=12, pady=(2, 8))

        # Bottom: meter + status
        bottom = tk.Frame(root, bg=BG)
        bottom.pack(fill="x")

        meter_frame = tk.Frame(bottom, bg=BG)
        meter_frame.pack(fill="x", padx=12, pady=(6, 2))
        tk.Label(meter_frame, textvariable=self.score_var, bg=BG, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(meter_frame, textvariable=self.count_var, bg=BG, fg="#60a5fa", font=("Segoe UI", 9, "bold")).pack(side="right")

        self.meter_canvas = tk.Canvas(bottom, height=18, bg=TRACK, highlightthickness=0)
        self.meter_canvas.pack(fill="x", padx=12, pady=(0, 6))

        thr_row = tk.Frame(bottom, bg=BG)
        thr_row.pack(fill="x", padx=12, pady=(0, 2))
        tk.Label(thr_row, text="Threshold:", bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")
        tk.Label(thr_row, textvariable=self.threshold_value_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=4)

        trig_row = tk.Frame(bottom, bg=BG)
        trig_row.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(trig_row, textvariable=self.last_trigger_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")
        tk.Label(trig_row, textvariable=self.fps_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="right")

        self._refresh_windows()

    # ------------------------------------------------------------------
    # Control actions
    # ------------------------------------------------------------------
    def toggle_scrolling(self):
        self.scrolling_enabled = not self.scrolling_enabled
        if self.scrolling_enabled:
            self.toggle_btn.config(text="Pause Scrolling", bg=WARN, fg="#422006")
            self.status_var.set("Active - raise eyebrows to scroll!")
        else:
            self.toggle_btn.config(text="Start Scrolling", bg=ACCENT, fg="#052e16")
            self.status_var.set("Paused (preview active)")

    def _refresh_windows(self):
        titles = [t for _, t in list_visible_windows()]
        values = ["Auto (Streamtube / YouTube)", "Active Window (Any)"] + titles
        self.target_combo["values"] = values
        if self.target_var.get() not in values:
            self.target_var.set("Auto (Streamtube / YouTube)")

    def _trigger_scroll(self):
        hwnd = find_target_hwnd(self.target_var.get())
        if hwnd:
            focus_and_hover_window(hwnd)
            time.sleep(0.02)

        method = self.method_var.get()
        if method == "Down Arrow":
            press_down_arrow()
        else:
            scroll_mouse_wheel(-3)

        self.scroll_count += 1
        self.count_var.set(f"Scrolled: {self.scroll_count}")

        now_str = time.strftime("%H:%M:%S")
        self.last_trigger_var.set(f"Last scroll: {now_str}")

        entry = f"{now_str}  Scroll ({method})"
        self.scroll_log.append(entry)
        if len(self.scroll_log) > 8:
            self.scroll_log.pop(0)
        self.history.delete(0, tk.END)
        for e in self.scroll_log:
            self.history.insert(tk.END, e)

    # ------------------------------------------------------------------
    # Meter drawing
    # ------------------------------------------------------------------
    def _draw_meter(self, score, threshold):
        c = self.meter_canvas
        c.delete("all")
        w = c.winfo_width() or c.winfo_reqwidth() or 400
        h = 16
        c.create_rectangle(0, 0, w, h, fill=TRACK, outline="")
        fill_w = max(0, min(w, int(score * w)))
        release_threshold = threshold * RELEASE_RATIO
        if score >= threshold:
            color = DANGER
        elif score >= release_threshold:
            color = WARN
        else:
            color = GREEN
        c.create_rectangle(0, 0, fill_w, h, fill=color, outline="")
        tx = max(1, min(w - 1, int(threshold * w)))
        c.create_line(tx, 0, tx, h, fill=TEXT, width=2)

    # ------------------------------------------------------------------
    # Frame processing
    # ------------------------------------------------------------------
    def _process_frame(self):
        if not self.cap or not self.cap.isOpened():
            if self.status_var.get() != "No webcam found!":
                self.status_var.set("No webcam found!")
            self.video_label.config(image=None, text="Webcam not detected.\nConnect a camera and restart.", fg="#fca5a5")
            return

        ok, frame = self.cap.read()
        if not ok or frame is None:
            return

        now = time.monotonic()
        if self.last_frame_time is not None:
            dt = now - self.last_frame_time
            if dt > 1e-6:
                fps = 1.0 / dt
                fps = max(1.0, min(fps, 60.0))
            else:
                fps = 0.0
        else:
            fps = 0.0
        self.last_frame_time = now

        frame = cv2.flip(frame, 1)  # Mirror for natural feel
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts_ms = max(1, int((time.monotonic() - self.start_time) * 1000))
        result = self.landmarker.detect_for_video(mp_image, ts_ms)

        threshold = self.threshold_var.get()
        release_threshold = threshold * RELEASE_RATIO
        score = self.smoothed_score
        raised = False

        if (
            result.face_landmarks
            and result.face_blendshapes
            and len(result.face_landmarks) > 0
            and len(result.face_landmarks[0]) > 0
        ):
            landmarks = result.face_landmarks[0]
            blendshapes = {b.category_name: b.score for b in result.face_blendshapes[0]}

            inner_up = blendshapes.get("browInnerUp", 0.0)
            outer_l = blendshapes.get("browOuterUpLeft", 0.0)
            outer_r = blendshapes.get("browOuterUpRight", 0.0)
            raw = max(inner_up, (outer_l + outer_r) * 0.5)

            # Exponential moving average with a user-adjustable smoothing factor
            alpha = max(0.05, min(0.95, self.smoothing_var.get()))
            self.smoothed_score += alpha * (raw - self.smoothed_score)
            if self.smoothed_score < 0.0:
                self.smoothed_score = 0.0
            elif self.smoothed_score > 1.0:
                self.smoothed_score = 1.0
            score = self.smoothed_score

            raised = score >= threshold

            # Draw face bounding box
            xs = [int(lm.x * w) for lm in landmarks]
            ys = [int(lm.y * h) for lm in landmarks]
            x1, y1 = max(0, min(xs)), max(0, min(ys))
            x2, y2 = min(w - 1, max(xs)), min(h - 1, max(ys))
            brow_color = (0, 165, 255) if raised else (80, 255, 120)
            cv2.rectangle(frame, (x1, y1), (x2, y2), brow_color, 1)

            # Draw eyebrow & eye landmarks
            for idx in LEFT_BROW_IDX + RIGHT_BROW_IDX:
                lm = landmarks[idx]
                cv2.circle(frame, (int(lm.x * w), int(lm.y * h)), 3, brow_color, -1)
            for idx in LEFT_EYE_IDX + RIGHT_EYE_IDX:
                lm = landmarks[idx]
                cv2.circle(frame, (int(lm.x * w), int(lm.y * h)), 2, (255, 200, 80), -1)

            if raised:
                cv2.putText(
                    frame, "EYEBROWS RAISED!", (14, 34),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 165, 255), 2
                )

            # Scroll trigger with hysteresis + cooldown
            if raised and not self.brow_held:
                if now - self.last_scroll_time >= self.cooldown_var.get():
                    self.brow_held = True
                    self.last_scroll_time = now
                    if self.scrolling_enabled:
                        self._trigger_scroll()
            if score < release_threshold:
                self.brow_held = False
        else:
            # No face detected: decay the smoothed score back to 0.
            self.smoothed_score *= 0.8
            if self.smoothed_score < 0.0:
                self.smoothed_score = 0.0
            elif self.smoothed_score > 1.0:
                self.smoothed_score = 1.0
            score = self.smoothed_score
            cv2.putText(
                frame, "No face detected", (14, 34),
                cv2.FONT_HERSHEY_SIMPLEX, 0.75, (120, 120, 255), 2
            )

        # Update UI strings
        self.score_var.set(f"Brow Raise: {score:.2f}")
        self._draw_meter(score, threshold)
        self.fps_var.set(f"{fps:.1f} FPS")
        self.meta_var.set(f"{w}x{h}  |  {fps:.1f} FPS")

        # Resize preview to fit nicely
        target_w = 480
        target_h = max(1, int(target_w * h / w))
        preview = cv2.resize(frame, (target_w, target_h))
        preview_rgb = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
        imgtk = ImageTk.PhotoImage(image=Image.fromarray(preview_rgb))
        self.video_label.imgtk = imgtk
        self.video_label.config(image=imgtk)

    def _update_frame(self):
        try:
            self._process_frame()
        finally:
            try:
                self.root.after(20, self._update_frame)
            except tk.TclError:
                pass

    def on_close(self):
        try:
            cap = getattr(self, "cap", None)
            if cap is not None and cap.isOpened():
                cap.release()
        finally:
            if getattr(self, "landmarker", None) is not None:
                try:
                    self.landmarker.close()
                except Exception:
                    pass
            self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    EyebrowScrollerApp().run()
