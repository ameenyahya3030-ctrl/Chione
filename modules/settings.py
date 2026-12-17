from utils.hotkeys import check_special_chars
from utils.options import get_user_path
from utils.others import get_file_path
from utils.others import resource
from utils.window import (
    get_foreground_window,
    get_process_name,
    get_root_window,
    get_window_title,
    is_game_window,
)
import threading, time, win32gui, os
from config.setup import *
import tkinter as tk

global_window_var : bool # TODO: temporary fix for threading
global_menu_var : bool

def active_window(self, _):
    global global_window_var
    while global_window_var:
        foreground = get_foreground_window()
        root = get_root_window(foreground) if foreground else None
        self.focused_window = root
        self.focused_title = get_window_title(root) if root else None
        self.focused_process = get_process_name(root) if root else None
        self.currently_in_foreground = is_game_window(root) if root else False
        time.sleep(0.05)
    self.currently_in_foreground = True

def thread_window(self, _, var):
    global global_window_var 
    global_window_var = var
    self.only_in_focus = bool(var)
    threading.Thread(target=active_window, args=(self, _), daemon=True).start()

def active_menu(self, _):
    global global_menu_var
    while global_menu_var:
        cursorInfo = win32gui.GetCursorInfo()[1]
        # goofy way to check if the user is in a menu, copied from another repo
        if cursorInfo > 50000 and cursorInfo < 100000:
            self.currently_in_menu = True
        else:
            self.currently_in_menu = False

        time.sleep(0.1)
    self.currently_in_menu = False

def thread_menu(self, _, var):
    global global_menu_var
    global_menu_var = var
    threading.Thread(target=active_menu, args=(self, _), daemon=True).start()

def hide_taskbar(self, _, var):
    self.root.overrideredirect(var)

def dis_tooltips(self, _, var):
    self.tooltips_enabled = not var

def on_top(self, _, var):
    self.root.attributes("-topmost", var)

def reset_settings(self, _, button_name=None, text_value=None):
    try:
        os.remove(get_user_path(self.json_file))
        self.root.destroy()
    except FileNotFoundError:
        pass

def set_controls(self, _, button_name, text_value):
    popup = tk.Toplevel()
    popup.title(f"Set new Key")
    popup.geometry("400x200")
    popup.configure(bg=CONTENT_COLOR)
    popup.iconbitmap(resource(get_file_path("icon.ico")))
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