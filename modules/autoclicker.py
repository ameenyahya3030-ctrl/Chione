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

# Minecraft 1.8.9 checks the right mouse button once per game tick (50 ms).
# A right-click pulse must stay down longer than one tick, or the game can
# miss it completely.
RIGHT_CLICK_MIN_HOLD = 0.055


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


def _new_button_stats():
    return {
        "clicks": 0,
        "state": "inactive",
        "active": False,
        "token": None,
        "last_ok": None,
        "last_method": "none",
        "last_error": 0,
        "last_sendinput_error": 0,
        "last_exception": "",
    }


CLICK_STATS = {
    "buttons": {"left": _new_button_stats(), "right": _new_button_stats()},
    "last_error": 0,
    "last_method": "none",
    "last_ok": None,
    "input_size": INPUT_STRUCT_SIZE,
    "startup_error": "",
}


def _button_stats_locked(button):
    buttons = CLICK_STATS["buttons"]
    if button not in buttons:
        buttons[button] = _new_button_stats()
    return buttons[button]


def _record_sendinput(button, ok, error):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        if ok:
            stats["last_sendinput_error"] = 0
            stats["last_error"] = 0
            CLICK_STATS["last_error"] = 0
        else:
            stats["last_sendinput_error"] = error
            stats["last_error"] = error
            CLICK_STATS["last_error"] = error
        stats["last_method"] = "SendInput"
        stats["last_ok"] = bool(ok)
        CLICK_STATS["last_method"] = "SendInput"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_mouse_event(button, ok, error):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        if ok:
            stats["last_error"] = 0
            CLICK_STATS["last_error"] = 0
        else:
            stats["last_error"] = error
            CLICK_STATS["last_error"] = error
        stats["last_method"] = "mouse_event"
        stats["last_ok"] = bool(ok)
        CLICK_STATS["last_method"] = "mouse_event"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_message(button, ok):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        if ok:
            stats["last_error"] = 0
            stats["last_sendinput_error"] = 0
            CLICK_STATS["last_error"] = 0
        stats["last_method"] = "message"
        stats["last_ok"] = bool(ok)
        CLICK_STATS["last_method"] = "message"
        CLICK_STATS["last_ok"] = bool(ok)


def _record_click(button):
    with _STATS_LOCK:
        _button_stats_locked(button)["clicks"] += 1


def _set_loop_state(button, state):
    with _STATS_LOCK:
        _button_stats_locked(button)["state"] = state


def _record_loop_exception(button, exc):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        stats["state"] = f"loop error: {type(exc).__name__}"
        stats["last_exception"] = str(exc)


def _loop_started(button, token):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        stats["active"] = True
        stats["token"] = token
        stats["state"] = "starting"


def _loop_stopped(button, token):
    with _STATS_LOCK:
        stats = _button_stats_locked(button)
        if stats.get("token") == token:
            stats["active"] = False
            stats["token"] = None
            stats["state"] = "inactive"


def record_control_error(module, exc):
    """Show a module start failure in the GUI status bar."""
    with _STATS_LOCK:
        CLICK_STATS["startup_error"] = f"{module}: {type(exc).__name__}"


def clear_control_error(module):
    with _STATS_LOCK:
        if CLICK_STATS["startup_error"].startswith(f"{module}:"):
            CLICK_STATS["startup_error"] = ""


