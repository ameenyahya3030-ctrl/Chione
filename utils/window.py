import win32gui, win32process, psutil

# Window titles that identify a supported game client (matched case-insensitively).
# Example: "Silent Client 1.8.9 (9501deaf)"
GAME_TITLE_KEYWORDS = ("minecraft", "lwjgl", "silent client", "silent")

# Process names that identify a supported game client (matched case-insensitively).
# Java games report as java.exe / javaw.exe (Java(TM) Platform SE binary).
GAME_PROCESS_KEYWORDS = ("java", "javaw", "java(tm) platform se binary", "minecraft", "silent")


def get_window_title(hwnd):
    if not hwnd:
        return ""
    try:
        return win32gui.GetWindowText(hwnd) or ""
    except Exception:
        return ""


def get_process_name(hwnd):
    if not hwnd:
        return None
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return psutil.Process(pid).name()
    except Exception:
        return None


def is_game_title(title):
    if not title:
        return False
    title = title.lower()
    return any(keyword in title for keyword in GAME_TITLE_KEYWORDS)


def is_game_process(process_name):
    if not process_name:
        return False
    process_name = process_name.lower()
    return any(keyword in process_name for keyword in GAME_PROCESS_KEYWORDS)


def is_game_window(hwnd=None, title=None, process_name=None):
    if title is None and hwnd:
        title = get_window_title(hwnd)
    if is_game_title(title):
        return True
    if process_name is None and hwnd:
        process_name = get_process_name(hwnd)
    return is_game_process(process_name)


def find_game_window():
    """Return the HWND of a supported game window, or None if none is open."""
    hwnd = win32gui.GetForegroundWindow()
    if is_game_window(hwnd):
        return hwnd

    title_matches = []
    process_matches = []

    def enum_callback(h, _):
        if win32gui.IsWindowVisible(h):
            if is_game_title(get_window_title(h)):
                title_matches.append(h)
            elif is_game_process(get_process_name(h)):
                process_matches.append(h)
        return True

    try:
        win32gui.EnumWindows(enum_callback, None)
    except Exception:
        pass

    if title_matches:
        return title_matches[0]
    if process_matches:
        return process_matches[0]
    return None
