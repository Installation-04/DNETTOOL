"""Outil de développement: capture d'écran de la fenêtre (Xvfb/X11), barre de menus comprise."""
import re


def window_bbox(app):
    """(x0, y0, x1, y1) de la fenêtre avec sa barre de menus (la zone cliente commence sous le menu)."""
    app.update_idletasks()
    m = re.search(r"\+(-?\d+)\+(-?\d+)$", app.wm_geometry())
    ox, oy = (int(m.group(1)), int(m.group(2))) if m else (app.winfo_rootx(), app.winfo_rooty())
    return (ox, oy, app.winfo_rootx() + app.winfo_width(), app.winfo_rooty() + app.winfo_height())


def grab_window(app, path: str):
    app.update_idletasks()
    app.update()
    from PIL import ImageGrab
    ImageGrab.grab(bbox=window_bbox(app), xdisplay=None).save(path)


def schedule_screenshot(app, path: str, delay_ms: int = 3500):
    def grab():
        grab_window(app, path)
        app.destroy()
    app.after(delay_ms, grab)
