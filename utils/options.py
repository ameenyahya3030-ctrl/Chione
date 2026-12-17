from config.setup import MIN_SIZE_W, MIN_SIZE_H
import json, os


def get_user_path(json_file):
    filename = os.path.basename(json_file)
    home_directory = os.path.expanduser("~")
    option_path = os.path.join(home_directory, filename)
    return option_path


def _clamp(value, low, high):
    if isinstance(low, (int, float)) and value < low:
        value = low
    if isinstance(high, (int, float)) and value > high:
        value = high
    return value


def _load_defaults(self):
    """Fill every module widget value with its config default."""
    for module_name, module in self.modules.items():
        for x in range(module.get("slider", 0)):
            key = f"{module_name}_{x}"
            self.sliders[key] = module.get(
                f"slider_default{x+1}", module.get(f"slider_min{x+1}", 0)
            )
        for x in range(module.get("checkbox", 0)):
            self.checkboxs[f"{module_name}_{x}"] = False
        for x in range(module.get("dropdown", 0)):
            values = module.get(f"dropdown_values{x+1}") or []
            self.dropdowns[f"{module_name}_{x}"] = values[0] if values else None
        for x in range(module.get("button", 0)):
            self.buttons[f"{module_name}_{x}"] = module.get(f"button_text{x+1}")


def load_logic(self, path):
    _load_defaults(self)

    with open(path, 'r', encoding='utf-8') as file:
        modules_data = json.load(file)

    if not isinstance(modules_data, list) or not modules_data:
        raise ValueError("config data must be a non-empty list")

    size_data = modules_data[0] if isinstance(modules_data[0], dict) else {}
    width = size_data.get('width', MIN_SIZE_W)
    height = size_data.get('height', MIN_SIZE_H)
    if not isinstance(width, int) or width < MIN_SIZE_W:
        width = MIN_SIZE_W
    if not isinstance(height, int) or height < MIN_SIZE_H:
        height = MIN_SIZE_H

    # Set program width and height
    self.root.geometry(f"{width}x{height}")

    for module_data in modules_data:
        if not isinstance(module_data, dict):
            continue
        module_name = module_data.get("name")
        module = self.modules.get(module_name)

        if module:
            hotkey = module_data.get("hotkey", "None")
            if isinstance(hotkey, str):
                module["hotkey"] = hotkey
            sliders_count = module.get("slider", 0)
            checkboxes_count = module.get("checkbox", 0)
            dropdowns_count = module.get("dropdown", 0)
            buttons_count = module.get("button", 0)

            for x in range(sliders_count):
                slider_key = f"{module_name}_{x}"
                value = module_data.get(f"slider_{x}")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    value = _clamp(
                        value,
                        module.get(f"slider_min{x+1}"),
                        module.get(f"slider_max{x+1}"),
                    )
                    self.sliders[slider_key] = value

            for x in range(checkboxes_count):
                checkbox_key = f"{module_name}_{x}"
                value = module_data.get(f"checkbox_{x}")
                if isinstance(value, bool):
                    self.checkboxs[checkbox_key] = value

            for x in range(dropdowns_count):
                dropdown_key = f"{module_name}_{x}"
                value = module_data.get(f"dropdown_{x}")
                values = module.get(f"dropdown_values{x+1}") or []
                if isinstance(value, str) and value in values:
                    self.dropdowns[dropdown_key] = value

            for x in range(buttons_count):
                button_key = f"{module_name}_{x}"
                value = module_data.get(f"button_{x}")
                if isinstance(value, str):
                    self.buttons[button_key] = value

        else:
            print(f"Module {module_name} not found in the class.")


def load_settings(self, json_file):
    user_path = get_user_path(json_file)

    try:
        load_logic(self, user_path)
        return
    except FileNotFoundError:
        pass
    except Exception as exc:
        print(f"Could not load user settings: {exc}")

    try:
        load_logic(self, json_file)
    except Exception as exc:
        # Defaults from _load_defaults are already in place.
        print(f"Could not load default settings: {exc}")


def save_logic(self, path):
    modules_data = []

    # Include program width and height
    modules_data.append({"width": self.root.winfo_width(), "height": self.root.winfo_height()})

    for module_name, module_info in self.modules.items():
        module_data = {
            "name": module_name,
            "hotkey": module_info.get("hotkey", False),
        }

        # Include slider data
        for x in range(module_info.get("slider", 0)):
            slider = self.sliders.get(f"{module_name}_{x}")
            module_data[f"slider_{x}"] = slider if isinstance(slider, (int, float)) else (slider.get() if slider else None)

        # Include checkbox data
        for x in range(module_info.get("checkbox", 0)):
            checkbox = self.checkboxs.get(f"{module_name}_{x}")
            module_data[f"checkbox_{x}"] = checkbox if isinstance(checkbox, bool) else (checkbox.get() if checkbox else None)

        # Include dropdown data
        for x in range(module_info.get("dropdown", 0)):
            dropdown = self.dropdowns.get(f"{module_name}_{x}")
            module_data[f"dropdown_{x}"] = dropdown if isinstance(dropdown, str) else (dropdown.selected_option.get() if dropdown else None)

        #Include button data
        for x in range(module_info.get("button", 0)):
            button = self.buttons.get(f"{module_name}_{x}")
            if isinstance(button, str):
                module_data[f"button_{x}"] = button
            else:
                if button:
                    try:
                        module_data[f"button_{x}"] = button.cget("text")
                    except Exception:
                        module_data[f"button_{x}"] = None
                else:
                    module_data[f"button_{x}"] = None

        # Append module data to the list
        modules_data.append(module_data)

    # Write module data to the options file
    with open(path, 'w', encoding='utf-8') as file:
        json.dump(modules_data, file, indent=4)


def save_settings(self, json_file):
    try:
        shutdown = getattr(self, "shutdown_modules", None)
        if callable(shutdown):
            shutdown()
    except Exception:
        pass

    user_path = get_user_path(json_file)
    try:
        save_logic(self, user_path)
    except Exception as exc:
        print(f"Could not save settings: {exc}")
    try:
        self.root.destroy()
    except Exception:
        pass
