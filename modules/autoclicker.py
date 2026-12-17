import ctypes
import random
import threading
import time
from ctypes import wintypes

import win32api
import win32con
import win32gui

from utils.window import find_game_window, is_foreground_window

user32 = ctypes.windll.user32
ULONG_PTR = ctypes.c_size_t

INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010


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


def _send_input_mouse(flag):
    """Send a real mouse event with SendInput, falling back to mouse_event."""
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)
    try:
        sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    except Exception:
        sent = 0
    if not sent:
        try:
            user32.mouse_event(flag, 0, 0, 0, 0)
        except Exception:
            pass


def _system_mouse_button(button, down):
    if button == "right":
        flag = MOUSEEVENTF_RIGHTDOWN if down else MOUSEEVENTF_RIGHTUP
    else:
        flag = MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP
    _send_input_mouse(flag)


def _window_message_button(target, param, button, down):
    if button == "right":
        msg = win32con.WM_RBUTTONDOWN if down else win32con.WM_RBUTTONUP
        wparam = win32con.MK_RBUTTON if down else 0
    else:
        msg = win32con.WM_LBUTTONDOWN if down else win32con.WM_LBUTTONUP
        wparam = win32con.MK_LBUTTON if down else 0
    win32api.SendMessage(target, msg, wparam, param)


def send_mouse_button(target, param, button, down):
    """Use SendInput for the focused game; use window messages as fallback."""
    if is_foreground_window(target):
        _system_mouse_button(button, down)
    else:
        _window_message_button(target, param, button, down)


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
    try:
        while self.module_states.get(module):
            left_button_state = win32api.GetAsyncKeyState(0x01) & 0x8000
            should_click = (
                self.currently_in_foreground
                and not self.currently_in_menu
                and ((hold and left_button_state) or (not hold))
            )
            if not should_click:
                time.sleep(0.05)
                continue

            target, param = find_win_pos()
            if not target:
                time.sleep(0.1)
                continue

            hold_duration, release_delay, _ = engine.sample_click_timing(
                clicks_per_second, randomize, bblock
            )

            if bblock:
                send_mouse_button(target, param, button, True)
                if random.randint(1, 200) <= blockhit:
                    _right_blockhit(target, param)
                shake_effect(shake)
                precise_wait(release_delay)
            else:
                send_mouse_button(target, param, button, True)
                precise_wait(hold_duration)
                send_mouse_button(target, param, button, False)
                if random.randint(1, 200) <= blockhit:
                    _right_blockhit(target, param)
                shake_effect(shake)
                precise_wait(release_delay)
    finally:
        _system_mouse_button(button, False)


def thread_lclick(self, module, slider, randomize, shake, blockhit, hold, bblock, button="left"):
    threading.Thread(
        target=leftclick,
        args=(self, module, slider, randomize, shake, blockhit, hold, bblock, button),
        daemon=True,
    ).start()


def rightclick(self, module, clicks_per_second, randomize, shake, hold, eat, button):
    engine = HumanizedClickEngine()
    try:
        while self.module_states.get(module):
            right_button_state = win32api.GetAsyncKeyState(0x02) & 0x8000
            should_click = (
                self.currently_in_foreground
                and not self.currently_in_menu
                and ((hold and right_button_state) or (not hold))
            )
            if not should_click:
                time.sleep(0.05)
                continue

            target, param = find_win_pos()
            if not target:
                time.sleep(0.1)
                continue

            hold_duration, release_delay, _ = engine.sample_click_timing(
                clicks_per_second, randomize, eat
            )

            if eat:
                send_mouse_button(target, param, button, True)
                shake_effect(shake)
                precise_wait(release_delay)
            else:
                send_mouse_button(target, param, button, True)
                precise_wait(hold_duration)
                send_mouse_button(target, param, button, False)
                shake_effect(shake)
                precise_wait(release_delay)
    finally:
        _system_mouse_button(button, False)


def thread_rclick(self, module, slider, randomize, shake, hold, eat, button="right"):
    threading.Thread(
        target=rightclick,
        args=(self, module, slider, randomize, shake, hold, eat, button),
        daemon=True,
    ).start()
