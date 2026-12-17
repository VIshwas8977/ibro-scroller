# ibro-scroller

Hands-free Shorts & Reels scroller for Windows that tracks your face through your webcam and scrolls to the next video whenever you raise your eyebrows. Includes built-in window targeting for **Streamtube** and **YouTube** Shorts.

![ibro-scroller App Preview](assets/app-preview.png)

## How It Works

![How ibro-scroller Works](assets/how-it-works.png)

## Download & Install (Windows `.exe`)

Choose **either** option below (you do not need both):

- **Option 1 — Installer ([`setup.exe`](setup.exe))**: Download and run `setup.exe` from this repository (or [Releases](https://github.com/VIshwas8977/ibro-scroller/releases)). It already includes the app, installs all dependencies (`mediapipe`, `opencv-python`, `Pillow`, `face_landmarker.task`), and creates the **ibro-scroller** Desktop shortcut.
- **Option 2 — Portable App (`ibro-scroller.exe`)**: Download `ibro-scroller.exe` from [Releases v1.0.0](https://github.com/VIshwas8977/ibro-scroller/releases/tag/v1.0.0) and double-click it to run with zero setup.

## Usage

1. Open **Streamtube** (or YouTube Shorts / Reels) on your laptop.
2. Double-click **`ibro-scroller.exe`** (or the **ibro-scroller** Desktop shortcut created by `setup.exe`).
3. Test your eyebrow raise on the live **Brow Raise** meter and adjust **Sensitivity** and **Cooldown (s)** if needed.
4. Click **Start Scrolling**, then raise your eyebrows to jump to the next Short.

## Built On

- **MediaPipe Face Landmarker** (`mediapipe` + Google's `face_landmarker.task` model) — real-time 478-point 3D facial landmark tracking and `browInnerUp` / `browOuterUpLeft` / `browOuterUpRight` blendshape scoring
- **OpenCV** (`opencv-python`) — webcam capture, image flipping, and drawing face/eyebrow landmark overlays
- **Tkinter & Pillow** — desktop preview window, live brow-raise meter, sensitivity/cooldown sliders, and target window picker
- **Windows `user32` `SendInput` API** (`ctypes`) — native mouse-wheel (`MOUSEEVENTF_WHEEL`), `Down Arrow` key events, and `EnumWindows` / `SetForegroundWindow` window targeting

## Privacy

- **100% Local Processing**: All face and eyebrow tracking runs locally on your own device.
- **Zero Data Collection**: No webcam video, images, facial landmarks, or personal data are ever saved, recorded, or sent to the developer, any third party, or any server.
- **No Invasion of Privacy**: After setup (which only downloads the official `face_landmarker.task` model if not already present), the app works completely offline with no telemetry or tracking.
