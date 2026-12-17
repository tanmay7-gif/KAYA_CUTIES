import ctypes
import ctypes.wintypes
import time
import mss
import numpy as np
import psutil


def _enable_dpi_awareness() -> None:
    """Ensure Win32 coordinates match physical screen pixels on scaled displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class WindowCapturer:
    """Stage 1: Captures active window metadata and pixels locally via Win32 + mss."""

    def __init__(self) -> None:
        _enable_dpi_awareness()
        self._user32 = ctypes.windll.user32
        self._dwmapi = ctypes.windll.dwmapi
        mss_cls = getattr(mss, "MSS", mss.mss)
        self._sct = mss_cls()

    def _get_window_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        rect = ctypes.wintypes.RECT()
        dwm_extended_frame_bounds = 9
        res = self._dwmapi.DwmGetWindowAttribute(
            hwnd,
            dwm_extended_frame_bounds,
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        if res != 0:
            self._user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return rect.left, rect.top, rect.right, rect.bottom

    def capture_active_window(self) -> tuple[np.ndarray, dict, float]:
        t0 = time.perf_counter()

        hwnd = self._user32.GetForegroundWindow()
        if not hwnd:
            raise RuntimeError("No active foreground window found.")

        length = self._user32.GetWindowTextLengthW(hwnd)
        title_buf = ctypes.create_unicode_buffer(length + 1)
        self._user32.GetWindowTextW(hwnd, title_buf, length + 1)

        pid = ctypes.wintypes.DWORD()
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            process_name = psutil.Process(pid.value).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            process_name = "unknown"

        left, top, right, bottom = self._get_window_rect(hwnd)

        # Clamp to virtual desktop bounds (handles maximized windows with -8px borders)
        virtual = self._sct.monitors[0]
        v_left, v_top = virtual["left"], virtual["top"]
        v_right = v_left + virtual["width"]
        v_bottom = v_top + virtual["height"]

        c_left = max(left, v_left)
        c_top = max(top, v_top)
        c_right = min(right, v_right)
        c_bottom = min(bottom, v_bottom)

        width = c_right - c_left
        height = c_bottom - c_top
        fallback_monitor = False
        if width <= 0 or height <= 0:
            # Fallback to primary monitor when foreground handle has zero area (e.g., desktop/minimized)
            primary = self._sct.monitors[1] if len(self._sct.monitors) > 1 else self._sct.monitors[0]
            region = {
                "left": primary["left"],
                "top": primary["top"],
                "width": primary["width"],
                "height": primary["height"],
            }
            width = primary["width"]
            height = primary["height"]
            fallback_monitor = True
        else:
            region = {"left": c_left, "top": c_top, "width": width, "height": height}
        sct_img = self._sct.grab(region)

        # Convert BGRA -> BGR in memory without PNG encoding overhead
        img_bgr = np.ascontiguousarray(np.asarray(sct_img)[:, :, :3])
        capture_ms = (time.perf_counter() - t0) * 1000

        info = {
            "hwnd": int(hwnd),
            "title": title_buf.value or "(untitled)",
            "process": process_name,
            "pid": int(pid.value),
            "width": width,
            "height": height,
            "fallback_monitor": fallback_monitor,
        }
        return img_bgr, info, capture_ms
