import win32gui, time
from utils.window import get_window_title, get_process_name

def window_listener(self):
    while True:
        currentWindow = win32gui.GetForegroundWindow()
        self.focused_window = currentWindow
        self.focused_title = get_window_title(currentWindow) if currentWindow else None
        self.focused_process = get_process_name(currentWindow) if currentWindow else None
        process_lower = self.focused_process.lower() if self.focused_process else ""
        is_own_window = process_lower in ("python.exe", "chione.exe") or "chione" in (self.focused_title or "").lower()
        self.currently_in_foreground = False if not currentWindow or is_own_window else True
        time.sleep(0.5)
