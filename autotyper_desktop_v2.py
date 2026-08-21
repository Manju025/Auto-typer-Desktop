"""
AutoTyper Desktop
-----------------
Types saved text as REAL keyboard input (via the OS, not the browser DOM),
so it works on literally any application or website, regardless of what
JS framework or anti-automation checks it uses.

THREE MODES:

  Fixed Text Mode (original):
    1. Paste your text into the box, set a typing speed, click "Arm".
    2. Click into the target input field anywhere on your screen.
    3. Press F8 to type that text there.

  OCR Mode — Live Capture:
    1. Check "OCR Mode", choose "Live Capture".
    2. Click "Select Capture Region" — your screen dims, drag a box around
       the field's source text (like a Snipping Tool). Release to confirm.
       The size is whatever you drew — no manual numbers needed.
    3. Click into the target "Type here" field.
    4. Press F8 — it re-captures that exact region, reads the text, cleans
       it up, and types it into the focused field.
       (Repeat step 4 for each field — the region stays saved until you
       select a new one, e.g. if the site scrolls to a new field position.)

  OCR Mode — Upload Image:
    1. Check "OCR Mode", choose "Upload Image".
    2. Click "Choose Image File" and pick a screenshot from disk.
    3. The recognized text shows in the preview box below (editable).
    4. Click into the target field, then press F8 to type that text.

  In all modes: press Esc anytime to stop mid-typing.

Requires:
  pip install pynput pyautogui pytesseract Pillow

  OCR modes also need the Tesseract OCR engine itself installed
  (separate program, not just the pip package). If you've already
  installed it and added it to PATH, this script should find it
  automatically — the status bar confirms this on startup.
  If it can't be found, set TESSERACT_CMD below to the full path
  of the tesseract executable.

Tkinter ships with the standard Python installer on Windows/macOS.
"""

import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from pynput.keyboard import Controller, GlobalHotKeys

try:
    import pyautogui
    import pytesseract
    from PIL import Image
    OCR_LIBS_AVAILABLE = True
except ImportError:
    OCR_LIBS_AVAILABLE = False

APP_TITLE = "AutoTyper Desktop"
START_HOTKEY = "<f8>"
STOP_HOTKEY = "<esc>"
PRE_TYPE_DELAY_SEC = 0.3  # small buffer so the F8 keypress itself doesn't interfere

# If Tesseract isn't auto-detected on your PATH, set the full path here.
# Example (Windows): r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSERACT_CMD = ""
if OCR_LIBS_AVAILABLE and TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


def check_tesseract():
    """Returns (ok: bool, message: str)."""
    if not OCR_LIBS_AVAILABLE:
        return False, "OCR libraries not installed (pyautogui / pytesseract / Pillow)."
    try:
        version = pytesseract.get_tesseract_version()
        return True, f"Tesseract found (v{version})."
    except Exception as e:
        return False, f"Tesseract not found: {e}"


# ---------------------------------------------------------------------------
# OCR text cleanup. Field text here is random alphanumeric/symbols (not real
# words), and Tesseract — unlike Google Lens — doesn't apply dictionary-based
# "correction", so most of the 0->O / r->x / l->1 style mistakes you saw with
# Lens shouldn't happen here. This just fixes line-wrap join artifacts.
def clean_ocr_text(raw: str) -> str:
    text = raw.replace("\r", "")
    text = " ".join(line.strip() for line in text.split("\n") if line.strip())
    while "  " in text:
        text = text.replace("  ", " ")
    return text.strip()


# Optional targeted fixes — only add a rule here after you've confirmed
# Tesseract makes a SPECIFIC, CONSISTENT mistake on this font.
MANUAL_FIX_MAP = {
    # "x": "r",
    # "1": "l",
    # "0": "O",
}


def apply_manual_fixes(text: str) -> str:
    if not MANUAL_FIX_MAP:
        return text
    return "".join(MANUAL_FIX_MAP.get(c, c) for c in text)


