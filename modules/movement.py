import pyautogui, keyboard, threading, time, win32api, random
from utils.hotkeys import get_controls


def _key_up(key):
    try:
        pyautogui.keyUp(key)
    except Exception:
        pass


def autosprint(self, module):
    shift_pressed = False
    shift_key = get_controls(self, "Controls_0", "SHIFT")
    forward_key = get_controls(self, "Controls_2", "W")

    try:
        while self.module_states.get(module):
            if self.currently_in_foreground and not self.currently_in_menu:
                if keyboard.is_pressed(forward_key):
                    pyautogui.keyDown(shift_key)
                    shift_pressed = True
                elif shift_pressed:
                    _key_up(shift_key)
                    shift_pressed = False
            elif shift_pressed:
                _key_up(shift_key)
                time.sleep(0.1)
                shift_pressed = False

            # Sleep to reduce CPU usage
            time.sleep(0.01)
    finally:
        if shift_pressed:
            _key_up(shift_key)


def thread_autosprint(self, module):
    threading.Thread(target=autosprint, args=(self, module), daemon=True).start()


def get_key_for_mode(mode):
    mapping = {
        "W-Tap": {"control": "Controls_2", "key": "W"},
        "S-Tap": {"control": "Controls_4", "key": "S"},
        "Crouch": {"control": "Controls_1", "key": "CTRL"}
    }
    return mapping.get(mode)


def _left_click_active(self):
    left_button_state = win32api.GetKeyState(0x01)
    hold_lc = self.get_checkbox_value("LeftClicker", 0)
    return left_button_state, hold_lc


def _should_reset(self, left_button_state, hold_lc, previous_button_state):
    return (
        keyboard.is_pressed(get_controls(self, "Controls_2", "W"))
        and (
            ((not self.module_states.get("LeftClicker")) and previous_button_state != left_button_state)
            or (self.module_states.get("LeftClicker") and hold_lc and left_button_state < 0)
            or (self.module_states.get("LeftClicker") and not hold_lc)
        )
    )


def sprintreset(self, module, delay, randomize, hold, mode):
    previous_button_state = 0

    mode_keys = get_key_for_mode(mode)
    if not mode_keys:
        return
    control = mode_keys["control"]
    key = mode_keys["key"]
    target_key = get_controls(self, control, key)

    try:
        while self.module_states.get(module):
            if self.currently_in_foreground and not self.currently_in_menu:
                left_button_state, hold_lc = _left_click_active(self)

                if _should_reset(self, left_button_state, hold_lc, previous_button_state):
                    if mode == "W-Tap":  # Work around the user input
                        try:
                            keyboard.block_key(target_key)
                            pyautogui.keyUp(target_key)
                            time.sleep(hold)
                        except Exception:
                            pass
                        finally:
                            try:
                                keyboard.unblock_key(target_key)
                            except Exception:
                                pass
                        if keyboard.is_pressed(target_key):  # Make sure the key is still held
                            try:
                                pyautogui.keyDown(target_key)
                            except Exception:
                                pass

                    elif mode == "S-Tap" or mode == "Crouch":
                        try:
                            pyautogui.keyDown(target_key)
                            time.sleep(hold)
                        except Exception:
                            pass
                        finally:
                            _key_up(target_key)

                # Update the previous button state
                previous_button_state = left_button_state

                # Sleep for a (random) amount of time
                rand_delay = (delay + random.uniform(-randomize, randomize))
                time.sleep((rand_delay) if rand_delay > 0 else 0.05)
            else:
                time.sleep(0.1)  # Sleep to reduce CPU usage
    finally:
        if mode == "W-Tap":
            try:
                keyboard.unblock_key(target_key)
            except Exception:
                pass


def thread_sprintreset(self, module, slider, randomize, hold, mode):
    threading.Thread(target=sprintreset, args=(self, module, slider, randomize, hold, mode), daemon=True).start()


def strafing(self, module, delay, randomize, hold, randomize_direction):
    a_key = get_controls(self, "Controls_3", "A")
    d_key = get_controls(self, "Controls_5", "D")
    last_key_pressed = random.choice([a_key, d_key])
    previous_button_state = 0

    while self.module_states.get(module):
        if self.currently_in_foreground and not self.currently_in_menu:
            left_button_state, hold_lc = _left_click_active(self)

            # Check if W Key is pressed and state of left button has changed
            if _should_reset(self, left_button_state, hold_lc, previous_button_state):
                if not randomize_direction:  # Strafe in the opposite direction as the last key
                    key_to_press = d_key if last_key_pressed == a_key else a_key
                else:
                    key_to_press = random.choice([a_key, d_key])

                try:
                    pyautogui.keyDown(key_to_press)
                    time.sleep(hold)
                except Exception:
                    pass
                finally:
                    _key_up(key_to_press)

                # Update the last pressed key
                last_key_pressed = key_to_press

            # Update the previous button state
            previous_button_state = left_button_state

            # Sleep for a (random) amount of time
            rand_delay = (delay + random.uniform(-randomize, randomize))
            time.sleep((rand_delay) if rand_delay > 0 else 0.05)
        else:
            time.sleep(0.1)  # Sleep to reduce CPU usage


def thread_strafing(self, module, delay, randomize, hold, randomize_direction):
    threading.Thread(target=strafing, args=(self, module, delay, randomize, hold, randomize_direction), daemon=True).start()
