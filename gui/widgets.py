"""Widget components for FluorScope GUI — Light Minimalist Tech Theme."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

import customtkinter as ctk
import numpy as np
from PIL import Image, ImageTk

# ── Light Tech Theme Colors ────────────────────────────────────

COLORS = {
    "bg": "#f5f7fa",
    "surface": "#ffffff",
    "surface_alt": "#eef1f6",
    "border": "#d1d5db",
    "border_light": "#e5e7eb",
    "text": "#1a1a2e",
    "text_secondary": "#6b7280",
    "text_muted": "#9ca3af",
    "accent": "#4a90d9",
    "accent_hover": "#2563eb",
    "accent_light": "#dbeafe",
    "accent_bg": "#eff6ff",
    "success": "#10b981",
    "success_hover": "#059669",
    "success_light": "#d1fae5",
    "error": "#ef4444",
    "error_light": "#fee2e2",
    "warning": "#f59e0b",
    "pending": "#9ca3af",
    "selection": "#dbeafe",
    "sidebar_bg": "#f0f4f8",
    "toolbar_bg": "#ffffff",
    "canvas_bg": "#f8f9fa",
    "header_bg": "#f0f4f8",
    "header_text": "#374151",
    "row_hover": "#f0f7ff",
    "green_btn": "#10b981",
    "green_btn_hover": "#059669",
    "blue_btn": "#4a90d9",
    "blue_btn_hover": "#2563eb",
    "gray_btn": "#e5e7eb",
    "gray_btn_hover": "#d1d5db",
    "gray_btn_text": "#374151",
}


# ── Treeview Light Style ───────────────────────────────────────

_TREEVIEW_STYLE_READY = False


def _ensure_treeview_style() -> None:
    """Configure ttk.Treeview to match the light tech theme (called once)."""
    global _TREEVIEW_STYLE_READY
    if _TREEVIEW_STYLE_READY:
        return
    _TREEVIEW_STYLE_READY = True

    style = ttk.Style()
    style.theme_use("clam")
    style.configure(
        "Light.Treeview",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        fieldbackground=COLORS["surface"],
        rowheight=28,
        borderwidth=0,
    )
    style.configure(
        "Light.Treeview.Heading",
        background=COLORS["header_bg"],
        foreground=COLORS["header_text"],
        relief="flat",
        borderwidth=0,
        font=("", 11, "bold"),
    )
    style.map(
        "Light.Treeview",
        background=[("selected", COLORS["selection"])],
        foreground=[("selected", COLORS["accent"])],
    )
    style.map(
        "Light.Treeview.Heading",
        background=[("active", COLORS["border_light"])],
        foreground=[("active", COLORS["text"])],
    )


# ══════════════════════════════════════════════════════════════
#  Sample Sidebar
# ══════════════════════════════════════════════════════════════


class SampleSidebar(ctk.CTkFrame):
    """Left sidebar listing samples with status indicators."""

    _COLORS_MAP = {
        "ok": COLORS["success"],
        "fail": COLORS["error"],
        "pending": COLORS["pending"],
    }
    _ICONS = {"ok": "\u2713", "fail": "\u2717", "pending": "\u25cb"}

    def __init__(
        self,
        parent: Any,
        on_select: Callable[[str], None],
        **kw: Any,
    ) -> None:
        super().__init__(parent, fg_color=COLORS["sidebar_bg"], **kw)
        self._on_select = on_select
        self._buttons: list[ctk.CTkButton] = []
        self._btn_colors: dict[ctk.CTkButton, str] = {}
        self._selected_btn: ctk.CTkButton | None = None

        ctk.CTkLabel(
            self,
            text="  SAMPLES",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["accent"],
            anchor="w",
        ).pack(fill="x", padx=8, pady=(12, 6))

        self._scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
        )
        self._scroll.pack(fill="both", expand=True, padx=4, pady=(0, 4))

    def set_samples(self, samples: list[tuple[str, str]]) -> None:
        """Populate the sample list. Each item is (name, status)."""
        for btn in self._buttons:
            btn.destroy()
        self._buttons.clear()
        self._btn_colors.clear()
        self._selected_btn = None

        for name, status in samples:
            icon = self._ICONS.get(status, "\u25cb")
            color = self._COLORS_MAP.get(status, COLORS["pending"])
            btn = ctk.CTkButton(
                self._scroll,
                text=f" {icon}  {name}",
                anchor="w",
                height=30,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                text_color=color,
                hover_color=COLORS["accent_light"],
                command=lambda n=name: self._on_select(n),
            )
            btn.pack(fill="x", padx=2, pady=1)
            self._buttons.append(btn)
            self._btn_colors[btn] = color

    def highlight_sample(self, name: str) -> None:
        """Highlight the selected sample button and reset others."""
        for btn in self._buttons:
            btn_name = btn.cget("text").split("  ", 1)[-1]
            if btn_name == name:
                btn.configure(
                    fg_color=COLORS["accent_light"],
                    text_color=COLORS["accent"],
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=self._btn_colors.get(btn, COLORS["pending"]),
                )


# ══════════════════════════════════════════════════════════════
#  Detail Panel
# ══════════════════════════════════════════════════════════════


class DetailPanel(ctk.CTkFrame):
    """Detail view showing info + timepoint data for one sample."""

    _COLUMNS = [
        ("T", 40),
        ("ROI Mean", 80),
        ("Inner", 75),
        ("Ring", 75),
        ("Ring-Inner", 85),
        ("ROI Std", 75),
        ("BG Mean", 75),
        ("Corrected", 80),
        ("ROI px", 75),
        ("Ring px", 75),
    ]

    def __init__(self, parent: Any, **kw: Any) -> None:
        super().__init__(parent, fg_color="transparent", **kw)
        _ensure_treeview_style()

        self._info = ctk.CTkLabel(
            self,
            text="Select a sample to view details",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
            anchor="nw",
            justify="left",
        )
        self._info.pack(fill="x", padx=16, pady=(16, 8))

        ctk.CTkFrame(self, height=2, fg_color=COLORS["border_light"]).pack(
            fill="x", padx=16, pady=4,
        )

        cols = [c[0] for c in self._COLUMNS]
        self.tree = ttk.Treeview(
            self, columns=cols, show="headings", style="Light.Treeview",
        )
        for name, width in self._COLUMNS:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, minwidth=30)

        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)

        self.tree.pack(
            side="left", fill="both", expand=True, padx=(16, 0), pady=(0, 16),
        )
        scroll.pack(side="right", fill="y", pady=(0, 16))

    def update_data(self, name: str, data: dict[str, Any]) -> None:
        """Show detailed stats for a sample."""
        det = data.get("detection", {})
        params = det.get("params", {})

        lines = [
            f"Sample: {name}",
            (
                f"Shape: {data.get('shape', '?')}   "
                f"Timepoints: {data.get('n_timepoints', '?')}"
            ),
            (
                f"Detection: {det.get('method', '?')} -- "
                f"{det.get('status', '?')}   "
                f"Area: {data.get('mask_area_ratio', 0) * 100:.1f}%   "
                f"Solidity: {det.get('solidity', 0):.3f}"
            ),
            (
                f"Expand: {data.get('expand_px', '?')}px   "
                f"Shrink: {data.get('shrink_px', '?')}px   "
                f"Mask: {data.get('mask_pixels', '?')} px   "
                f"Inner: {data.get('inner_pixels', '?')} px   "
                f"Ring: {data.get('ring_pixels', '?')} px"
            ),
        ]
        if params:
            lines.append(
                f"Params: blur={params.get('blur_k')}, "
                f"canny=({params.get('canny_low')},{params.get('canny_high')}), "
                f"dilate={params.get('dilate_iter')}, "
                f"close=({params.get('close_k')}x{params.get('close_iter')})"
            )
        self._info.configure(text="\n".join(lines))

        self.tree.delete(*self.tree.get_children())
        for tp in data.get("timepoints", []):
            self.tree.insert(
                "",
                "end",
                values=(
                    tp["timepoint"],
                    f"{tp['roi_mean']:.1f}",
                    f"{tp['inner_mean']:.1f}",
                    f"{tp['ring_mean']:.1f}",
                    f"{tp['ring_minus_inner']:.1f}",
                    f"{tp['roi_std']:.1f}",
                    f"{tp['bg_mean']:.1f}",
                    f"{tp['corrected_mean']:.1f}",
                    tp.get("roi_pixel_count", "-"),
                    tp.get("ring_pixel_count", "-"),
                ),
            )


# ══════════════════════════════════════════════════════════════
#  Image Viewer
# ══════════════════════════════════════════════════════════════


class ImageViewer(ctk.CTkFrame):
    """Scrollable image viewer with zoom controls."""

    def __init__(self, parent: Any, **kw: Any) -> None:
        super().__init__(parent, fg_color="transparent", **kw)

        # Toolbar
        toolbar = ctk.CTkFrame(self, height=40, fg_color="transparent")
        toolbar.pack(fill="x", padx=8, pady=(8, 4))

        self._title = ctk.CTkLabel(
            toolbar,
            text="No image loaded",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self._title.pack(side="left", padx=8)

        for text, cmd in [
            ("Fit", self._fit),
            ("100%", self._zoom_100),
            ("+", self._zoom_in),
            ("\u2212", self._zoom_out),
        ]:
            ctk.CTkButton(
                toolbar,
                text=text,
                width=50 if len(text) > 1 else 30,
                height=28,
                fg_color=COLORS["gray_btn"],
                hover_color=COLORS["gray_btn_hover"],
                text_color=COLORS["gray_btn_text"],
                command=cmd,
            ).pack(side="right", padx=2)

        # Canvas with scrollbars
        canvas_frame = ctk.CTkFrame(self, fg_color="transparent")
        canvas_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._canvas = tk.Canvas(
            canvas_frame, bg=COLORS["canvas_bg"], highlightthickness=0,
        )
        v_sb = tk.Scrollbar(
            canvas_frame, orient="vertical", command=self._canvas.yview,
        )
        h_sb = tk.Scrollbar(
            canvas_frame, orient="horizontal", command=self._canvas.xview,
        )
        self._canvas.configure(
            xscrollcommand=h_sb.set, yscrollcommand=v_sb.set,
        )

        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_sb.grid(row=0, column=1, sticky="ns")
        h_sb.grid(row=1, column=0, sticky="ew")
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        self._canvas.bind("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind("<Shift-MouseWheel>", self._on_shift_mousewheel)

        # State
        self._image: Image.Image | None = None
        self._photo: ImageTk.PhotoImage | None = None
        self._zoom: float = 1.0
        self._manual_zoom = False

        self._canvas.bind("<Configure>", self._on_canvas_resize)

    def show_image(self, path: Path) -> None:
        """Load and display an image file."""
        if not path.exists():
            self._title.configure(text=f"Not found: {path.name}")
            self._canvas.delete("all")
            return

        self._image = Image.open(path)
        self._title.configure(
            text=f"{path.name}  ({self._image.width} x {self._image.height})",
        )
        self._manual_zoom = False
        self.after(50, self._fit)

    def _render(self) -> None:
        if not self._image:
            return
        w = max(1, int(self._image.width * self._zoom))
        h = max(1, int(self._image.height * self._zoom))
        resized = self._image.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(resized)
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self._canvas.configure(scrollregion=(0, 0, w, h))

    def _fit(self) -> None:
        if not self._image:
            return
        cw = self._canvas.winfo_width()
        if cw <= 1:
            return
        self._zoom = cw / self._image.width
        self._manual_zoom = False
        self._render()

    def _zoom_100(self) -> None:
        self._zoom = 1.0
        self._manual_zoom = True
        self._render()

    def _zoom_in(self) -> None:
        self._zoom = min(self._zoom * 1.25, 5.0)
        self._manual_zoom = True
        self._render()

    def _zoom_out(self) -> None:
        self._zoom = max(self._zoom / 1.25, 0.1)
        self._manual_zoom = True
        self._render()

    def _on_canvas_resize(self, _event: tk.Event) -> None:
        if self._image and not self._manual_zoom:
            self._fit()

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = event.delta
        if abs(delta) > 4:
            delta = delta // 120
        self._canvas.yview_scroll(-delta, "units")

    def _on_shift_mousewheel(self, event: tk.Event) -> None:
        delta = event.delta
        if abs(delta) > 4:
            delta = delta // 120
        self._canvas.xview_scroll(-delta, "units")


# ══════════════════════════════════════════════════════════════
#  TIF Viewer (with min/max adjustment)
# ══════════════════════════════════════════════════════════════


class TifViewer(ctk.CTkFrame):
    """Viewer for raw TIF images with adjustable min/max display range."""

    def __init__(self, parent: Any, **kw: Any) -> None:
        super().__init__(parent, fg_color="transparent", **kw)

        # Top controls
        ctrl = ctk.CTkFrame(self, fg_color=COLORS["surface"])
        ctrl.pack(fill="x", padx=8, pady=(8, 4))

        # File selector row
        row1 = ctk.CTkFrame(ctrl, fg_color="transparent")
        row1.pack(fill="x", padx=8, pady=(8, 2))

        ctk.CTkLabel(
            row1, text="TIF File:", font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
        ).pack(side="left", padx=(0, 4))

        self._file_var = ctk.StringVar(value="(no files)")
        self._file_menu = ctk.CTkOptionMenu(
            row1, variable=self._file_var,
            values=["(no files)"],
            command=self._on_file_changed,
            width=350,
            fg_color=COLORS["gray_btn"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        )
        self._file_menu.pack(side="left", padx=4)

        self._info_label = ctk.CTkLabel(
            row1, text="", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        )
        self._info_label.pack(side="left", padx=8)

        # --- Frame navigation row (only shown for multi-page data) ---
        self._nav_frame = ctk.CTkFrame(ctrl, fg_color="transparent")

        btn_style = {
            "width": 28, "height": 22,
            "fg_color": COLORS["gray_btn"],
            "hover_color": COLORS["gray_btn_hover"],
            "text_color": COLORS["gray_btn_text"],
        }

        # T (timepoint) navigation
        self._t_nav = ctk.CTkFrame(self._nav_frame, fg_color="transparent")
        ctk.CTkLabel(
            self._t_nav, text="T:", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 2))
        self._t_prev = ctk.CTkButton(
            self._t_nav, text="◀", command=self._prev_t, **btn_style,
        )
        self._t_prev.pack(side="left", padx=1)
        self._t_label = ctk.CTkLabel(
            self._t_nav, text="1/1", width=50, font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        )
        self._t_label.pack(side="left")
        self._t_next = ctk.CTkButton(
            self._t_nav, text="▶", command=self._next_t, **btn_style,
        )
        self._t_next.pack(side="left", padx=1)

        # C (channel) navigation
        self._c_nav = ctk.CTkFrame(self._nav_frame, fg_color="transparent")
        ctk.CTkLabel(
            self._c_nav, text="C:", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 2))
        self._c_prev = ctk.CTkButton(
            self._c_nav, text="◀", command=self._prev_c, **btn_style,
        )
        self._c_prev.pack(side="left", padx=1)
        self._c_label = ctk.CTkLabel(
            self._c_nav, text="1/1", width=50, font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        )
        self._c_label.pack(side="left")
        self._c_next = ctk.CTkButton(
            self._c_nav, text="▶", command=self._next_c, **btn_style,
        )
        self._c_next.pack(side="left", padx=1)

        # --- Min/Max sliders row ---
        row2 = ctk.CTkFrame(ctrl, fg_color="transparent")
        row2.pack(fill="x", padx=8, pady=(2, 8))

        ctk.CTkLabel(
            row2, text="Min:", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 4))

        self._min_var = tk.IntVar(value=0)
        self._min_slider = ctk.CTkSlider(
            row2, from_=0, to=255, variable=self._min_var,
            width=160, command=self._on_slider_changed,
            progress_color=COLORS["accent"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
        )
        self._min_slider.pack(side="left", padx=4)

        self._min_entry = ctk.CTkEntry(
            row2, width=55, height=22,
            fg_color=COLORS["surface_alt"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=11),
        )
        self._min_entry.insert(0, "0")
        self._min_entry.bind("<Return>", self._on_min_entry)
        self._min_entry.bind("<FocusOut>", self._on_min_entry)
        self._min_entry.pack(side="left", padx=(0, 16))

        ctk.CTkLabel(
            row2, text="Max:", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 4))

        self._max_var = tk.IntVar(value=255)
        self._max_slider = ctk.CTkSlider(
            row2, from_=0, to=255, variable=self._max_var,
            width=160, command=self._on_slider_changed,
            progress_color=COLORS["accent"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
        )
        self._max_slider.pack(side="left", padx=4)

        self._max_entry = ctk.CTkEntry(
            row2, width=55, height=22,
            fg_color=COLORS["surface_alt"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=11),
        )
        self._max_entry.insert(0, "255")
        self._max_entry.bind("<Return>", self._on_max_entry)
        self._max_entry.bind("<FocusOut>", self._on_max_entry)
        self._max_entry.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            row2, text="Auto", width=50, height=24,
            fg_color=COLORS["gray_btn"],
            hover_color=COLORS["gray_btn_hover"],
            text_color=COLORS["gray_btn_text"],
            command=self._auto_range,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            row2, text="Reset", width=50, height=24,
            fg_color=COLORS["gray_btn"],
            hover_color=COLORS["gray_btn_hover"],
            text_color=COLORS["gray_btn_text"],
            command=self._reset_range,
        ).pack(side="left", padx=4)

        # Canvas for image display
        canvas_frame = ctk.CTkFrame(self, fg_color="transparent")
        canvas_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._canvas = tk.Canvas(
            canvas_frame, bg=COLORS["canvas_bg"], highlightthickness=0,
        )
        v_sb = tk.Scrollbar(canvas_frame, orient="vertical", command=self._canvas.yview)
        h_sb = tk.Scrollbar(canvas_frame, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(xscrollcommand=h_sb.set, yscrollcommand=v_sb.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_sb.grid(row=0, column=1, sticky="ns")
        h_sb.grid(row=1, column=0, sticky="ew")
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        self._canvas.bind("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind("<Configure>", self._on_canvas_resize)

        # State
        self._tif_paths: dict[str, Path] = {}
        self._full_data: np.ndarray | None = None   # original multi-dim array
        self._raw_data: np.ndarray | None = None     # current 2D slice for display
        self._photo: ImageTk.PhotoImage | None = None
        self._data_min: int = 0
        self._data_max: int = 255
        self._current_t: int = 0
        self._current_c: int = 0
        self._n_t: int = 1
        self._n_c: int = 1

    # ── file loading ──────────────────────────────────────────────

    def load_tif_files(self, paths: list[Path]) -> None:
        """Load TIF file list into the dropdown."""
        self._tif_paths = {}
        for p in paths:
            if not p.exists():
                continue
            key = f"{p.parent.name}/{p.name}"
            self._tif_paths[key] = p

        if self._tif_paths:
            names = list(self._tif_paths.keys())
            self._file_menu.configure(values=names)
            self._file_var.set(names[0])
            self._load_tif(names[0])
        else:
            self._file_menu.configure(values=["(no files)"])
            self._file_var.set("(no files)")

    def _on_file_changed(self, name: str) -> None:
        self._load_tif(name)

    def _load_tif(self, name: str) -> None:
        """Load a TIF file and display the first frame."""
        path = self._tif_paths.get(name)
        if not path or not path.exists():
            return

        try:
            import tifffile
            data = tifffile.imread(str(path))
        except Exception:
            self._info_label.configure(text="Failed to read TIF")
            return

        self._full_data = data

        # Determine dimensionality for navigation
        ndim = data.ndim
        if ndim == 4:
            self._n_t = data.shape[0]
            self._n_c = data.shape[1]
            self._current_t = 0
            self._current_c = 0
            self._show_nav(has_t=True, has_c=True)
            display_slice = data[0, 0]
        elif ndim == 3 and data.shape[2] in (3, 4):
            # RGB/RGBA - convert to grayscale, no navigation
            self._n_t = 1
            self._n_c = 1
            self._current_t = 0
            self._current_c = 0
            self._show_nav(has_t=False, has_c=False)
            if data.shape[2] == 4:
                display_slice = np.mean(data[:, :, :3], axis=2)
            else:
                display_slice = np.mean(data, axis=2)
        elif ndim == 3:
            self._n_t = data.shape[0]
            self._n_c = 1
            self._current_t = 0
            self._current_c = 0
            self._show_nav(has_t=True, has_c=False)
            display_slice = data[0]
        elif ndim == 2:
            self._n_t = 1
            self._n_c = 1
            self._current_t = 0
            self._current_c = 0
            self._show_nav(has_t=False, has_c=False)
            display_slice = data
        else:
            # 5D+ - use first two dims as T, C
            self._n_t = data.shape[0]
            self._n_c = data.shape[1] if data.ndim >= 2 else 1
            self._current_t = 0
            self._current_c = 0
            self._show_nav(has_t=True, has_c=(data.ndim >= 2 and data.shape[1] > 1))
            display_slice = data[0, 0] if data.ndim >= 2 else data[0]

        self._raw_data = display_slice.astype(np.float64)
        self._data_min = int(np.min(display_slice))
        self._data_max = int(np.max(display_slice))

        # Update slider ranges
        slider_max = max(self._data_max, 255)
        self._min_slider.configure(to=slider_max)
        self._max_slider.configure(to=slider_max)
        self._min_var.set(self._data_min)
        self._max_var.set(self._data_max)

        self._update_info()
        self._update_nav_labels()
        self._render_tif()

    # ── navigation ────────────────────────────────────────────────

    def _show_nav(self, has_t: bool, has_c: bool) -> None:
        """Show/hide the navigation row."""
        for w in self._nav_frame.winfo_children():
            w.pack_forget()
        if has_t:
            self._t_nav.pack(side="left", padx=(0, 16))
        if has_c:
            self._c_nav.pack(side="left", padx=(0, 8))
        if has_t or has_c:
            self._nav_frame.pack(fill="x", padx=8, pady=(0, 2))
        else:
            self._nav_frame.pack_forget()

    def _update_nav_labels(self) -> None:
        """Update navigation labels with current position."""
        self._t_label.configure(text=f"{self._current_t + 1}/{self._n_t}")
        self._c_label.configure(text=f"{self._current_c + 1}/{self._n_c}")
        self._t_prev.configure(state="normal" if self._current_t > 0 else "disabled")
        self._t_next.configure(state="normal" if self._current_t < self._n_t - 1 else "disabled")
        self._c_prev.configure(state="normal" if self._current_c > 0 else "disabled")
        self._c_next.configure(state="normal" if self._current_c < self._n_c - 1 else "disabled")

    def _extract_slice(self) -> np.ndarray:
        """Extract the current 2D slice from full_data based on current_t/c."""
        d = self._full_data
        if d.ndim == 4:
            return d[self._current_t, self._current_c]
        elif d.ndim == 3 and d.shape[2] in (3, 4):
            if d.shape[2] == 4:
                return np.mean(d[:, :, :3], axis=2)
            return np.mean(d, axis=2)
        elif d.ndim == 3:
            return d[self._current_t]
        elif d.ndim >= 5:
            idx = (self._current_t, self._current_c) + (0,) * (d.ndim - 2)
            return d[idx]
        return d

    def _navigate(self) -> None:
        """Extract current slice and re-render."""
        display_slice = self._extract_slice()
        self._raw_data = display_slice.astype(np.float64)
        self._data_min = int(np.min(display_slice))
        self._data_max = int(np.max(display_slice))

        slider_max = max(self._data_max, 255)
        self._min_slider.configure(to=slider_max)
        self._max_slider.configure(to=slider_max)
        self._min_var.set(self._data_min)
        self._max_var.set(self._data_max)

        self._update_info()
        self._update_nav_labels()
        self._render_tif()

    def _prev_t(self) -> None:
        if self._current_t > 0:
            self._current_t -= 1
            self._navigate()

    def _next_t(self) -> None:
        if self._current_t < self._n_t - 1:
            self._current_t += 1
            self._navigate()

    def _prev_c(self) -> None:
        if self._current_c > 0:
            self._current_c -= 1
            self._navigate()

    def _next_c(self) -> None:
        if self._current_c < self._n_c - 1:
            self._current_c += 1
            self._navigate()

    # ── min/max controls ──────────────────────────────────────────

    def _on_slider_changed(self, _val: Any = None) -> None:
        vmin = int(self._min_var.get())
        vmax = int(self._max_var.get())
        self._min_entry.delete(0, "end")
        self._min_entry.insert(0, str(vmin))
        self._max_entry.delete(0, "end")
        self._max_entry.insert(0, str(vmax))
        self._render_tif()

    def _apply_entry_value(self, entry: ctk.CTkEntry, var: tk.IntVar,
                           slider: ctk.CTkSlider) -> None:
        """Validate entry text and apply to slider variable."""
        try:
            val = int(entry.get())
        except ValueError:
            val = var.get()
        lo, hi = 0, int(slider.cget("to"))
        val = max(lo, min(hi, val))
        var.set(val)
        entry.delete(0, "end")
        entry.insert(0, str(val))

    def _on_min_entry(self, _event: tk.Event | None = None) -> None:
        self._apply_entry_value(self._min_entry, self._min_var, self._min_slider)
        self._render_tif()

    def _on_max_entry(self, _event: tk.Event | None = None) -> None:
        self._apply_entry_value(self._max_entry, self._max_var, self._max_slider)
        self._render_tif()

    def _auto_range(self) -> None:
        """Set sliders to 2nd-98th percentile of data."""
        if self._raw_data is None:
            return
        p2 = int(np.percentile(self._raw_data, 2))
        p98 = int(np.percentile(self._raw_data, 98))
        self._min_var.set(p2)
        self._max_var.set(p98)
        self._min_entry.delete(0, "end")
        self._min_entry.insert(0, str(p2))
        self._max_entry.delete(0, "end")
        self._max_entry.insert(0, str(p98))
        self._render_tif()

    def _reset_range(self) -> None:
        """Reset sliders to full data range."""
        self._min_var.set(self._data_min)
        self._max_var.set(self._data_max)
        self._min_entry.delete(0, "end")
        self._min_entry.insert(0, str(self._data_min))
        self._max_entry.delete(0, "end")
        self._max_entry.insert(0, str(self._data_max))
        self._render_tif()

    # ── rendering ─────────────────────────────────────────────────

    def _update_info(self) -> None:
        """Update the info label with current slice metadata."""
        if self._raw_data is None:
            return
        shape_str = f"{self._raw_data.shape}"
        dtype_str = f"{self._raw_data.dtype}"
        self._info_label.configure(
            text=f"Shape: {shape_str}  Range: [{self._data_min}, {self._data_max}]  {dtype_str}",
        )

    def _render_tif(self) -> None:
        """Render the TIF image fitted to the canvas."""
        if self._raw_data is None:
            return

        vmin = self._min_var.get()
        vmax = self._max_var.get()
        if vmax <= vmin:
            vmax = vmin + 1

        # Clip and normalize to 0-255
        clipped = np.clip(self._raw_data, vmin, vmax)
        normalized = ((clipped - vmin) / (vmax - vmin) * 255).astype(np.uint8)

        img = Image.fromarray(normalized, mode="L")

        # Fit to canvas (both width and height), maintain aspect ratio
        cw = max(1, self._canvas.winfo_width())
        ch = max(1, self._canvas.winfo_height())
        scale = min(cw / img.width, ch / img.height)
        new_w = max(1, int(img.width * scale))
        new_h = max(1, int(img.height * scale))
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        # Center image in canvas
        ox = max(0, (cw - new_w) // 2)
        oy = max(0, (ch - new_h) // 2)

        self._photo = ImageTk.PhotoImage(img)
        self._canvas.delete("all")
        self._canvas.create_image(ox, oy, anchor="nw", image=self._photo)
        self._canvas.configure(scrollregion=(0, 0, max(cw, new_w), max(ch, new_h)))

    def _on_canvas_resize(self, _event: tk.Event) -> None:
        if self._raw_data is not None:
            self._render_tif()

    def _on_mousewheel(self, event: tk.Event) -> None:
        delta = event.delta
        if abs(delta) > 4:
            delta = delta // 120
        self._canvas.yview_scroll(-delta, "units")


# ══════════════════════════════════════════════════════════════
#  Multi-Droplet Detail Panel
# ══════════════════════════════════════════════════════════════


class MultiDropletPanel(ctk.CTkFrame):
    """Panel showing multi-droplet analysis results with 3 methods."""

    def __init__(self, parent: Any, **kw: Any) -> None:
        super().__init__(parent, fg_color="transparent", **kw)
        _ensure_treeview_style()

        # Info section
        self._info = ctk.CTkLabel(
            self,
            text="Run multi-droplet analysis to see results",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
            anchor="nw",
            justify="left",
        )
        self._info.pack(fill="x", padx=16, pady=(16, 8))

        ctk.CTkFrame(self, height=2, fg_color=COLORS["border_light"]).pack(
            fill="x", padx=16, pady=4,
        )

        # Method selector
        method_frame = ctk.CTkFrame(self, fg_color="transparent")
        method_frame.pack(fill="x", padx=16, pady=(4, 4))

        ctk.CTkLabel(
            method_frame, text="View:", font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
        ).pack(side="left", padx=(0, 4))

        self._method_var = ctk.StringVar(value="Avg Mean Intensity")
        self._method_menu = ctk.CTkOptionMenu(
            method_frame, variable=self._method_var,
            values=[
                "Avg Mean Intensity",
                "Background-Corrected Mean",
                "Sample / Background Ratio",
                "Size Distribution",
            ],
            command=self._on_method_changed,
            width=240,
            fg_color=COLORS["gray_btn"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        )
        self._method_menu.pack(side="left", padx=4)

        # Summary table (per-timepoint averages)
        sum_frame = ctk.CTkFrame(self, fg_color="transparent")
        sum_frame.pack(fill="x", padx=16, pady=(4, 0))

        self.sum_tree = ttk.Treeview(
            sum_frame, show="headings", style="Light.Treeview", height=4,
        )
        sum_scroll = ttk.Scrollbar(
            sum_frame, orient="vertical", command=self.sum_tree.yview,
        )
        self.sum_tree.configure(yscrollcommand=sum_scroll.set)
        self.sum_tree.pack(side="left", fill="x", expand=True)
        sum_scroll.pack(side="right", fill="y")

        # Timepoint selector for detail view
        tp_sel_frame = ctk.CTkFrame(self, fg_color="transparent")
        tp_sel_frame.pack(fill="x", padx=16, pady=(8, 2))

        ctk.CTkLabel(
            tp_sel_frame, text="Timepoint:", font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
        ).pack(side="left", padx=(0, 4))

        self._tp_var = ctk.StringVar(value="")
        self._tp_menu = ctk.CTkOptionMenu(
            tp_sel_frame, variable=self._tp_var,
            values=[],
            command=self._on_tp_selected,
            width=120,
            fg_color=COLORS["gray_btn"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        )
        self._tp_menu.pack(side="left", padx=4)

        self._tp_info = ctk.CTkLabel(
            tp_sel_frame, text="", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        )
        self._tp_info.pack(side="left", padx=8)

        # Detail table (per-droplet for selected timepoint)
        detail_frame = ctk.CTkFrame(self, fg_color="transparent")
        detail_frame.pack(fill="both", expand=True, padx=16, pady=(2, 16))

        self.detail_tree = ttk.Treeview(
            detail_frame, show="headings", style="Light.Treeview",
        )
        detail_scroll = ttk.Scrollbar(
            detail_frame, orient="vertical", command=self.detail_tree.yview,
        )
        self.detail_tree.configure(yscrollcommand=detail_scroll.set)
        self.detail_tree.pack(side="left", fill="both", expand=True)
        detail_scroll.pack(side="right", fill="y")

        # State
        self._current_data: dict[str, Any] | None = None
        self._current_method: str = "Avg Mean Intensity"
        self._tp_sel_frame = tp_sel_frame
        self._detail_frame = detail_frame

    def update_data(self, name: str, data: dict[str, Any]) -> None:
        """Show multi-droplet results."""
        self._current_data = data

        n_droplets = data.get("n_droplets", 0)
        n_tp = data.get("n_timepoints", 0)
        size = data.get("size_stats", {})

        lines = [
            f"Sample: {name}   Type: Multi-Droplet",
            f"Droplets: {n_droplets}   Timepoints: {n_tp}   BF Shape: {data.get('bf_shape', '?')}",
        ]
        if size:
            lines.append(
                f"Size: mean_area={size.get('area_mean', 0):.0f}px   "
                f"mean_radius={size.get('radius_mean', 0):.1f}px   "
                f"circularity={size.get('circularity_mean', 0):.2f}"
            )
        self._info.configure(text="\n".join(lines))

        self._show_method("Avg Mean Intensity")

    def _on_method_changed(self, method: str) -> None:
        self._current_method = method
        self._show_method(method)

    def _show_method(self, method: str) -> None:
        """Update the summary + detail tables for the selected view."""
        if not self._current_data:
            return

        self.sum_tree.delete(*self.sum_tree.get_children())
        self.sum_tree["columns"] = ()
        self.detail_tree.delete(*self.detail_tree.get_children())
        self.detail_tree["columns"] = ()

        tps = self._current_data.get("timepoints", [])

        if method == "Size Distribution":
            self._show_size_distribution()
            return

        # Show timepoint selector and detail area for method views
        self._tp_sel_frame.pack(fill="x", padx=16, pady=(8, 2))
        self._detail_frame.pack(fill="both", expand=True, padx=16, pady=(2, 16))

        # Populate summary table (per-timepoint averages)
        if method == "Avg Mean Intensity":
            self._show_summary_m1(tps)
        elif method == "Background-Corrected Mean":
            self._show_summary_m2(tps)
        elif method == "Sample / Background Ratio":
            self._show_summary_m3(tps)

        # Populate timepoint selector
        tp_labels = [tp.get("timepoint_label", f"T={i}") for i, tp in enumerate(tps)]
        self._tp_menu.configure(values=tp_labels)
        if tp_labels:
            self._tp_var.set(tp_labels[0])

        # Show detail for first timepoint
        self._show_detail(0)

    def _show_summary_m1(self, tps: list[dict]) -> None:
        """Avg Mean Intensity — summary per timepoint."""
        cols = ["Timepoint", "Avg Mean", "Std Mean", "Avg Total", "BG Mean"]
        self.sum_tree["columns"] = cols
        for c in cols:
            self.sum_tree.heading(c, text=c)
            self.sum_tree.column(c, width=120, minwidth=80)

        for tp in tps:
            m = tp.get("method1", {})
            self.sum_tree.insert("", "end", values=(
                tp.get("timepoint_label", "?"),
                f"{m.get('avg_mean', 0):.2f}",
                f"{m.get('std_mean', 0):.2f}",
                f"{m.get('avg_total', 0):.1f}",
                f"{tp.get('bg_mean', 0):.2f}",
            ))

    def _show_summary_m2(self, tps: list[dict]) -> None:
        """Background-Corrected Mean — summary per timepoint."""
        cols = ["Timepoint", "Avg Corrected", "Std Corrected", "BG Mean"]
        self.sum_tree["columns"] = cols
        for c in cols:
            self.sum_tree.heading(c, text=c)
            self.sum_tree.column(c, width=130, minwidth=80)

        for tp in tps:
            m = tp.get("method2", {})
            self.sum_tree.insert("", "end", values=(
                tp.get("timepoint_label", "?"),
                f"{m.get('avg_corrected', 0):.2f}",
                f"{m.get('std_corrected', 0):.2f}",
                f"{tp.get('bg_mean', 0):.2f}",
            ))

    def _show_summary_m3(self, tps: list[dict]) -> None:
        """Sample / Background Ratio — summary per timepoint."""
        cols = ["Timepoint", "Avg Ratio", "Std Ratio", "BG Mean"]
        self.sum_tree["columns"] = cols
        for c in cols:
            self.sum_tree.heading(c, text=c)
            self.sum_tree.column(c, width=130, minwidth=80)

        for tp in tps:
            m = tp.get("method3", {})
            self.sum_tree.insert("", "end", values=(
                tp.get("timepoint_label", "?"),
                f"{m.get('avg_ratio', 0):.3f}",
                f"{m.get('std_ratio', 0):.3f}",
                f"{tp.get('bg_mean', 0):.2f}",
            ))

    def _on_tp_selected(self, label: str) -> None:
        """User picked a timepoint from the dropdown."""
        tps = self._current_data.get("timepoints", []) if self._current_data else []
        for i, tp in enumerate(tps):
            if tp.get("timepoint_label", f"T={i}") == label:
                self._show_detail(i)
                return

    def _show_detail(self, tp_idx: int) -> None:
        """Show per-droplet detail for the given timepoint index."""
        if not self._current_data:
            return

        tps = self._current_data.get("timepoints", [])
        if tp_idx >= len(tps):
            return

        self.detail_tree.delete(*self.detail_tree.get_children())
        self.detail_tree["columns"] = ()

        tp = tps[tp_idx]
        method = self._current_method
        pds = tp.get("per_droplet", [])

        if method == "Avg Mean Intensity":
            cols = ["Droplet", "Mean", "Total", "Pixels"]
            self.detail_tree["columns"] = cols
            for c in cols:
                self.detail_tree.heading(c, text=c)
                self.detail_tree.column(c, width=110, minwidth=70)

            m1 = tp.get("method1", {})
            means = m1.get("per_droplet_means", [])
            totals = m1.get("per_droplet_totals", [])
            for i, pd in enumerate(pds):
                self.detail_tree.insert("", "end", values=(
                    f"#{pd.get('droplet_id', i + 1)}",
                    f"{means[i]:.2f}" if i < len(means) else f"{pd.get('mean', 0):.2f}",
                    f"{totals[i]:.1f}" if i < len(totals) else f"{pd.get('total', 0):.1f}",
                    pd.get("pixel_count", 0),
                ))

            n = len(pds)
            avg = m1.get("avg_mean", 0)
            std = m1.get("std_mean", 0)
            self._tp_info.configure(text=f"{n} droplets  |  Avg: {avg:.2f} ± {std:.2f}")

        elif method == "Background-Corrected Mean":
            cols = ["Droplet", "Mean", "Corrected", "BG Mean"]
            self.detail_tree["columns"] = cols
            for c in cols:
                self.detail_tree.heading(c, text=c)
                self.detail_tree.column(c, width=110, minwidth=70)

            bg = tp.get("bg_mean", 0)
            m2 = tp.get("method2", {})
            corrected = m2.get("per_droplet_corrected", [])
            for i, pd in enumerate(pds):
                self.detail_tree.insert("", "end", values=(
                    f"#{pd.get('droplet_id', i + 1)}",
                    f"{pd.get('mean', 0):.2f}",
                    f"{corrected[i]:.2f}" if i < len(corrected) else "?",
                    f"{bg:.2f}",
                ))

            n = len(pds)
            avg = m2.get("avg_corrected", 0)
            std = m2.get("std_corrected", 0)
            self._tp_info.configure(text=f"{n} droplets  |  Avg: {avg:.2f} ± {std:.2f}")

        elif method == "Sample / Background Ratio":
            cols = ["Droplet", "Mean", "Ratio", "BG Mean"]
            self.detail_tree["columns"] = cols
            for c in cols:
                self.detail_tree.heading(c, text=c)
                self.detail_tree.column(c, width=110, minwidth=70)

            bg = tp.get("bg_mean", 0)
            m3 = tp.get("method3", {})
            ratios = m3.get("per_droplet_ratio", [])
            for i, pd in enumerate(pds):
                self.detail_tree.insert("", "end", values=(
                    f"#{pd.get('droplet_id', i + 1)}",
                    f"{pd.get('mean', 0):.2f}",
                    f"{ratios[i]:.3f}" if i < len(ratios) else "?",
                    f"{bg:.2f}",
                ))

            n = len(pds)
            avg = m3.get("avg_ratio", 0)
            std = m3.get("std_ratio", 0)
            self._tp_info.configure(text=f"{n} droplets  |  Avg: {avg:.3f} ± {std:.3f}")

    def _show_size_distribution(self) -> None:
        """Show size distribution of detected droplets."""
        # Hide timepoint selector and detail table
        self._tp_sel_frame.pack_forget()
        self._detail_frame.pack_forget()

        cols = ["Droplet", "Area (px)", "Radius (px)", "Circularity"]
        self.sum_tree["columns"] = cols
        for c in cols:
            self.sum_tree.heading(c, text=c)
            self.sum_tree.column(c, width=120, minwidth=60)

        for d in self._current_data.get("droplets", []):
            self.sum_tree.insert("", "end", values=(
                f"#{d.get('id', '?')}",
                f"{d.get('area', 0):.0f}",
                f"{d.get('radius', 0):.1f}",
                f"{d.get('circularity', 0):.3f}",
            ))


# ══════════════════════════════════════════════════════════════
#  Chart Viewer
# ══════════════════════════════════════════════════════════════


class ChartViewer(ctk.CTkFrame):
    """Viewer for comparison chart images with a dropdown selector."""

    def __init__(self, parent: Any, **kw: Any) -> None:
        super().__init__(parent, fg_color="transparent", **kw)

        # Selector bar
        selector = ctk.CTkFrame(self, height=40, fg_color="transparent")
        selector.pack(fill="x", padx=8, pady=(8, 4))

        ctk.CTkLabel(
            selector, text="Chart:", font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
        ).pack(side="left", padx=(8, 4))

        self._chart_var = ctk.StringVar(value="(no charts)")
        self._menu = ctk.CTkOptionMenu(
            selector,
            variable=self._chart_var,
            values=["(no charts)"],
            command=self._on_changed,
            width=450,
            fg_color=COLORS["gray_btn"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
        )
        self._menu.pack(side="left", padx=4)

        # Scrollable image area
        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._label = ctk.CTkLabel(
            self._scroll, text="Run analysis to generate charts",
            text_color=COLORS["text_secondary"],
            anchor="center",
        )
        self._label.pack(padx=0, pady=0)

        # State
        self._chart_paths: dict[str, Path] = {}
        self._ctk_image: ctk.CTkImage | None = None
        self._current_img: Image.Image | None = None
        self._last_display_w: int = 0
        self._last_display_h: int = 0
        self._pending_render: str | None = None

        # Re-render on resize — bind to outer frame for reliable width
        self.bind("<Configure>", self._on_outer_resize, add="+")
        self._scroll.bind("<Configure>", self._on_scroll_resize, add="+")

    def load_charts(self, paths: list[Path]) -> None:
        """Load available chart images into the selector."""
        self._chart_paths = {p.stem: p for p in paths if p.exists()}

        if self._chart_paths:
            names = list(self._chart_paths.keys())
            self._menu.configure(values=names)
            self._chart_var.set(names[0])
            self._show(names[0])
        else:
            self._menu.configure(values=["(no charts)"])
            self._chart_var.set("(no charts)")

    def _on_changed(self, name: str) -> None:
        self._show(name)

    def _show(self, name: str) -> None:
        path = self._chart_paths.get(name)
        if not path or not path.exists():
            return

        self._current_img = Image.open(path)
        self._pending_render = name
        # Reset display size to force re-render for the new image
        self._last_display_w = 0
        self._last_display_h = 0
        # Defer rendering until layout is complete
        self.after(100, self._render_chart)

    def _calc_available_size(self) -> tuple[int, int]:
        """Return (available_width, max_height) for the chart image."""
        # Total outer frame width minus padding / scrollbar
        self.update_idletasks()
        outer_w = self.winfo_width()
        if outer_w < 100:
            outer_w = 700
        avail_w = max(200, outer_w - 50)

        # Max height: use ~85% of the outer frame height for the scroll area
        outer_h = self.winfo_height()
        if outer_h < 100:
            outer_h = 500
        # Subtract selector bar height (~50px) and padding
        max_h = max(200, int((outer_h - 50) * 0.85))

        return avail_w, max_h

    def _render_chart(self) -> None:
        """Render the current chart image scaled to fill available space."""
        if not self._current_img:
            return

        avail_w, max_h = self._calc_available_size()

        img_w, img_h = self._current_img.width, self._current_img.height

        # Scale to fit width
        ratio = avail_w / img_w
        disp_w = int(avail_w)
        disp_h = int(img_h * ratio)

        # If height exceeds max, scale by height instead
        if disp_h > max_h:
            ratio = max_h / img_h
            disp_h = int(max_h)
            disp_w = int(img_w * ratio)

        # Avoid re-rendering identical size
        if disp_w == self._last_display_w and disp_h == self._last_display_h:
            return

        self._last_display_w = disp_w
        self._last_display_h = disp_h

        resized = self._current_img.resize((disp_w, disp_h), Image.LANCZOS)
        self._ctk_image = ctk.CTkImage(
            light_image=resized,
            dark_image=resized,
            size=(disp_w, disp_h),
        )
        self._label.configure(image=self._ctk_image, text="")
        self._pending_render = None

    def _on_outer_resize(self, _event: tk.Event) -> None:
        """Debounced re-render when outer frame resizes."""
        if not self._current_img:
            return
        if hasattr(self, "_resize_after"):
            self.after_cancel(self._resize_after)
        self._resize_after = self.after(200, self._on_resize_done)

    def _on_scroll_resize(self, _event: tk.Event) -> None:
        """Also handle scroll-frame resize as a fallback."""
        if not self._current_img:
            return
        if hasattr(self, "_resize_after"):
            self.after_cancel(self._resize_after)
        self._resize_after = self.after(200, self._on_resize_done)

    def _on_resize_done(self) -> None:
        if not self._current_img:
            return
        self._render_chart()

    def refit(self) -> None:
        """Re-render the current chart to fit the available width."""
        if self._current_img:
            self._last_display_w = 0
            self._last_display_h = 0
            self.after(100, self._render_chart)


