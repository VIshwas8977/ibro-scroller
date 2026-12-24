# ibro-scroller

Hands-free Shorts & Reels scroller for Windows that tracks your face through your webcam and scrolls to the next video whenever you raise your eyebrows. Includes built-in window targeting for **Streamtube** and **YouTube** Shorts.

![ibro-scroller App Preview](assets/app-preview.png)

## Features

- **Fine-tuned eyebrow tracking**: MediaPipe blendshape scoring (`browInnerUp` / `browOuterUpLeft` / `browOuterUpRight`) fed through an exponential moving average with a user-adjustable **Response Smoothing** slider.
- **Hysteresis**: a scroll fires on the rising edge (score crossing **Sensitivity**); the trigger only re-arms after the score falls below 60% of the threshold, so one eyebrow raise scrolls once.
- **Cooldown**: control how long the app waits between scrolls.
- **Modern UI**: live preview with camera resolution / FPS readout, an eyebrow meter (green -> amber -> red, with a threshold marker), target window picker with refresh, scroll method (Mouse Wheel / Down Arrow), a **Scroll Now** button, and a scroll history.
- All processing is local; nothing is recorded.

## How It Works

![How ibro-scroller Works](assets/how-it-works.png)

## Download & Install (Windows `.exe`)

Choose **either** option below (you do not need both):

- **Option 1 - Installer ([`setup.exe`](setup.exe))**: Download and run `setup.exe` from this repository (or [Releases](https://github.com/VIshwas8977/ibro-scroller/releases)). It already includes the app, installs all dependencies (`mediapipe`, `opencv-python`, `Pillow`, `face_landmarker.task`), and creates the **ibro-scroller** Desktop shortcut.
- **Option 2 - Portable App ([`ibro-scroller.exe`](https://github.com/VIshwas8977/ibro-scroller/releases/tag/v1.0.0))**: Download `ibro-scroller.exe` from [Releases v1.0.0](https://github.com/VIshwas8977/ibro-scroller/releases/tag/v1.0.0) and double-click it to run with zero setup.

## Usage

1. Open **Streamtube** (or YouTube Shorts / Reels) on your laptop.
2. Double-click **`ibro-scroller.exe`** (or the **ibro-scroller** Desktop shortcut created by `setup.exe`).
3. Test your eyebrow raise on the live **Brow Raise** meter and adjust **Sensitivity**, **Response Smoothing** and **Cooldown (s)** if needed.
4. Click **Start Scrolling**, then raise your eyebrows to jump to the next Short.
5. Use **Scroll Now** to scroll manually, and pick a target window in **Target App** if Auto does not find Streamtube or YouTube.

## Built On

- **MediaPipe Face Landmarker** (`mediapipe` + Google's `face_landmarker.task` model) - real-time 478-point 3D facial landmark tracking and `browInnerUp` / `browOuterUpLeft` / `browOuterUpRight` blendshape scoring
- **OpenCV** (`opencv-python`) - webcam capture, image flipping, and drawing face/eyebrow landmark overlays
- **Tkinter & Pillow** - desktop preview window, live brow-raise meter, sensitivity/cooldown/response-smoothing sliders, target window picker, scroll method picker, scroll history, and manual scroll button
- **Windows `user32` `SendInput` API** (`ctypes`) - native mouse-wheel (`MOUSEEVENTF_WHEEL`), `Down Arrow` key events, and `EnumWindows` / `SetForegroundWindow` window targeting

## Privacy

- **100% Local Processing**: All face and eyebrow tracking runs locally on your own device.
- **Zero Data Collection**: No webcam video, images, facial landmarks, or personal data are ever saved, recorded, or sent to the developer, any third party, or any server.
- **No Invasion of Privacy**: After setup (which only downloads the official `face_landmarker.task` model if not already present), the app works completely offline with no telemetry or tracking.
