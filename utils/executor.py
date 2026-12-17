import time


def _record_error(module, exc):
    try:
        from modules.autoclicker import record_control_error
        record_control_error(module, exc)
    except Exception:
        pass


def _clear_error(module):
    try:
        from modules.autoclicker import clear_control_error
        clear_control_error(module)
    except Exception:
        pass


def toggle_and_execute(self, module):
    pending = getattr(self, "_retoggle_pending", None)
    if pending is None:
        pending = {}
        self._retoggle_pending = pending
    pending[module] = pending.get(module, 0) + 1  # cancel a pending retoggle

    try:
        new_state = not self.module_states.get(module, False)
        button = getattr(self, "toggle_buttons", {}).get(module)
        module_config = self.modules[module]
        command = module_config["command"]
        params = get_params(self, module_config.get("params", []), module)

        if button is not None:
            try:
                button.config(image=self.on if new_state else self.off)
            except Exception:
                pass  # Ignore any errors during image configuration

        self.module_states[module] = new_state

        if new_state:
            try:
                command(self, module, *params)
            except Exception as exc:
                self.module_states[module] = False
                if button is not None:
                    try:
                        button.config(image=self.off)
                    except Exception:
                        pass
                _record_error(module, exc)
                print(f"Exception: {exc} with module {module}")
            else:
                _clear_error(module)

    except Exception as e:
        _record_error(module, e)
        print(f"Exception: {e} with module {module}")  # If options page has not been opened yet, module cant be loaded


def retoggle(self, module):
    # Restart an enabled module after a setting changes, without blocking the GUI.
    if not self.module_states.get(module):
        return
    self.module_states[module] = False
    button = getattr(self, "toggle_buttons", {}).get(module)
    if button is not None:
        try:
            button.config(image=self.off)
        except Exception:
            pass

    pending = getattr(self, "_retoggle_pending", None)
    if pending is None:
        pending = {}
        self._retoggle_pending = pending
    token = pending.get(module, 0) + 1
    pending[module] = token

    def _resume():
        if pending.get(module) != token:
            return
        if not self.module_states.get(module):
            toggle_and_execute(self, module)

    root = getattr(self, "root", None)
    if root is not None:
        try:
            root.after(120, _resume)
            return
        except Exception:
            pass
    time.sleep(0.1)
    _resume()


def get_params(self, funs, module):
    params = []
    number = 0
    prev_fun = None  # Variable to store the previous function name
    for fun_name in funs:
        # Check if the function exists as a method of this class
        if hasattr(self, fun_name) and callable(getattr(self, fun_name)):
            # Get the function object using its name
            fun = getattr(self, fun_name)
            # Check if this is the first iteration or if the current function is different from the previous one
            if prev_fun is None or fun_name != prev_fun:
                number = 0  # Reset index amount to 0
            prev_fun = fun_name  # update the previous function name
            # Call the function with the module parameter
            result = fun(module, number)
            params.append(result)
            number = number + 1
        else:
            print(f"Function '{fun_name}' not found in the class.")
    return params
