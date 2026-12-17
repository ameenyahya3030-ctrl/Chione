import time
from utils.window import (
    get_foreground_window,
    get_process_name,
    get_root_window,
    get_window_title,
    is_game_window,
)

OWN_PROCESS_NAMES = ("python.exe", "pythonw.exe", "chione.exe")


def _is_own_window(title, process_name):
    process_lower = (process_name or "").lower()
    if process_lower in OWN_PROCESS_NAMES:
        return True
    if "chione" in (title or "").lower():
        return True
    return False


def update_foreground_state(self):
    """Refresh the cached foreground window and focus state."""
    current_window = get_foreground_window()
    root = get_root_window(current_window) if current_window else None
    self.focused_window = root
    self.focused_title = get_window_title(root) if root else None
    self.focused_process = get_process_name(root) if root else None

    if not root or _is_own_window(self.focused_title, self.focused_process):
        self.currently_in_foreground = False
    elif getattr(self, "only_in_focus", False):
        self.currently_in_foreground = is_game_window(root)
    else:
        self.currently_in_foreground = True


def window_listener(self):
    while True:
        try:
            update_foreground_state(self)
        except Exception:
            pass
        time.sleep(0.1)