def describe_click_status():
    """Return (short text, color level) for the GUI status bar."""
    with _STATS_LOCK:
        left = dict(CLICK_STATS["buttons"]["left"])
        right = dict(CLICK_STATS["buttons"]["right"])
        last_error = CLICK_STATS["last_error"]
        startup_error = CLICK_STATS["startup_error"]

    head = f"L:{left['clicks']} R:{right['clicks']}"
    active = [
        (label, stats)
        for label, stats in (("L", left), ("R", right))
        if stats.get("active")
    ]

    if not active:
        if startup_error:
            return f"{head} | {startup_error}", "error"
        if last_error:
            return f"{head} | last err {last_error}", "error"
        return f"{head} | clicker off", "normal"

    for label, stats in active:
        if stats["state"].startswith("loop error"):
            return f"{head} | {label} {stats['state']}", "error"

    for label, stats in active:
        if stats["last_ok"] is False:
            if stats["last_method"] == "SendInput":
                detail = f"SendInput err {stats['last_error']}"
            elif stats["last_method"] == "mouse_event":
                detail = f"mouse err {stats['last_error']}"
                if stats["last_sendinput_error"]:
                    detail = f"SendInput err {stats['last_sendinput_error']}, " + detail
            else:
                detail = "message failed"
            return f"{head} | {label} {detail}", "error"

    waits = []
    for label, stats in active:
        if stats["state"].startswith("wait:"):
            waits.append(f"{label} {stats['state']}")
    if waits:
        return f"{head} | {' '.join(waits)}", "warn"

    details = []
    for _, stats in active:
        if stats["last_ok"]:
            if stats["last_method"] == "mouse_event" and stats["last_sendinput_error"]:
                detail = f"mouse OK (SendInput err {stats['last_sendinput_error']})"
            else:
                detail = f"{stats['last_method']} OK"
            if detail not in details:
                details.append(detail)
    if details:
        return f"{head} | {details[0]}", "good"

    states = [stats["state"] for _, stats in active if stats["state"]]
    return f"{head} | {'/'.join(states) or 'starting'}", "warn"


# Physical mouse button state. Our synthetic mouse-up events change the
# system key state, so GetAsyncKeyState alone cancels "Hold Leftclick".
# A pynput low-level hook tracks only events that are not injected.
_MOUSE_STATE_LOCK = threading.Lock()
_MOUSE_LISTENER = None
_MOUSE_LISTENER_FAILED_AT = 0.0
_MOUSE_LISTENER_RETRY_SECONDS = 5.0
_PHYSICAL_BUTTONS = {"left": False, "right": False}


def _ensure_mouse_listener():
    global _MOUSE_LISTENER, _MOUSE_LISTENER_FAILED_AT
    existing = _MOUSE_LISTENER
    if existing and getattr(existing, "is_alive", lambda: False)():
        return existing
    with _MOUSE_STATE_LOCK:
        existing = _MOUSE_LISTENER
        if existing and getattr(existing, "is_alive", lambda: False)():
            return existing
        now = time.perf_counter()
        if now - _MOUSE_LISTENER_FAILED_AT < _MOUSE_LISTENER_RETRY_SECONDS:
            return False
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
            _MOUSE_LISTENER_FAILED_AT = 0.0
        except Exception:
            listener = False
            _MOUSE_LISTENER_FAILED_AT = time.perf_counter()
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


def _send_input_mouse(flag, button="left", record=True):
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
        if record:
            _record_sendinput(button, True, 0)
        return True

    if record:
        _record_sendinput(button, False, sendinput_error)

    ctypes.set_last_error(0)
    mouse_error = 0
    try:
        user32.mouse_event(flag, 0, 0, 0, 0)
        mouse_error = ctypes.get_last_error()
    except Exception:
        mouse_error = ctypes.get_last_error() or -1

    if mouse_error:
        if record:
            _record_mouse_event(button, False, mouse_error)
        return False
    if record:
        _record_mouse_event(button, True, 0)
    return True


def _system_mouse_button(button, down, record=True):
    if button == "right":
        flag = MOUSEEVENTF_RIGHTDOWN if down else MOUSEEVENTF_RIGHTUP
    else:
        flag = MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP
    return _send_input_mouse(flag, button=button, record=record)


def _release_button(button):
    """Release a held mouse button without touching the click stats."""
    try:
        return _system_mouse_button(button, False, record=False)
    except Exception:
        return False


def _window_message_button(target, param, button, down):
    if button == "right":
        msg = win32con.WM_RBUTTONDOWN if down else win32con.WM_RBUTTONUP
        wparam = win32con.MK_RBUTTON if down else 0
    else:
        msg = win32con.WM_LBUTTONDOWN if down else win32con.WM_LBUTTONUP
        wparam = win32con.MK_LBUTTON if down else 0
    try:
        win32api.SendMessage(target, msg, wparam, param)
        _record_message(button, True)
        return True
    except Exception:
        _record_message(button, False)
        return False


