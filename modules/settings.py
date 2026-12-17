from utils.hotkeys import check_special_chars
from utils.options import get_user_path
from utils.others import get_file_path
from utils.others import resource
from utils.listeners import update_foreground_state
from utils.window import (
    get_foreground_window,
    get_root_window,
    is_game_window,
)
import threading, time, win32gui, os
from config.setup import *
import tkinter as tk

CURSOR_SHOWING = 0x0001


def active_window(self, _):
    # The window listener already tracks focus. Nothing else is needed here.
    update_foreground_state(self)


def thread_window(self, _, var):
    self.only_in_focus = bool(var)
    update_foreground_state(self)


def is_game_menu_open():
    """Return True when the cursor is visible inside the focused game window.

    Minecraft hides the cursor during gameplay and shows it in menus.
    The old cursor-handle range check gave false positives on Windows 10/11
    and could leave "Pause in Menu" stuck on.
    """
    try:
        foreground = get_foreground_window()
        root = get_root_window(foreground) if foreground else None
        if not root or not is_game_window(root):
            return False
        info = win32gui.GetCursorInfo()
        if not info:
            return False
        flags = info[0]
        if not (flags & CURSOR_SHOWING):
            return False
        x, y = win32gui.GetCursorPos()
        rel_x, rel_y = win32gui.ScreenToClient(root, (x, y))
        left, top, right, bottom = win32gui.GetClientRect(root)
        return left <= rel_x < right and top <= rel_y < bottom
    except Exception:
        return False


def active_menu(self, _):
    while getattr(self, "pause_in_menu", False):
        self.currently_in_menu = is_game_menu_open()
        time.sleep(0.1)
    self.currently_in_menu = False


def thread_menu(self, _, var):
    self.pause_in_menu = bool(var)
    if self.pause_in_menu:
        self.currently_in_menu = is_game_menu_open()
        existing = getattr(self, "_menu_thread", None)
        if not existing or not existing.is_alive():
            self._menu_thread = threading.Thread(
                target=active_menu, args=(self, _), daemon=True
            )
            self._menu_thread.start()
    else:
        self.currently_in_menu = False


def hide_taskbar(self, _, var):
    self.root.overrideredirect(var)


def dis_tooltips(self, _, var):
    self.tooltips_enabled = not var


def on_top(self, _, var):
    self.root.attributes("-topmost", var)


def reset_settings(self, _, button_name=None, text_value=None):
    try:
        shutdown = getattr(self, "shutdown_modules", None)
        if callable(shutdown):
            shutdown()
    except Exception:
        pass
    try:
        os.remove(get_user_path(self.json_file))
    except FileNotFoundError:
        pass
    except Exception:
        pass
    try:
        self.root.destroy()
    except Exception:
        pass


def set_controls(self, _, button_name, text_value):
    popup = tk.Toplevel()
    popup.title(f"Set new Key")
    popup.geometry("400x200")
    popup.configure(bg=CONTENT_COLOR)
    try:
        popup.iconbitmap(resource(get_file_path("icon.ico")))
    except Exception:
        pass
    popup.resizable(False, False)
    popup.attributes("-topmost", True)

    def set_key(event):
        key = event.keysym
        if key == "Escape":
            self.buttons[button_name].config(text=f"None")
            popup.destroy()
        else:
            key = key.split('_')[0]
            key = check_special_chars(key)
            self.buttons[button_name].config(text=f"[{key.upper()}]")
            popup.destroy()

    popup.bind("<KeyPress>", set_key)

    label = tk.Label(popup, text=f"Press a key", font=(FONT, 12), fg=FONT_COLOR, bg=CONTENT_COLOR)
    label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    popup.focus_force()
