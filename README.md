# ibro-scroller

Hands-free Shorts & Reels scroller for Windows that tracks your face through your webcam and scrolls to the next video whenever you raise your eyebrows. Includes built-in window targeting for **Streamtube** and **YouTube** Shorts.

## Built On

This project is written in Python and built on top of:

- **MediaPipe Face Landmarker** (`mediapipe` + Google's `face_landmarker.task` model) — real-time 478-point 3D facial landmark tracking and `browInnerUp` / `browOuterUpLeft` / `browOuterUpRight` blendshape scoring
- **OpenCV** (`opencv-python`) — webcam capture, image flipping, and drawing face/eyebrow landmark overlays
- **Tkinter & Pillow** — desktop preview window, live brow-raise meter, sensitivity/cooldown sliders, and target window picker
- **Windows `user32` `SendInput` API** (`ctypes`) — native mouse-wheel (`MOUSEEVENTF_WHEEL`), `Down Arrow` key events, and `EnumWindows` / `SetForegroundWindow` window targeting

## Download (Windows `.exe`)

Download the standalone Windows executable (`ibro-scroller.exe`) from the [Releases](https://github.com/VIshwas8977/ibro-scroller/releases) page — no Python installation required.

## Setup (From Source)

```bash
pip install -r requirements.txt
```

Run the app:

```bash
python eyebrow_scroller.py
```

On the first launch, `face_landmarker.task` (~3.7 MB) is automatically downloaded from Google's MediaPipe model storage if not already present.

## Usage

1. Open **Streamtube** (or YouTube Shorts / Reels) on your laptop.
2. Start `eyebrow_scroller.py` and test your eyebrow raise on the live meter.
3. Adjust **Sensitivity** and **Cooldown (s)** as needed, then click **Start Scrolling**.
4. Raise your eyebrows to jump to the next Short.
