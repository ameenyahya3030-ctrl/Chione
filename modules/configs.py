from utils.options import load_logic
from utils.options import save_logic
from tkinter.messagebox import showinfo
from tkinter import filedialog as fd


def save_config(self, _):
    self.hotkeys_enabled = False
    title = "Config - Error"
    message = "No file saved."
    try:
        filetypes = (
            ('JSON files', '*.json'),
        )

        filename = fd.asksaveasfilename(
            title='Save Configuration',
            defaultextension='.json',
            filetypes=filetypes
        )

        if filename:
            try:
                save_logic(self, filename)
                title = "Config - Success"
                message = f"Config saved to: {filename}"
            except Exception as exc:
                title = "Config - Error"
                message = f"Could not save config: {exc}"
    except Exception as exc:
        title = "Config - Error"
        message = f"Could not save config: {exc}"
    finally:
        self.hotkeys_enabled = True

    showinfo(
        title=title,
        message=message
    )


def load_config(self, _):
    self.hotkeys_enabled = False
    title = "Config - Error"
    message = "No file selected."
    try:
        filetypes = (
            ('JSON files', '*.json'),
        )

        filename = fd.askopenfilename(
            title='Load Configuration',
            initialdir='/',
            filetypes=filetypes)

        if filename:
            try:
                load_logic(self, filename)
                refresh = getattr(self, "refresh_current_page", None)
                if callable(refresh):
                    refresh()
                title = "Config - Success"
                message = f"Config loaded from: {filename}"
            except Exception as exc:
                title = "Config - Error"
                message = f"Could not load config: {exc}"
    except Exception as exc:
        title = "Config - Error"
        message = f"Could not load config: {exc}"
    finally:
        self.hotkeys_enabled = True

    showinfo(
        title=title,
        message=message
    )