def send_mouse_button(target, param, button, down):
    """Use SendInput for the focused game; use window messages as fallback."""
    if is_foreground_window(target):
        ok = _system_mouse_button(button, down)
    else:
        ok = _window_message_button(target, param, button, down)
    if ok and down:
        _record_click(button)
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


def precise_wait(duration, active=None):
    """Sleep most of the wait, then spin-wait the last 1-2 ms.

    When active is given, the wait stops early as soon as active() is False.
    """
    if duration <= 0:
        return True if active is None else bool(active())
    deadline = time.perf_counter() + duration
    if active is None:
        spin_margin = random.uniform(0.001, 0.002)
        sleep_time = duration - spin_margin
        if sleep_time > 0.0005:
            time.sleep(sleep_time)
        while time.perf_counter() < deadline:
            pass
        return True

    while True:
        now = time.perf_counter()
        if now >= deadline:
            return True
        if not active():
            return False
        remaining = deadline - now
        if remaining > 0.002:
            time.sleep(min(0.005, remaining - 0.001))
        # The last 1-2 ms spin while still checking that the loop is valid.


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

    def sample_click_timing(
        self, cps, randomize, continuous=False, min_hold=0.0, min_release=0.002
    ):
        interval = self.sample_interval(cps, randomize)
        if continuous:
            interval = max(interval, max(0.01, min_hold + min_release))
            return 0.0, interval, interval

        hold_center = min(0.045, max(0.012, interval * 0.28))
        hold_min = max(0.006, min_hold)
        hold_max = min(0.11, max(hold_min + 0.02, interval * 0.55))
        hold = random.gauss(max(hold_center, hold_min), max(0.002, hold_center * 0.22))
        hold = min(hold_max, max(hold_min, hold))

        release_jitter = max(0.0015, interval * 0.04)
        release = interval - hold + random.gauss(0.0, release_jitter)
        release = max(min_release, release)
        # Keep the requested CPS if possible, but never make a pulse shorter
        # than min_hold + min_release (needed for the 1.8.9 right-click tick).
        return hold, release, hold + release


_TOKEN_LOCK = threading.Lock()


def _next_token(self, button):
    tokens = getattr(self, "_clicker_tokens", None)
    if tokens is None:
        tokens = {}
        self._clicker_tokens = tokens
    with _TOKEN_LOCK:
        token = tokens.get(button, 0) + 1
        tokens[button] = token
        return token


def _is_current_token(self, button, token):
    tokens = getattr(self, "_clicker_tokens", None)
    if not tokens:
        return False
    return tokens.get(button) == token


def _right_blockhit(target, param):
    send_mouse_button(target, param, "right", True)
    precise_wait(random.uniform(0.01, 0.025))
    send_mouse_button(target, param, "right", False)


