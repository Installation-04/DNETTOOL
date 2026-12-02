"""Outil de développement: capture d'écran de la fenêtre (Xvfb/X11) puis fermeture."""


def schedule_screenshot(app, path: str, delay_ms: int = 3500):
    def grab():
        app.update_idletasks()
        app.update()
        from PIL import ImageGrab
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        ImageGrab.grab(bbox=(x, y, x + w, y + h), xdisplay=None).save(path)
        app.destroy()
    app.after(delay_ms, grab)
