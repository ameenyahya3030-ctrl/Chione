import ctypes
import random
import threading
import time
from ctypes import wintypes

import win32api
import win32con
import win32gui

from utils.window import find_game_window, is_foreground_window

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

ULONG_PTR = ctypes.c_size_t

# Low-level mouse hook flags and messages. They let us ignore our own
# injected clicks when we track the physical mouse buttons.
LLMHF_INJECTED = 0x00000001
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


# INPUT is 40 bytes on 64-bit Windows and 28 bytes on 32-bit Windows.
EXPECTED_INPUT_SIZE = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
INPUT_STRUCT_SIZE = ctypes.sizeof(INPUT)

user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.mouse_event.argtypes = (
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ULONG_PTR,
)
user32.mouse_event.restype = None


# Shared stats for the GUI status bar. All updates use the lock.
_STATS_LOCK = threading.Lock()
CLICK_STATS = {
    "clicks": 0,
    "sendinput_ok": 0,
    "sendinput_fail": 0,
    "mouse_event_ok": 0,
    "mouse_event_fail": 0,
    "message_ok": 0,
    "last_method": "none",
    "last_ok": None,
    "last_error": 0,
    "last_sendinput_error": 0,
    "last_exception": "",
    "active_loops": 0,
    "state": "inactive",
    "input_size": INPUT_STRUCT_SIZE,
}


def _record_sendinput(ok, error):
    with _STATS_LOCK:
        if ok:
            CLICK_STATS["sendinput_ok"] += 1
            CLICK_STATS["last_sendinput_error"] = 0
            CLICK_STATS["last_error"] = 0
        else:
            CLICK_STATS["sendinput_fail"] += 1
            CLICK_STATS["last_sendinput_error"] = error
            CLICK_STATS["last_error"] = error
        CLICK_STATS["last_method"] = "SendInput"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_mouse_event(ok, error):
    with _STATS_LOCK:
        if ok:
            CLICK_STATS["mouse_event_ok"] += 1
            CLICK_STATS["last_error"] = 0
        else:
            CLICK_STATS["mouse_event_fail"] += 1
            CLICK_STATS["last_error"] = error
        CLICK_STATS["last_method"] = "mouse_event"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_message(ok):
    with _STATS_LOCK:
        if ok:
            CLICK_STATS["message_ok"] += 1
            CLICK_STATS["last_error"] = 0
            CLICK_STATS["last_sendinput_error"] = 0
        CLICK_STATS["last_method"] = "message"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_click():
    with _STATS_LOCK:
        CLICK_STATS["clicks"] += 1


def _set_loop_state(state):
    with _STATS_LOCK:
        CLICK_STATS["state"] = state


def _record_loop_exception(exc):
    with _STATS_LOCK:
        CLICK_STATS["state"] = f"loop error: {type(exc).__name__}"
        CLICK_STATS["last_exception"] = str(exc)


def _loop_started():
    with _STATS_LOCK:
        CLICK_STATS["active_loops"] += 1
        CLICK_STATS["state"] = "starting"


def _loop_stopped():
    with _STATS_LOCK:
        CLICK_STATS["active_loops"] = max(0, CLICK_STATS["active_loops"] - 1)
        if CLICK_STATS["active_loops"] == 0:
            CLICK_STATS["state"] = "inactive"


def describe_click_status():
    """Return (short text, color level) for the GUI status bar."""
    with _STATS_LOCK:
        stats = dict(CLICK_STATS)
    clicks = stats["clicks"]
    if stats["active_loops"] <= 0:
        return f"Clicks: {clicks} | clicker off", "normal"

    state = stats.get("state", "")
    if state.startswith("loop error"):
        return f"Clicks: {clicks} | {state}", "error"

    if stats["last_ok"] is False:
        method = stats["last_method"]
        if method == "SendInput":
            detail = f"SendInput err {stats['last_error']}"
        elif method == "mouse_event":
            detail = f"mouse err {stats['last_error']}"
            if stats["last_sendinput_error"]:
                detail = f"SendInput err {stats['last_sendinput_error']}, " + detail
        else:
            detail = "message failed"
        return f"Clicks: {clicks} | {detail}", "error"

    if state.startswith("wait:"):
        level = "good" if (clicks > 0 and stats["last_ok"]) else "warn"
        return f"Clicks: {clicks} | {state}", level

    if stats["last_ok"]:
        if stats["last_method"] == "mouse_event" and stats["last_sendinput_error"]:
            detail = f"mouse OK (SendInput err {stats['last_sendinput_error']})"
        else:
            detail = f"{stats['last_method']} OK"
        return f"Clicks: {clicks} | {detail}", "good"

    return f"Clicks: {clicks} | {state or 'starting'}", "warn"