def _run_click_loop(
    self,
    module,
    button,
    token,
    clicks_per_second,
    randomize,
    shake,
    hold,
    continuous,
    blockhit=0,
    is_right=False,
):
    engine = HumanizedClickEngine()
    button_is_down = False
    _loop_started(button, token)

    if is_right and not continuous:
        min_hold = RIGHT_CLICK_MIN_HOLD
        min_release = 0.004
    else:
        min_hold = 0.0
        min_release = 0.002

    def active():
        return (
            bool(self.module_states.get(module))
            and _is_current_token(self, button, token)
            and bool(self.currently_in_foreground)
            and not self.currently_in_menu
            and (not hold or is_physical_button_down(button))
        )

    try:
        while self.module_states.get(module) and _is_current_token(self, button, token):
            try:
                if not self.currently_in_foreground:
                    if button_is_down and _release_button(button):
                        button_is_down = False
                    _set_loop_state(button, "wait: focus")
                    time.sleep(0.05)
                    continue

                if self.currently_in_menu:
                    if button_is_down and _release_button(button):
                        button_is_down = False
                    _set_loop_state(button, "wait: menu")
                    time.sleep(0.05)
                    continue

                if hold and not is_physical_button_down(button):
                    if button_is_down and _release_button(button):
                        button_is_down = False
                    _set_loop_state(button, "wait: hold")
                    time.sleep(0.02)
                    continue

                target, param = find_win_pos()
                if not target:
                    if button_is_down and _release_button(button):
                        button_is_down = False
                    _set_loop_state(button, "wait: game window")
                    time.sleep(0.1)
                    continue

                _set_loop_state(button, "clicking")
                hold_duration, release_delay, _ = engine.sample_click_timing(
                    clicks_per_second,
                    randomize,
                    continuous,
                    min_hold=min_hold,
                    min_release=min_release,
                )

                if continuous:
                    if not button_is_down:
                        if send_mouse_button(target, param, button, True):
                            button_is_down = True
                    if (
                        blockhit
                        and not self.module_states.get("RightClicker")
                        and random.randint(1, 200) <= blockhit
                    ):
                        _right_blockhit(target, param)
                    shake_effect(shake)
                    if not precise_wait(release_delay, active):
                        if button_is_down and _release_button(button):
                            button_is_down = False
                else:
                    if not button_is_down:
                        if send_mouse_button(target, param, button, True):
                            button_is_down = True
                    alive = precise_wait(hold_duration, active)
                    if button_is_down:
                        if send_mouse_button(target, param, button, False):
                            button_is_down = False
                    if not alive:
                        continue
                    if (
                        blockhit
                        and not self.module_states.get("RightClicker")
                        and random.randint(1, 200) <= blockhit
                    ):
                        _right_blockhit(target, param)
                    shake_effect(shake)
                    if not precise_wait(release_delay, active):
                        continue
            except Exception as exc:
                _record_loop_exception(button, exc)
                time.sleep(0.1)
    finally:
        if button_is_down:
            _release_button(button)
        _loop_stopped(button, token)


def leftclick(
    self,
    module,
    clicks_per_second,
    randomize,
    shake,
    blockhit,
    hold,
    bblock,
    button,
    token=None,
):
    if token is None:
        token = _next_token(self, button)
    _run_click_loop(
        self,
        module,
        button,
        token,
        clicks_per_second,
        randomize,
        shake,
        hold,
        bool(bblock),
        blockhit=blockhit,
        is_right=False,
    )


def thread_lclick(self, module, slider, randomize, shake, blockhit, hold, bblock, button="left"):
    token = _next_token(self, button)
    threading.Thread(
        target=leftclick,
        args=(
            self,
            module,
            slider,
            randomize,
            shake,
            blockhit,
            hold,
            bblock,
            button,
            token,
        ),
        daemon=True,
        name=f"Chione-{button}-clicker",
    ).start()


def rightclick(
    self,
    module,
    clicks_per_second,
    randomize,
    shake,
    hold,
    eat,
    button,
    token=None,
):
    if token is None:
        token = _next_token(self, button)
    _run_click_loop(
        self,
        module,
        button,
        token,
        clicks_per_second,
        randomize,
        shake,
        hold,
        bool(eat),
        blockhit=0,
        is_right=True,
    )


def thread_rclick(self, module, slider, randomize, shake, hold, eat, button="right"):
    token = _next_token(self, button)
    threading.Thread(
        target=rightclick,
        args=(
            self,
            module,
            slider,
            randomize,
            shake,
            hold,
            eat,
            button,
            token,
        ),
        daemon=True,
        name=f"Chione-{button}-clicker",
    ).start()


def release_all_buttons():
    """Release both mouse buttons. Used by clean shutdown and focus safety."""
    for button in ("left", "right"):
        _release_button(button)


def shutdown_clickers():
    """Stop clicker listeners and release any held mouse button."""
    release_all_buttons()
    global _MOUSE_LISTENER
    listener = _MOUSE_LISTENER
    _MOUSE_LISTENER = None
    if listener:
        try:
            listener.stop()
        except Exception:
            pass
