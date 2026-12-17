from tkinter.messagebox import showinfo
from utils.others import get_file_path
from utils.others import resource
from utils.executor import *
from config.setup import *
import tkinter as tk
import re


def set_hotkey(self, button, module):
    self.hotkeys_enabled = False
    popup = tk.Toplevel()
    popup.title("Set Hotkey")
    popup.geometry("400x200")
    popup.configure(bg=CONTENT_COLOR)
    try:
        popup.iconbitmap(resource(get_file_path("icon.ico")))
    except Exception:
        pass
    popup.resizable(False, False)
    popup.attributes("-topmost", True)  # Ensure the popup stays on top

    def set_hotkey(event):
        key = event.keysym
        if key == "Escape":
            self.modules[module]["hotkey"] = "None"
            button.config(text="Bind Hotkey")
            popup.destroy()
        else:
            if check_already_in_use(self, key):
                showinfo("Error", "This hotkey is already in use.")
                popup.focus_force()
                return

            if (not key.isalnum() or len(key) > 1):  # TODO: Handle special characters
                key = map_sepcial_chars(key.lower())
                if key is None:
                    showinfo("Error", "Special character not supported as a hotkey.")
                    popup.focus_force()
                    return

            self.modules[module]["hotkey"] = key
            button.config(text=(f"Key: [{(key).upper()}]"))
            popup.destroy()

        self.hotkeys_enabled = True

    def on_closing():
        self.hotkeys_enabled = True
        popup.destroy()

    # Make sure that hotkeys are enabled when the popup is closed
    popup.protocol("WM_DELETE_WINDOW", on_closing)

    popup.bind("<KeyPress>", set_hotkey)

    label = tk.Label(popup, text="Press a key", font=(FONT, 12), fg=FONT_COLOR, bg=CONTENT_COLOR)
    label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    popup.focus_force()


def _key_to_string(key):
    try:  # Convert the key to a string representation
        key_char = key.char
    except AttributeError:  # Handle special keys like Shift, Alt, etc.
        key_char = str(key).replace("Key.", "")  # remove the prefix "Key." from the key
    return key_char


def on_key_press(self, key):
    try:
        key_char = _key_to_string(key)
        if not key_char:
            return
        normalized = key_char.lower()

        keys_down = getattr(self, "_keys_down", None)
        if keys_down is None:
            keys_down = set()
            self._keys_down = keys_down
        if normalized in keys_down:
            return  # ignore keyboard auto-repeat
        keys_down.add(normalized)

        if not getattr(self, "hotkeys_enabled", True):
            return

        for module, data in list(self.modules.items()):
            hotkey = data.get("hotkey")
            if not isinstance(hotkey, str):
                continue
            if hotkey.lower() == "none" or hotkey.lower() != normalized:
                continue
            queue = getattr(self, "_hotkey_queue", None)
            if queue is not None:
                # Tkinter is not thread-safe. Let the GUI thread do the toggle.
                queue.put(module)
            else:
                toggle_and_execute(self, module)
    except Exception:
        pass


def on_key_release(self, key):
    try:
        key_char = _key_to_string(key)
        keys_down = getattr(self, "_keys_down", None)
        if keys_down and key_char:
            keys_down.discard(key_char.lower())
    except Exception:
        pass


def check_already_in_use(self, key):
    if not isinstance(key, str):
        return False
    for module, data in self.modules.items():
        hotkey = data.get("hotkey")
        if not isinstance(hotkey, str):
            continue
        if hotkey.lower() == "none":
            continue
        if hotkey.lower() == key.lower():
            return True
    return False


def get_controls(self, action_key, default):
    key = self.buttons.get(action_key, default)
    if key == "None" or key is None:
        return default

    if isinstance(key, str):
        key = re.sub(r'^\[|\]$', '', key)
        return key or default
    else:
        try:
            key_text = key.cget("text")
        except Exception:
            return default
        key_text = re.sub(r'^\[|\]$', '', key_text)
        return key_text or default


def map_sepcial_chars(key):
    special_chars_mapping = {
        'control_l': 'ctrl_l',
        'shift_l': 'shift',
        'win_l': 'cmd',
        'less': '<',
        'app': 'menu',
        'control_r': 'ctrl_r',
        'comma': ',',
        'period': '.',
        'minus': '-',
        'return': 'enter',
        'ssharp': 'ß',
        'plus': '+',
        'numbersign': '#',
        'next': 'page_down',
        'prior': 'page_up',
        'multi_key': None,  # Not supported
    }

    return special_chars_mapping.get(key, key)


def check_special_chars(key):
    # Goofy solution, the problem is tkinter and pyautogui use different names for the same key
    if key == "Control": return "ctrl"
    elif key == "Caps": return "capslock"
    else: return key
