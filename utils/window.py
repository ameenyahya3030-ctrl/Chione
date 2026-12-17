import win32gui, win32process, win32con, psutil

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


def get_foreground_window():
    try:
        return win32gui.GetForegroundWindow() or None
    except Exception:
        return None


def get_root_window(hwnd):
    if not hwnd:
        return None
    try:
        return win32gui.GetAncestor(hwnd, win32con.GA_ROOT) or hwnd
    except Exception:
        return hwnd


def is_window_visible(hwnd):
    if not hwnd:
        return False
    try:
        return bool(win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
    except Exception:
        return False


def is_helper_window(hwnd, title=None):
    """Reject child, hidden, owned, tool, or zero-size helper windows."""
    if not hwnd:
        return True
    try:
        if get_root_window(hwnd) != hwnd:
            return True
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if style & win32con.WS_CHILD:
            return True
        if ex_style & win32con.WS_EX_TOOLWINDOW:
            return True
        if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            # A visible top-level window with a game title is the game itself,
            # even when a client attaches it to a launcher window.
            if title is None:
                title = get_window_title(hwnd)
            if not is_game_title(title):
                return True
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right <= left or bottom <= top:
            return True
        return False
    except Exception:
        return True


def is_game_title(title):
    if not title:
        return False
    title = title.lower()
    return any(keyword in title for keyword in GAME_TITLE_KEYWORDS)


def is_silent_client_title(title):
    if not title:
        return False
    return "silent" in title.lower()


def is_game_process(process_name):
    if not process_name:
        return False
    process_name = process_name.lower()
    return any(keyword in process_name for keyword in GAME_PROCESS_KEYWORDS)


def is_game_window(hwnd=None, title=None, process_name=None):
    if not hwnd:
        return False
    root = get_root_window(hwnd)
    if not is_window_visible(root):
        return False
    if title is None:
        title = get_window_title(root)
    if is_helper_window(root, title):
        return False
    if process_name is None:
        process_name = get_process_name(root)
    if is_game_title(title):
        return True
    return is_game_process(process_name)


def find_game_window():
    """Return the HWND of a visible supported game window, or None."""
    foreground = get_foreground_window()
    if foreground:
        root = get_root_window(foreground)
        if is_game_window(root):
            return root

    title_matches = []
    process_matches = []

    def enum_callback(h, _):
        if not is_window_visible(h):
            return True
        title = get_window_title(h)
        if not title:
            return True
        if is_helper_window(h, title):
            return True
        if is_game_title(title):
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


def is_foreground_window(hwnd):
    if not hwnd:
        return False
    foreground = get_foreground_window()
    if not foreground:
        return False
    return get_root_window(foreground) == get_root_window(hwnd)


def get_game_status():
    """Return detection details for the GUI status indicator."""
    foreground = get_foreground_window()
    if foreground:
        root = get_root_window(foreground)
        if is_game_window(root):
            title = get_window_title(root)
            return {
                "detected": True,
                "focused": True,
                "silent_client": is_silent_client_title(title),
                "title": title,
                "process": get_process_name(root),
                "hwnd": root,
            }

    game_hwnd = find_game_window()
    if game_hwnd:
        title = get_window_title(game_hwnd)
        return {
            "detected": True,
            "focused": False,
            "silent_client": is_silent_client_title(title),
            "title": title,
            "process": get_process_name(game_hwnd),
            "hwnd": game_hwnd,
        }

    return {
        "detected": False,
        "focused": False,
        "silent_client": False,
        "title": "",
        "process": None,
        "hwnd": None,
    }
