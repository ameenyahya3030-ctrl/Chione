import time
from utils.window import (
    get_foreground_window,
    get_process_name,
    get_root_window,
    get_window_title,
    is_game_window,
)


def window_listener(self):
    while True:
        current_window = get_foreground_window()
        root = get_root_window(current_window) if current_window else None
        self.focused_window = root
        self.focused_title = get_window_title(root) if root else None
        self.focused_process = get_process_name(root) if root else None

        process_lower = self.focused_process.lower() if self.focused_process else ""
        is_own_window = (
            process_lower in ("python.exe", "chione.exe")
            or "chione" in (self.focused_title or "").lower()
        )

        if not root or is_own_window:
            self.currently_in_foreground = False
        elif getattr(self, "only_in_focus", False):
            self.currently_in_foreground = is_game_window(root)
        else:
            self.currently_in_foreground = True

        time.sleep(0.5)
