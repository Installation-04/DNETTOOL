"""Couleurs et styles ttk pour les modes sombre et clair."""
from tkinter import ttk

PALETTES = {
    "dark": {
        "bg": "#1c1d20", "panel": "#2a2c30", "fg": "#ececec", "muted": "#9aa0a6",
        "ok": "#1e8e3e", "fault": "#c62828", "warn": "#d98200", "info": "#2a6fb0",
        "off": "#5f6368", "tree_bg": "#232529", "tree_sel": "#3b5b8a",
        "row_fault": "#5c2323", "row_warn": "#5a4311", "row_info": "#1f3a57",
        "head_bg": "#34373c", "text_fault": "#ff8a80",
    },
    "light": {
        "bg": "#f2f3f5", "panel": "#e3e5e8", "fg": "#1b1c1f", "muted": "#5f6368",
        "ok": "#1e8e3e", "fault": "#c62828", "warn": "#d98200", "info": "#2a6fb0",
        "off": "#80868b", "tree_bg": "#ffffff", "tree_sel": "#9ec1f0",
        "row_fault": "#fbd2d2", "row_warn": "#fdebc8", "row_info": "#d8e6f5",
        "head_bg": "#d5d8dc", "text_fault": "#b00020",
    },
}


def apply_tree_style(root, mode: str, base_size: int = 12):
    p = PALETTES[mode]
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure("Treeview", background=p["tree_bg"], fieldbackground=p["tree_bg"],
                 foreground=p["fg"], rowheight=int(base_size * 2.4), borderwidth=0,
                 bordercolor=p["tree_bg"], lightcolor=p["tree_bg"], darkcolor=p["tree_bg"],
                 font=("Segoe UI", base_size))
    st.map("Treeview", background=[("selected", p["tree_sel"])],
           foreground=[("selected", p["fg"])])
    st.configure("Treeview.Heading", background=p["head_bg"], foreground=p["fg"],
                 font=("Segoe UI", base_size, "bold"), relief="flat", padding=(6, 6))
    st.map("Treeview.Heading", background=[("active", p["head_bg"])])
    st.configure("Vertical.TScrollbar", background=p["head_bg"], troughcolor=p["tree_bg"],
                 bordercolor=p["tree_bg"], lightcolor=p["head_bg"], darkcolor=p["head_bg"],
                 arrowcolor=p["fg"], gripcount=0)
    st.map("Vertical.TScrollbar", background=[("active", p["muted"])])


def configure_row_tags(tree, mode: str):
    p = PALETTES[mode]
    tree.tag_configure("faute", background=p["row_fault"], foreground=p["text_fault"])
    tree.tag_configure("avert", background=p["row_warn"])
    tree.tag_configure("info", background=p["row_info"])
    tree.tag_configure("ok")
    tree.tag_configure("inconnu", foreground=p["muted"])