# ---------------------------------------------------------------------------
class RegionSelector:
    """Full-screen dimmed overlay for drag-to-select a screen region,
    like a Snipping Tool. Calls on_selected(left, top, width, height)
    with absolute screen coordinates, or on_cancel() if Esc is pressed
    or the drag was too small."""

    def __init__(self, root, on_selected, on_cancel=None):
        self.on_selected = on_selected
        self.on_cancel = on_cancel
        self.start_x = None
        self.start_y = None
        self.rect_id = None

        self.overlay = tk.Toplevel(root)
        self.overlay.attributes("-fullscreen", True)
        self.overlay.attributes("-alpha", 0.35)
        self.overlay.configure(bg="black")
        self.overlay.attributes("-topmost", True)
        self.overlay.config(cursor="cross")

        self.canvas = tk.Canvas(self.overlay, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.create_text(
            self.overlay.winfo_screenwidth() // 2, 40,
            text="Drag a box around the field's text — Esc to cancel",
            fill="white", font=("Segoe UI", 14, "bold")
        )

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.overlay.bind("<Escape>", self._on_esc)
        self.overlay.focus_force()

    def _on_press(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.rect_id:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="#9dfa4c", width=2
        )

    def _on_drag(self, event):
        if self.rect_id:
            self.canvas.coords(self.rect_id, self.start_x, self.start_y, event.x, event.y)

    def _on_release(self, event):
        left = min(self.start_x, event.x)
        top = min(self.start_y, event.y)
        width = abs(event.x - self.start_x)
        height = abs(self.start_y - event.y)
        self.overlay.destroy()

        if width < 10 or height < 10:
            if self.on_cancel:
                self.on_cancel()
            return

        self.on_selected(left, top, width, height)

    def _on_esc(self, event):
        self.overlay.destroy()
        if self.on_cancel:
            self.on_cancel()


class AutoTyperApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("460x640")
        self.root.minsize(420, 580)

        self.kb = Controller()
        self.armed_text = ""
        self.speed_ms = 60
        self.is_typing = False
        self.stop_requested = False
        self._type_lock = threading.Lock()

        self.ocr_mode = False
        self.ocr_source = "live"  # "live" or "upload"
        self.capture_region = None  # (left, top, width, height)
        self.uploaded_text = ""

        self._build_ui()
        self._start_hotkeys()
        self._check_tesseract_on_startup()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- UI ----------

    def _build_ui(self):
        pad = {"padx": 12, "pady": 6}

        title = ttk.Label(self.root, text="AutoTyper Desktop", font=("Segoe UI", 14, "bold"))
        title.pack(anchor="w", **pad)

        # --- OCR mode toggle ---
        ocr_frame = ttk.Frame(self.root)
        ocr_frame.pack(fill="x", padx=12, pady=(0, 4))
        self.ocr_var = tk.BooleanVar(value=False)
        self.ocr_check = ttk.Checkbutton(
            ocr_frame, text="OCR Mode (read field text instead of typing fixed text)",
            variable=self.ocr_var, command=self._on_ocr_toggle
        )
        self.ocr_check.pack(anchor="w")

        self.tesseract_status_var = tk.StringVar(value="")
        ttk.Label(ocr_frame, textvariable=self.tesseract_status_var, foreground="#888",
                  wraplength=420, justify="left").pack(anchor="w")

        # --- Fixed text box (used when OCR mode is off) ---
        self.text_label = ttk.Label(self.root, text="Text to type")
        self.text_box = tk.Text(self.root, height=6, wrap="word", font=("Consolas", 10))

        # --- OCR source choice (live capture vs upload) ---
        self.ocr_source_frame = ttk.Frame(self.root)
        self.source_var = tk.StringVar(value="live")
        ttk.Radiobutton(self.ocr_source_frame, text="Live Capture (select a region on screen)",
                         variable=self.source_var, value="live",
                         command=self._on_source_change).pack(anchor="w")
        ttk.Radiobutton(self.ocr_source_frame, text="Upload Image (pick a screenshot file)",
                         variable=self.source_var, value="upload",
                         command=self._on_source_change).pack(anchor="w")

        # --- Live capture controls ---
        self.live_frame = ttk.Frame(self.root)
        self.select_region_btn = ttk.Button(
            self.live_frame, text="Select Capture Region…", command=self._select_region
        )
        self.select_region_btn.pack(anchor="w", pady=(4, 2))
        self.region_status_var = tk.StringVar(value="No region selected yet.")
        ttk.Label(self.live_frame, textvariable=self.region_status_var,
                  foreground="#555", wraplength=420, justify="left").pack(anchor="w")

        # --- Upload controls ---
        self.upload_frame = ttk.Frame(self.root)
        self.upload_btn = ttk.Button(
            self.upload_frame, text="Choose Image File…", command=self._choose_image
        )
        self.upload_btn.pack(anchor="w", pady=(4, 2))
        ttk.Label(self.upload_frame, text="Recognized text (editable before typing):",
                  foreground="#555").pack(anchor="w", pady=(4, 0))
        self.preview_box = tk.Text(self.upload_frame, height=5, wrap="word", font=("Consolas", 9))
        self.preview_box.pack(fill="both", expand=True, pady=(2, 0))

        speed_frame = ttk.Frame(self.root)
        speed_frame.pack(fill="x", **pad)
        ttk.Label(speed_frame, text="Speed (ms per character):").pack(side="left")
        self.speed_var = tk.StringVar(value="60")
        ttk.Entry(speed_frame, textvariable=self.speed_var, width=8).pack(side="left", padx=8)
        ttk.Label(speed_frame, text="(lower = faster)").pack(side="left")

        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(fill="x", **pad)
        self.arm_btn = ttk.Button(btn_frame, text="Arm", command=self.arm)
        self.arm_btn.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self.disarm_btn = ttk.Button(btn_frame, text="Disarm", command=self.disarm)
        self.disarm_btn.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self.info_var = tk.StringVar()
        ttk.Label(self.root, textvariable=self.info_var, justify="left", foreground="#555",
                  wraplength=420).pack(anchor="w", padx=12, pady=(4, 0))

        self.status_var = tk.StringVar(value="Not armed.")
        status = ttk.Label(self.root, textvariable=self.status_var, foreground="#0a7d00",
                            font=("Segoe UI", 9, "bold"), wraplength=420, justify="left")
        status.pack(anchor="w", padx=12, pady=10)

        # place text_label/text_box now (default: fixed text mode visible)
        self.text_label.pack(anchor="w", padx=12)
        self.text_box.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        self._refresh_mode_ui()

    def _check_tesseract_on_startup(self):
        ok, msg = check_tesseract()
        self.tesseract_status_var.set(("✓ " if ok else "⚠ ") + msg)
        if not ok:
            self.ocr_check.state(["disabled"])

    def _on_ocr_toggle(self):
        self.ocr_mode = self.ocr_var.get()
        self._refresh_mode_ui()

    def _on_source_change(self):
        self.ocr_source = self.source_var.get()
        self._refresh_mode_ui()

    def _refresh_mode_ui(self):
        # hide everything mode-specific first
        self.text_label.pack_forget()
        self.text_box.pack_forget()
        self.ocr_source_frame.pack_forget()
        self.live_frame.pack_forget()
        self.upload_frame.pack_forget()

        if self.ocr_mode:
            self.ocr_source_frame.pack(fill="x", padx=12, pady=(0, 4))
            if self.ocr_source == "live":
                self.live_frame.pack(fill="x", padx=12, pady=(0, 8))
                self.info_var.set(
                    "How to use (Live Capture):\n"
                    "1. Click 'Select Capture Region', drag a box around the field's text, release.\n"
                    "2. Click Arm.\n"
                    "3. Click into the target field, press F8 — it re-captures that region, reads it, "
                    "and types it in.\n"
                    "4. Press Esc anytime to stop."
                )
            else:
                self.upload_frame.pack(fill="both", expand=True, padx=12, pady=(0, 8))
                self.info_var.set(
                    "How to use (Upload Image):\n"
                    "1. Click 'Choose Image File' and pick a screenshot.\n"
                    "2. Check/edit the recognized text below, click Arm.\n"
                    "3. Click into the target field, press F8 to type it in.\n"
                    "4. Press Esc anytime to stop."
                )
        else:
            self.text_label.pack(anchor="w", padx=12)
            self.text_box.pack(fill="both", expand=True, padx=12, pady=(0, 8))
            self.info_var.set(
                "How to use (Fixed Text Mode):\n"
                "1. Enter text above, set speed, click Arm.\n"
                "2. Click into the target field anywhere on screen.\n"
                "3. Press F8 to start typing there.\n"
                "4. Press Esc anytime to stop."
            )

    # ---------- Live capture: region selection ----------

    def _select_region(self):
        self.root.withdraw()  # hide main window so it isn't captured/in the way
        self.root.after(150, self._launch_selector)

    def _launch_selector(self):
        def on_selected(left, top, width, height):
            self.capture_region = (left, top, width, height)
            self.root.deiconify()
            self.region_status_var.set(f"✓ Region selected: {width}x{height}px at ({left}, {top})")

        def on_cancel():
            self.root.deiconify()
            if not self.capture_region:
                self.region_status_var.set("No region selected yet.")

        RegionSelector(self.root, on_selected, on_cancel)

    # ---------- Upload image ----------

    def _choose_image(self):
        path = filedialog.askopenfilename(
            title="Choose a screenshot to read",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.webp"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            img = Image.open(path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Couldn't open that image: {e}")
            return

        self._set_status("Reading uploaded image…", color="#b06a00")
        threading.Thread(target=self._ocr_uploaded_image, args=(img,), daemon=True).start()

    def _ocr_uploaded_image(self, img):
        try:
            raw_text = pytesseract.image_to_string(img, config="--psm 6")
        except Exception as e:
            self._set_status(f"OCR failed: {e}", color="#b00")
            return
        text = apply_manual_fixes(clean_ocr_text(raw_text))

        def update():
            self.preview_box.delete("1.0", "end")
            self.preview_box.insert("1.0", text)
        self.root.after(0, update)
        self._set_status("✓ Text recognized — check/edit it below, then click Arm.", color="#0a7d00")

    # ---------- Arm / Disarm ----------

    def arm(self):
        try:
            speed = int(self.speed_var.get())
            if speed < 1:
                raise ValueError
        except ValueError:
            messagebox.showwarning(APP_TITLE, "Speed must be a whole number of milliseconds (1 or higher).")
            return
        self.speed_ms = speed

        if self.ocr_mode:
            ok, msg = check_tesseract()
            if not ok:
                messagebox.showwarning(APP_TITLE, msg)
                return

            if self.ocr_source == "live":
                if not self.capture_region:
                    messagebox.showwarning(APP_TITLE, "Select a capture region first.")
                    return
                w, h = self.capture_region[2], self.capture_region[3]
                self._set_status(
                    f"Armed ✓ (Live Capture, {w}x{h}px region)\n"
                    f"Click into a field, press F8. Esc to stop.",
                    color="#0a7d00",
                )
            else:
                text = self.preview_box.get("1.0", "end-1c").strip()
                if not text:
                    messagebox.showwarning(APP_TITLE, "Upload an image first — no recognized text yet.")
                    return
                self.uploaded_text = text
                preview = text[:40] + ("…" if len(text) > 40 else "")
                self._set_status(
                    f'Armed ✓  ("{preview}")\n'
                    f"Click into a field, press F8. Esc to stop.",
                    color="#0a7d00",
                )
        else:
            text = self.text_box.get("1.0", "end-1c")
            if not text:
                messagebox.showwarning(APP_TITLE, "Type something first — the text box is empty.")
                return
            self.armed_text = text
            preview = text[:40] + ("…" if len(text) > 40 else "")
            self._set_status(
                f'Armed ✓  ("{preview}")\n'
                f"Click into any field, then press F8 to type. Esc to stop.",
                color="#0a7d00",
            )

    def disarm(self):
        self.armed_text = ""
        self.uploaded_text = ""
        self._set_status("Disarmed. Not armed.", color="#555")

    def _set_status(self, text, color="#555"):
        def update():
            self.status_var.set(text)
        self.root.after(0, update)

    # ---------- Hotkeys ----------

    def _start_hotkeys(self):
        self.hotkey_listener = GlobalHotKeys({
            START_HOTKEY: self._on_start_hotkey,
            STOP_HOTKEY: self._on_stop_hotkey,
        })
        self.hotkey_listener.start()

    def _on_start_hotkey(self):
        if self.is_typing:
            return  # already typing, ignore repeat presses

        if self.ocr_mode:
            ok, msg = check_tesseract()
            if not ok:
                self._set_status(msg, color="#b00")
                return
            if self.ocr_source == "live":
                if not self.capture_region:
                    self._set_status("No region selected. Select one and Arm first.", color="#b00")
                    return
                threading.Thread(target=self._capture_and_type, daemon=True).start()
            else:
                if not self.uploaded_text:
                    self._set_status("Nothing armed. Upload an image and Arm first.", color="#b00")
                    return
                threading.Thread(target=self._type_now, args=(self.uploaded_text,), daemon=True).start()
        else:
            if not self.armed_text:
                self._set_status("F8 pressed, but nothing is armed. Click Arm first.", color="#b00")
                return
            threading.Thread(target=self._type_now, args=(self.armed_text,), daemon=True).start()

    def _on_stop_hotkey(self):
        if self.is_typing:
            self.stop_requested = True

    # ---------- Live capture ----------

    def _capture_and_type(self):
        self._set_status("Capturing…", color="#b06a00")
        left, top, width, height = self.capture_region

        try:
            screenshot = pyautogui.screenshot(region=(left, top, width, height))
        except Exception as e:
            self._set_status(f"Screenshot failed: {e}", color="#b00")
            return

        self._set_status("Reading text…", color="#b06a00")
        try:
            raw_text = pytesseract.image_to_string(screenshot, config="--psm 6")
        except Exception as e:
            self._set_status(
                f"OCR failed: {e}  (Tesseract status: {check_tesseract()[1]})",
                color="#b00",
            )
            return

        text = apply_manual_fixes(clean_ocr_text(raw_text))
        if not text:
            self._set_status("Couldn't read any text there. Try re-selecting the region.", color="#b00")
            return

        self._type_now(text)

    # ---------- Typing ----------

    def _type_now(self, text):
        with self._type_lock:
            self.is_typing = True
            self.stop_requested = False
            self._set_status("Typing… (Esc to stop)", color="#b06a00")

            time.sleep(PRE_TYPE_DELAY_SEC)
            delay_sec = self.speed_ms / 1000.0

            try:
                for ch in text:
                    if self.stop_requested:
                        self._set_status("Stopped.", color="#b00")
                        break
                    self.kb.type(ch)
                    time.sleep(delay_sec)
                else:
                    self._set_status("Done typing. Press F8 again to repeat (still armed).", color="#0a7d00")
            except Exception as e:
                self._set_status(f"Error while typing: {e}", color="#b00")
            finally:
                self.is_typing = False
                self.stop_requested = False

    # ---------- Shutdown ----------

    def _on_close(self):
        try:
            self.hotkey_listener.stop()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    app = AutoTyperApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
