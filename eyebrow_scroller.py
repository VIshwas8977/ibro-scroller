"""
Eyebrow Reel Scroller
=====================
Free, local face & eyebrow tracking app using MediaPipe FaceLandmarker + OpenCV.
Raise your eyebrows in front of your webcam to scroll to the next reel
(Instagram Reels, YouTube Shorts, TikTok, etc.).
"""

import ctypes
import ctypes.wintypes as wintypes
import os
import time
import urllib.request
import tkinter as tk
from tkinter import ttk

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
from PIL import Image, ImageTk

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_landmarker.task")
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

# MediaPipe FaceMesh eyebrow landmark indices
LEFT_BROW_IDX = [70, 63, 105, 66, 107]
RIGHT_BROW_IDX = [336, 296, 334, 293, 300]
LEFT_EYE_IDX = [33, 133, 159, 145]
RIGHT_EYE_IDX = [362, 263, 386, 374]

# ==============================================================================
# WIN32 SENDINPUT (Mouse Wheel & Arrow Key for scrolling reels)
# ==============================================================================
user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_EXTENDEDKEY = 0x0001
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


def scroll_mouse_wheel(clicks=-3):
    """Scroll mouse wheel down (negative) or up (positive) on the active window."""
    delta = ctypes.c_uint32(clicks * 120).value
    inp = INPUT(
        type=INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=MOUSEINPUT(dx=0, dy=0, mouseData=delta, dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=0)
        ),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def press_down_arrow():
    """Send Down Arrow key press (works on YouTube Shorts / TikTok / Reels)."""
    down = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=VK_DOWN, wScan=0, dwFlags=KEYEVENTF_EXTENDEDKEY, time=0, dwExtraInfo=0)
        ),
    )
    up = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(
                wVk=VK_DOWN,
                wScan=0,
                dwFlags=KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP,
                time=0,
                dwExtraInfo=0,
            )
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
        self.root.configure(bg="#121216")
        self.root.resizable(False, False)

        # State
        self.scrolling_enabled = False
        self.scroll_count = 0
        self.brow_raised_latched = False
        self.last_scroll_time = 0.0
        self.smoothed_score = 0.0
        self.start_ts_ms = int(time.monotonic() * 1000)

        # Tk variables
        self.threshold_var = tk.DoubleVar(value=0.40)
        self.cooldown_var = tk.DoubleVar(value=1.0)
        self.method_var = tk.StringVar(value="Mouse Wheel")
        self.target_var = tk.StringVar(value="Auto (Streamtube / YouTube)")
        self.topmost_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Tracking paused (preview active)")
        self.score_var = tk.StringVar(value="Brow Raise: 0.00")
        self.count_var = tk.StringVar(value="Scrolled: 0")

        self.root.attributes("-topmost", True)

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

    def _build_ui(self):
        # Video feed
        self.video_label = tk.Label(self.root, bg="#000000")
        self.video_label.pack(padx=10, pady=(10, 6))

        # Eyebrow meter bar
        meter_frame = tk.Frame(self.root, bg="#121216")
        meter_frame.pack(fill="x", padx=12, pady=(0, 6))

        tk.Label(
            meter_frame, textvariable=self.score_var, fg="#e4e4e7", bg="#121216",
            font=("Segoe UI", 9, "bold")
        ).pack(side="left")

        tk.Label(
            meter_frame, textvariable=self.count_var, fg="#60a5fa", bg="#121216",
            font=("Segoe UI", 9, "bold")
        ).pack(side="right")

        self.meter_canvas = tk.Canvas(self.root, height=16, bg="#27272a", highlightthickness=0)
        self.meter_canvas.pack(fill="x", padx=12, pady=(0, 8))

        # Controls
        ctrl = tk.Frame(self.root, bg="#121216")
        ctrl.pack(fill="x", padx=12, pady=(0, 10))

        self.toggle_btn = tk.Button(
            ctrl,
            text="▶ Start Scrolling",
            command=self.toggle_scrolling,
            bg="#4ade80",
            fg="#052e16",
            activebackground="#22c55e",
            font=("Segoe UI", 10, "bold"),
            bd=0,
            pady=6,
            cursor="hand2",
        )
        self.toggle_btn.pack(fill="x", pady=(0, 8))

        # Settings rows
        row0 = tk.Frame(ctrl, bg="#121216")
        row0.pack(fill="x", pady=2)
        tk.Label(row0, text="Target App:", fg="#d4d4d8", bg="#121216", font=("Segoe UI", 9)).pack(side="left")
        tk.Button(
            row0, text="↻", command=self._refresh_windows,
            bg="#27272a", fg="#e4e4e7", bd=0, padx=6, cursor="hand2"
        ).pack(side="right", padx=(4, 0))
        self.target_combo = ttk.Combobox(
            row0, textvariable=self.target_var, state="readonly", width=22
        )
        self.target_combo.pack(side="right")
        self._refresh_windows()

        row1 = tk.Frame(ctrl, bg="#121216")
        row1.pack(fill="x", pady=2)
        tk.Label(row1, text="Scroll Method:", fg="#d4d4d8", bg="#121216", font=("Segoe UI", 9)).pack(side="left")
        method_menu = ttk.Combobox(
            row1,
            textvariable=self.method_var,
            values=("Mouse Wheel", "Down Arrow"),
            state="readonly",
            width=14,
        )
        method_menu.pack(side="right")

        row2 = tk.Frame(ctrl, bg="#121216")
        row2.pack(fill="x", pady=2)
        tk.Label(row2, text="Sensitivity:", fg="#d4d4d8", bg="#121216", font=("Segoe UI", 9)).pack(side="left")
        tk.Scale(
            row2,
            from_=0.15,
            to=0.80,
            resolution=0.02,
            orient="horizontal",
            variable=self.threshold_var,
            bg="#121216",
            fg="#f4f4f5",
            highlightthickness=0,
            troughcolor="#27272a",
            length=180,
        ).pack(side="right")

        row3 = tk.Frame(ctrl, bg="#121216")
        row3.pack(fill="x", pady=2)
        tk.Label(row3, text="Cooldown (s):", fg="#d4d4d8", bg="#121216", font=("Segoe UI", 9)).pack(side="left")
        tk.Scale(
            row3,
            from_=0.4,
            to=3.0,
            resolution=0.1,
            orient="horizontal",
            variable=self.cooldown_var,
            bg="#121216",
            fg="#f4f4f5",
            highlightthickness=0,
            troughcolor="#27272a",
            length=180,
        ).pack(side="right")

        row4 = tk.Frame(ctrl, bg="#121216")
        row4.pack(fill="x", pady=(4, 0))
        tk.Checkbutton(
            row4,
            text="Keep window on top",
            variable=self.topmost_var,
            command=lambda: self.root.attributes("-topmost", self.topmost_var.get()),
            bg="#121216",
            fg="#d4d4d8",
            selectcolor="#27272a",
            activebackground="#121216",
            activeforeground="#f4f4f5",
            font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Label(
            row4, textvariable=self.status_var, fg="#a1a1aa", bg="#121216", font=("Segoe UI", 8)
        ).pack(side="right")

    def toggle_scrolling(self):
        self.scrolling_enabled = not self.scrolling_enabled
        if self.scrolling_enabled:
            self.toggle_btn.config(text="⏸ Pause Scrolling", bg="#facc15", fg="#422006")
            self.status_var.set("Active — raise eyebrows to scroll!")
        else:
            self.toggle_btn.config(text="▶ Start Scrolling", bg="#4ade80", fg="#052e16")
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
            time.sleep(0.05)

        method = self.method_var.get()
        if method == "Down Arrow":
            press_down_arrow()
        else:
            scroll_mouse_wheel(-3)
        self.scroll_count += 1
        self.count_var.set(f"Scrolled: {self.scroll_count}")

    def _draw_meter(self, score, threshold, raised):
        c = self.meter_canvas
        c.delete("all")
        w = c.winfo_width() or 400
        h = 16
        fill_w = max(0, min(w, int(score * w)))
        color = "#f97316" if raised else "#4ade80"
        c.create_rectangle(0, 0, fill_w, h, fill=color, outline="")
        tx = max(1, min(w - 2, int(threshold * w)))
        c.create_line(tx, 0, tx, h, fill="#f4f4f5", width=2)

    def _update_frame(self):
        if not self.cap or not self.cap.isOpened():
            self.status_var.set("No webcam found!")
            self.video_label.config(text="Webcam not detected.\nConnect a camera and restart.", fg="#fca5a5", width=48, height=18)
            return

        ok, frame = self.cap.read()
        if ok:
            frame = cv2.flip(frame, 1)  # Mirror for natural feel
            h, w = frame.shape[:2]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = max(1, int(time.monotonic() * 1000) - self.start_ts_ms)
            result = self.landmarker.detect_for_video(mp_image, ts_ms)

            threshold = self.threshold_var.get()
            raised_now = False

            if result.face_landmarks and result.face_blendshapes:
                landmarks = result.face_landmarks[0]
                blendshapes = {b.category_name: b.score for b in result.face_blendshapes[0]}

                inner_up = blendshapes.get("browInnerUp", 0.0)
                outer_l = blendshapes.get("browOuterUpLeft", 0.0)
                outer_r = blendshapes.get("browOuterUpRight", 0.0)
                raw_score = max(inner_up, (outer_l + outer_r) * 0.5)
                self.smoothed_score = 0.55 * raw_score + 0.45 * self.smoothed_score

                raised_now = self.smoothed_score >= threshold
                brow_color = (0, 165, 255) if raised_now else (80, 255, 120)

                # Draw face bounding box
                xs = [int(lm.x * w) for lm in landmarks]
                ys = [int(lm.y * h) for lm in landmarks]
                cv2.rectangle(frame, (min(xs), min(ys)), (max(xs), max(ys)), (120, 120, 120), 1)

                # Draw eyebrow & eye landmarks
                for idx in LEFT_BROW_IDX + RIGHT_BROW_IDX:
                    lm = landmarks[idx]
                    cv2.circle(frame, (int(lm.x * w), int(lm.y * h)), 3, brow_color, -1)
                for idx in LEFT_EYE_IDX + RIGHT_EYE_IDX:
                    lm = landmarks[idx]
                    cv2.circle(frame, (int(lm.x * w), int(lm.y * h)), 2, (255, 200, 80), -1)

                if raised_now:
                    cv2.putText(
                        frame, "EYEBROWS RAISED!", (14, 34),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 165, 255), 2
                    )

                # Scroll trigger with hysteresis + cooldown
                now = time.monotonic()
                if raised_now and not self.brow_raised_latched:
                    if now - self.last_scroll_time >= self.cooldown_var.get():
                        self.brow_raised_latched = True
                        self.last_scroll_time = now
                        if self.scrolling_enabled:
                            self._trigger_scroll()
                elif self.smoothed_score < threshold * 0.65:
                    self.brow_raised_latched = False
            else:
                self.smoothed_score *= 0.8
                cv2.putText(
                    frame, "No face detected", (14, 34),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (120, 120, 255), 2
                )

            self.score_var.set(f"Brow Raise: {self.smoothed_score:.2f}")
            self._draw_meter(self.smoothed_score, threshold, raised_now)

            # Resize preview to fit nicely
            preview = cv2.resize(frame, (440, int(440 * h / w)))
            preview_rgb = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
            imgtk = ImageTk.PhotoImage(image=Image.fromarray(preview_rgb))
            self.video_label.imgtk = imgtk
            self.video_label.config(image=imgtk)

        self.root.after(20, self._update_frame)

    def on_close(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()
        self.landmarker.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    EyebrowScrollerApp().run()
