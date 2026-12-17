import threading, time, pyautogui, random
from utils.options import save_settings
from utils.hotkeys import get_controls


def _tap_key(key):
    try:
        pyautogui.keyDown(key)
    except Exception:
        return
    try:
        pyautogui.keyUp(key)
    except Exception:
        pass


def anti_afk(self, module, timer, randomize):
    base_timer = max(1, timer)
    w_key = get_controls(self, "Controls_2", "W")
    s_key = get_controls(self, "Controls_4", "S")

    while self.module_states.get(module):
        wait = base_timer + random.randint(-randomize, randomize)
        wait = 1 if wait < 1 else wait

        elapsed = 0.0
        while elapsed < wait and self.module_states.get(module):
            time.sleep(0.1)
            elapsed += 0.1

        if not self.module_states.get(module):
            break

        _tap_key(w_key)
        _tap_key(s_key)


def thread_antiafk(self, module, timer, randomize):
    threading.Thread(target=anti_afk, args=(self, module, timer, randomize), daemon=True).start()


def selfdestruct(self, _):
    save_settings(self, self.json_file)
    self.root.destroy()
