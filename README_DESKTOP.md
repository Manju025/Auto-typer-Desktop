# AutoTyper Desktop

Types text into any application or website as **real OS-level keyboard input** (not browser DOM manipulation), so it works regardless of JS frameworks, anti-automation checks, or "no paste" restrictions on the target field.

Built to solve a specific problem: some data-entry sites disable copy/paste and only let you type manually. AutoTyper Desktop reads the source text (either live off your screen or from an uploaded screenshot) using on-device OCR, then types it character-by-character wherever your cursor is focused — at a speed you control.

---

## Features

- **Fixed Text Mode** — type a pre-set block of text into any focused field with one hotkey press.
- **Live Capture Mode** — drag-select a region of your screen once (like a Snipping Tool), then re-capture and OCR that exact region on demand, typing the result straight into the focused field.
- **Upload Image Mode** — pick a screenshot from disk, review/edit the recognized text, then type it in.
- Adjustable typing speed (ms per character).
- Global hotkeys (work even when the app isn't focused): **F8** to type, **Esc** to stop mid-typing.
- On-device OCR via Tesseract — no cloud calls, no dictionary-based "autocorrection" (unlike Google Lens, which tends to mangle random alphanumeric strings by guessing toward real words).

---

## Requirements

- Python 3.8+
- [Tesseract OCR engine](https://github.com/tesseract-ocr/tesseract) (a separate program, not just a pip package) — only needed for Live Capture / Upload Image modes. Fixed Text Mode works without it.

---

## Installation & Setup

### 1. Clone the repo and install Python dependencies

```bash
git clone <this-repo-url>
cd <repo-folder>
pip install -r requirements_desktop.txt
```

This installs: `pynput`, `pyautogui`, `pytesseract`, `Pillow`.

### 2. Install Tesseract OCR (only needed for OCR modes)

- **Windows**: Download and run the installer from [UB-Mannheim's Tesseract build](https://github.com/UB-Mannheim/tesseract/wiki). After installing, open `autotyper_desktop_v2.py` and set:
  ```python
  TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
  ```
  (Only needed if it's not automatically found on your PATH — the app checks on startup and tells you either way.)

- **macOS**:
  ```bash
  brew install tesseract
  ```

- **Linux (Debian/Ubuntu)**:
  ```bash
  sudo apt install tesseract-ocr
  ```

### 3. Run the app

```bash
python autotyper_desktop_v2.py
```

A small window opens. The status bar under "OCR Mode" tells you immediately whether Tesseract was found.

---

## How to Use

### Fixed Text Mode
1. Leave "OCR Mode" unchecked (this is the default).
2. Paste/type your text into the box.
3. Set typing speed (ms per character — lower is faster).
4. Click **Arm**.
5. Click into any text field, anywhere on screen.
6. Press **F8**. It types your text there, character by character.
7. Press **Esc** anytime to stop mid-way.

### Live Capture Mode
Use this when the source text is already visible on your screen (e.g. a data-entry site showing a block of text to copy) and you want to re-read it fresh every time, in case it changes per field.

1. Check "OCR Mode" → select "Live Capture."
2. Click **Select Capture Region**. Your screen dims — drag a box tightly around the source text block, then release.
3. Click **Arm**.
4. Click into the target "type here" field.
5. Press **F8**. It re-screenshots that exact region, reads the text, cleans it up, and types it in.
6. Repeat step 5 for each new field — as long as the source text appears in the same screen position, you don't need to reselect the region. If the page scrolls or the text moves, re-select the region.

### Upload Image Mode
Use this when you already have a screenshot saved (e.g. captured from a phone or another window) rather than something visible live on your current screen.

1. Check "OCR Mode" → select "Upload Image."
2. Click **Choose Image File** and pick the screenshot.
3. Review the recognized text in the preview box — edit it directly if OCR got anything wrong.
4. Click **Arm**.
5. Click into the target field, press **F8** to type it in.

---

## Use Cases

- **Data entry with copy/paste disabled** — the original motivating case: a site shows random text you must retype manually into an adjacent box, with no way to copy it. Live Capture reads and retypes it for you.
- **Repetitive form filling** — Fixed Text Mode for filling the same value into many instances of a field across sessions.
- **Transcribing from screenshots** — Upload Image Mode for typing out text captured elsewhere (another device, a document scan, etc.) without manual retyping.
- **Any field that blocks paste** — since typing happens at the OS level via simulated keystrokes, it bypasses JavaScript `onpaste` blockers or read-only clipboard restrictions some sites use.

---

## Troubleshooting

- **"OCR failed" / Tesseract not found** — check the status line under the OCR Mode checkbox on startup. If it says not found, Tesseract isn't installed or isn't on PATH; set `TESSERACT_CMD` manually (see step 2 above).
- **Nothing types when I press F8** — make sure you clicked into the target field *before* pressing F8, and that you clicked **Arm** after making changes (settings aren't saved until you Arm).
- **Recognized text has mistakes** — since the OCR engine doesn't apply dictionary-based autocorrection, mistakes should be rare, but if you notice a *specific, consistent* misread (e.g. it always reads `0` as `O` in this exact font), you can add a fix in the `MANUAL_FIX_MAP` dictionary near the top of the script.
- **Global hotkeys not working on Linux** — the `keyboard`/`pynput` libraries may need to run with elevated permissions on some Linux setups for global hotkey capture; try running with `sudo` if F8/Esc aren't registering.

---

## Files

| File | Purpose |
|---|---|
| `autotyper_desktop_v2.py` | Main application |
| `requirements_desktop.txt` | Python dependencies |