# Physical mouse button state. Our synthetic mouse-up events change the
# system key state, so GetAsyncKeyState alone cancels "Hold Leftclick".
# A pynput low-level hook tracks only events that are not injected.
_MOUSE_STATE_LOCK = threading.Lock()
_MOUSE_LISTENER = None
_PHYSICAL_BUTTONS = {"left": False, "right": False}


def _ensure_mouse_listener():
    global _MOUSE_LISTENER
    if _MOUSE_LISTENER is not None:
        return _MOUSE_LISTENER
    with _MOUSE_STATE_LOCK:
        if _MOUSE_LISTENER is not None:
            return _MOUSE_LISTENER
        listener = False
        try:
            _PHYSICAL_BUTTONS["left"] = bool(win32api.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
            _PHYSICAL_BUTTONS["right"] = bool(win32api.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
        except Exception:
            pass
        try:
            from pynput import mouse

            def win32_event_filter(msg, data):
                # Ignore injected events (our own SendInput / mouse_event clicks).
                if getattr(data, "flags", 0) & LLMHF_INJECTED:
                    return True
                if msg == WM_LBUTTONDOWN:
                    _PHYSICAL_BUTTONS["left"] = True
                elif msg == WM_LBUTTONUP:
                    _PHYSICAL_BUTTONS["left"] = False
                elif msg == WM_RBUTTONDOWN:
                    _PHYSICAL_BUTTONS["right"] = True
                elif msg == WM_RBUTTONUP:
                    _PHYSICAL_BUTTONS["right"] = False
                return True

            listener = mouse.Listener(win32_event_filter=win32_event_filter)
            listener.daemon = True
            listener.start()
        except Exception:
            listener = False
        _MOUSE_LISTENER = listener
    return _MOUSE_LISTENER


def is_physical_button_down(button):
    """Return True when the user physically holds the given mouse button."""
    listener = _ensure_mouse_listener()
    if listener and getattr(listener, "is_alive", lambda: False)():
        return bool(_PHYSICAL_BUTTONS.get(button, False))
    vk = VK_RBUTTON if button == "right" else VK_LBUTTON
    try:
        return bool(win32api.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def _send_input_mouse(flag):
    """Send a real mouse event with SendInput, falling back to mouse_event."""
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.u.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)

    sent = 0
    sendinput_error = 0
    if INPUT_STRUCT_SIZE == EXPECTED_INPUT_SIZE:
        ctypes.set_last_error(0)
        try:
            sent = int(user32.SendInput(1, ctypes.byref(inp), INPUT_STRUCT_SIZE))
        except Exception:
            sent = 0
            sendinput_error = ctypes.get_last_error() or -1
        else:
            if not sent:
                sendinput_error = ctypes.get_last_error() or -1
    else:
        sendinput_error = 87  # ERROR_INVALID_PARAMETER

    if sent:
        _record_sendinput(True, 0)
        return True

    _record_sendinput(False, sendinput_error)

    ctypes.set_last_error(0)
    mouse_error = 0
    try:
        user32.mouse_event(flag, 0, 0, 0, 0)
        mouse_error = ctypes.get_last_error()
    except Exception:
        mouse_error = ctypes.get_last_error() or -1

    if mouse_error:
        _record_mouse_event(False, mouse_error)
        return False
    _record_mouse_event(True, 0)
    return True


def _system_mouse_button(button, down):
    if button == "right":
        flag = MOUSEEVENTF_RIGHTDOWN if down else MOUSEEVENTF_RIGHTUP
    else:
        flag = MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP
    return _send_input_mouse(flag)


def _window_message_button(target, param, button, down):
    if button == "right":
        msg = win32con.WM_RBUTTONDOWN if down else win32con.WM_RBUTTONUP
        wparam = win32con.MK_RBUTTON if down else 0
    else:
        msg = win32con.WM_LBUTTONDOWN if down else win32con.WM_LBUTTONUP
        wparam = win32con.MK_LBUTTON if down else 0
    try:
        win32api.SendMessage(target, msg, wparam, param)
        _record_message(True)
        return True
    except Exception:
        _record_message(False)
        return False


def send_mouse_button(target, param, button, down):
    """Use SendInput for the focused game; use window messages as fallback."""
    if is_foreground_window(target):
        ok = _system_mouse_button(button, down)
    else:
        ok = _window_message_button(target, param, button, down)
    if ok and down:
        _record_click()
    return ok


def find_win_pos():
    title = find_game_window()
    if not title:
        return None, None

    x, y = win32gui.GetCursorPos()
    try:
        rel_x, rel_y = win32gui.ScreenToClient(title, (x, y))
    except Exception:
        return None, None

    param = win32api.MAKELONG(rel_x, rel_y)
    return title, param


def click_mouse(title, param, button, bblock=None):
    if not bblock:
        send_mouse_button(title, param, button, True)
        send_mouse_button(title, param, button, False)
    else:
        send_mouse_button(title, param, button, True)


def shake_effect(shake):
    if shake == 0:
        return None

    currentPos = win32api.GetCursorPos()

    direction = random.randint(0, 3)
    pixels = random.randint(-shake, shake)

    direction_map = {
        0: (1, -1),
        1: (-1, 1),
        2: (1, 1),
        3: (-1, -1),
    }

    x_adjust, y_adjust = direction_map[direction]
    new_pos = (currentPos[0] + x_adjust * pixels, currentPos[1] + y_adjust * pixels)
    try:
        win32api.SetCursorPos(new_pos)
    except Exception:
        pass


def precise_wait(duration):
    """Sleep most of the wait, then spin-wait the last 1-2 ms."""
    if duration <= 0:
        return
    deadline = time.perf_counter() + duration
    spin_margin = random.uniform(0.001, 0.002)
    sleep_time = duration - spin_margin
    if sleep_time > 0.0005:
        time.sleep(sleep_time)
    while time.perf_counter() < deadline:
        pass


class HumanizedClickEngine:
    """Generate Gaussian click intervals, hold durations, drift, and micro-drops."""

    def __init__(self):
        now = time.perf_counter()
        self.next_drop_time = now + random.uniform(3.0, 6.0)
        self.drop_until = 0.0
        self.drop_multiplier = 1.0
        self.drift_multiplier = 1.0
        self.next_drift_time = now + random.uniform(1.5, 3.5)

    def _cps_multiplier(self, now):
        if now >= self.next_drift_time:
            self.drift_multiplier = min(
                1.05,
                max(0.95, self.drift_multiplier + random.gauss(0.0, 0.012)),
            )
            self.next_drift_time = now + random.uniform(1.5, 3.5)

        if now >= self.next_drop_time:
            self.drop_multiplier = random.uniform(0.72, 0.88)
            self.drop_until = now + random.uniform(0.25, 0.75)
            self.next_drop_time = now + random.uniform(3.0, 6.5)

        if now >= self.drop_until:
            self.drop_multiplier = 1.0

        return self.drift_multiplier * self.drop_multiplier

    def sample_interval(self, cps, randomize):
        now = time.perf_counter()
        base_cps = max(1.0, float(cps))
        effective_cps = max(1.0, base_cps * self._cps_multiplier(now))
        jitter = max(0.0, float(randomize))
        sigma = max(0.05, effective_cps * 0.035 + jitter * 0.25)
        spread = max(0.25, jitter * 0.85 + effective_cps * 0.08)
        lower = max(1.0, effective_cps - spread)
        upper = min(40.0, effective_cps + spread)
        sampled_cps = max(lower, min(upper, random.gauss(effective_cps, sigma)))
        return 1.0 / sampled_cps

    def sample_click_timing(self, cps, randomize, bblock=False):
        interval = self.sample_interval(cps, randomize)
        if bblock:
            return 0.0, interval, interval

        hold_center = min(0.045, max(0.012, interval * 0.28))
        hold = random.gauss(hold_center, max(0.002, hold_center * 0.22))
        hold_min = 0.006
        hold_max = min(0.08, max(hold_min, interval * 0.55))
        hold = min(hold_max, max(hold_min, hold))

        release_jitter = max(0.0015, interval * 0.04)
        release = interval - hold + random.gauss(0.0, release_jitter)
        release = max(0.002, release)
        return hold, release, hold + release


def _right_blockhit(target, param):
    send_mouse_button(target, param, "right", True)
    precise_wait(random.uniform(0.01, 0.025))
    send_mouse_button(target, param, "right", False)


def leftclick(self, module, clicks_per_second, randomize, shake, blockhit, hold, bblock, button):
    engine = HumanizedClickEngine()
    button_is_down = False
    _loop_started()
    try:
        while self.module_states.get(module):
            try:
                if not self.currently_in_foreground:
                    _set_loop_state("wait: focus")
                    time.sleep(0.05)
                    continue

                if self.currently_in_menu:
                    _set_loop_state("wait: menu")
                    time.sleep(0.05)
                    continue

                if hold and not is_physical_button_down(button):
                    _set_loop_state("wait: hold")
                    time.sleep(0.02)
                    continue

                target, param = find_win_pos()
                if not target:
                    _set_loop_state("wait: game window")
                    time.sleep(0.1)
                    continue

                _set_loop_state("clicking")
                hold_duration, release_delay, _ = engine.sample_click_timing(
                    clicks_per_second, randomize, bblock
                )

                if bblock:
                    if send_mouse_button(target, param, button, True):
                        button_is_down = True
                    if random.randint(1, 200) <= blockhit:
                        _right_blockhit(target, param)
                    shake_effect(shake)
                    precise_wait(release_delay)
                else:
                    if send_mouse_button(target, param, button, True):
                        button_is_down = True
                    precise_wait(hold_duration)
                    if send_mouse_button(target, param, button, False):
                        button_is_down = False
                    if random.randint(1, 200) <= blockhit:
                        _right_blockhit(target, param)
                    shake_effect(shake)
                    precise_wait(release_delay)
            except Exception as exc:
                _record_loop_exception(exc)
                time.sleep(0.1)
    finally:
        if button_is_down:
            _system_mouse_button(button, False)
        _loop_stopped()


def thread_lclick(self, module, slider, randomize, shake, blockhit, hold, bblock, button="left"):
    threading.Thread(
        target=leftclick,
        args=(self, module, slider, randomize, shake, blockhit, hold, bblock, button),
        daemon=True,
    ).start()


def rightclick(self, module, clicks_per_second, randomize, shake, hold, eat, button):
    engine = HumanizedClickEngine()
    button_is_down = False
    _loop_started()
    try:
        while self.module_states.get(module):
            try:
                if not self.currently_in_foreground:
                    _set_loop_state("wait: focus")
                    time.sleep(0.05)
                    continue

                if self.currently_in_menu:
                    _set_loop_state("wait: menu")
                    time.sleep(0.05)
                    continue

                if hold and not is_physical_button_down(button):
                    _set_loop_state("wait: hold")
                    time.sleep(0.02)
                    continue

                target, param = find_win_pos()
                if not target:
                    _set_loop_state("wait: game window")
                    time.sleep(0.1)
                    continue

                _set_loop_state("clicking")
                hold_duration, release_delay, _ = engine.sample_click_timing(
                    clicks_per_second, randomize, eat
                )

                if eat:
                    if send_mouse_button(target, param, button, True):
                        button_is_down = True
                    shake_effect(shake)
                    precise_wait(release_delay)
                else:
                    if send_mouse_button(target, param, button, True):
                        button_is_down = True
                    precise_wait(hold_duration)
                    if send_mouse_button(target, param, button, False):
                        button_is_down = False
                    shake_effect(shake)
                    precise_wait(release_delay)
            except Exception as exc:
                _record_loop_exception(exc)
                time.sleep(0.1)
    finally:
        if button_is_down:
            _system_mouse_button(button, False)
        _loop_stopped()


def thread_rclick(self, module, slider, randomize, shake, hold, eat, button="right"):
    threading.Thread(
        target=rightclick,
        args=(self, module, slider, randomize, shake, hold, eat, button),
        daemon=True,
    ).start()
