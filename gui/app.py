"""FluorScope GUI -- Main Application Window (Light Tech Theme)."""

from __future__ import annotations

import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from gui.widgets import (
    COLORS,
    ChartViewer,
    DetailPanel,
    ImageViewer,
    MultiDropletPanel,
    SampleSidebar,
    TifViewer,
)

# Ensure the project root is importable for pipeline modules
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from gui.runner import (
    RunResult,
    find_files,
    generate_multi_droplet_charts,
    load_config,
    load_failed,
    load_multi_results,
    load_results,
    run_analysis_only,
    run_full_pipeline,
    run_multi_droplet_analysis,
    save_config,
)


class FluorScopeApp(ctk.CTk):
    """Main GUI application for fluorescence analysis."""

    def __init__(self, initial_path: Path | None = None) -> None:
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        super().__init__()

        self.title("FluorScope -- Fluorescence Analysis")
        self.geometry("1440x900")
        self.minsize(1000, 600)
        self.configure(fg_color=COLORS["bg"])

        self.input_path: Path | None = initial_path
        self.results: dict[str, dict[str, Any]] = {}
        self.multi_results: dict[str, dict[str, Any]] = {}
        self.file_info: dict | None = None
        self.selected_sample: str = ""
        self._is_running = False
        self._config = load_config()
        self._last_path: str = self._config.get("last_path", "")
        saved_mode = self._config.get("mode", "single")
        self._mode: str = saved_mode if saved_mode in ("single", "multi") else "single"

        self._build_ui()

        if initial_path and initial_path.is_dir():
            self._path_var.set(str(initial_path))
            self.after(300, self._load_path)
        elif self._last_path and Path(self._last_path).is_dir():
            self._path_var.set(self._last_path)

    # -- Layout ------------------------------------------------

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_toolbar()

        self.sidebar = SampleSidebar(
            self, on_select=self._on_sample_selected, width=250,
        )
        self.sidebar.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=(0, 8))

        self._build_content()

        self._status_var = ctk.StringVar(value="  Ready -- select a path to begin")
        ctk.CTkLabel(
            self, textvariable=self._status_var,
            anchor="w", height=24,
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            fg_color=COLORS["bg"],
        ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 4))

    def _build_toolbar(self) -> None:
        toolbar = ctk.CTkFrame(
            self, height=56, corner_radius=0,
            fg_color=COLORS["toolbar_bg"],
            border_width=1, border_color=COLORS["border_light"],
        )
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew")
        toolbar.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(
            toolbar, text="  FluorScope",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=COLORS["accent"],
        ).grid(row=0, column=0, padx=(16, 4), pady=12)

        ctk.CTkLabel(
            toolbar, text="by jiawen",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_muted"],
        ).grid(row=0, column=1, padx=(0, 8), pady=12, sticky="s")

        ctk.CTkLabel(
            toolbar, text="|", text_color=COLORS["border"],
            font=ctk.CTkFont(size=18),
        ).grid(row=0, column=2, padx=4)

        self._path_var = ctk.StringVar()
        ctk.CTkEntry(
            toolbar, textvariable=self._path_var,
            placeholder_text="Path to data directory...", height=36,
            fg_color=COLORS["surface"],
            border_color=COLORS["border"],
            text_color=COLORS["text"],
        ).grid(row=0, column=2, sticky="ew", padx=4, pady=12)

        ctk.CTkButton(
            toolbar, text="Browse", width=80, height=36,
            command=self._browse_path,
            fg_color=COLORS["gray_btn"],
            hover_color=COLORS["gray_btn_hover"],
            text_color=COLORS["gray_btn_text"],
        ).grid(row=0, column=3, padx=4, pady=12)

        ctk.CTkButton(
            toolbar, text="Load", width=70, height=36,
            command=self._load_path,
            fg_color=COLORS["gray_btn"],
            hover_color=COLORS["gray_btn_hover"],
            text_color=COLORS["gray_btn_text"],
        ).grid(row=0, column=4, padx=4, pady=12)

        self._mode_var = ctk.StringVar(
            value="Single" if self._mode == "single" else "Multi",
        )
        self._mode_switch = ctk.CTkSegmentedButton(
            toolbar, values=["Single", "Multi"],
            variable=self._mode_var,
            command=self._on_mode_changed,
            height=36,
            fg_color=COLORS["surface_alt"],
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color=COLORS["surface_alt"],
            unselected_hover_color=COLORS["border_light"],
            text_color=COLORS["text"],
        )
        self._mode_switch.grid(row=0, column=5, padx=(8, 4), pady=12)

        self._run_btn = ctk.CTkButton(
            toolbar, text="Run Pipeline", width=120, height=36,
            command=self._run_pipeline,
            fg_color=COLORS["green_btn"],
            hover_color=COLORS["green_btn_hover"],
            text_color="#ffffff",
        )
        self._analyze_btn = ctk.CTkButton(
            toolbar, text="Analyze TIFs", width=110, height=36,
            command=self._run_analysis,
            fg_color=COLORS["blue_btn"],
            hover_color=COLORS["blue_btn_hover"],
            text_color="#ffffff",
        )
        self._multi_btn = ctk.CTkButton(
            toolbar, text="Run Analysis", width=120, height=36,
            command=self._run_multi_droplet,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            text_color="#ffffff",
        )

        ctk.CTkButton(
            toolbar, text="Open Report", width=100, height=36,
            command=self._open_report,
            fg_color=COLORS["gray_btn"],
            hover_color=COLORS["gray_btn_hover"],
            text_color=COLORS["gray_btn_text"],
        ).grid(row=0, column=9, padx=(4, 16), pady=12)

        self._apply_mode_to_toolbar()

    def _build_content(self) -> None:
        self.tabview = ctk.CTkTabview(
            self, anchor="nw",
            fg_color=COLORS["surface"],
            segmented_button_fg_color=COLORS["surface_alt"],
            segmented_button_selected_color=COLORS["accent"],
            segmented_button_selected_hover_color=COLORS["accent_hover"],
            segmented_button_unselected_color=COLORS["surface_alt"],
            segmented_button_unselected_hover_color=COLORS["border_light"],
            text_color=COLORS["text"],
            text_color_disabled=COLORS["text_muted"],
        )
        self.tabview.grid(row=1, column=1, sticky="nsew", padx=8, pady=(0, 8))

        tab_d = self.tabview.add("Detail")
        tab_i = self.tabview.add("Images")
        tab_t = self.tabview.add("TIF Viewer")
        tab_c = self.tabview.add("Charts")

        self.tabview.configure(command=self._on_tab_changed)

        # Detail tab hosts both panels; visibility follows the current mode.
        self.detail_panel = DetailPanel(tab_d)
        self.multi_panel = MultiDropletPanel(tab_d)
        if self._mode == "multi":
            self.multi_panel.pack(fill="both", expand=True)
        else:
            self.detail_panel.pack(fill="both", expand=True)

        self.image_viewer = ImageViewer(tab_i)
        self.image_viewer.pack(fill="both", expand=True)

        self.tif_viewer = TifViewer(tab_t)
        self.tif_viewer.pack(fill="both", expand=True)

        self.chart_viewer = ChartViewer(tab_c)
        self.chart_viewer.pack(fill="both", expand=True)

    # -- Mode Management ---------------------------------------

    def _apply_mode_to_toolbar(self) -> None:
        """Show/hide run buttons based on the current mode."""
        for btn in (self._run_btn, self._analyze_btn, self._multi_btn):
            btn.grid_forget()

        if self._mode == "single":
            self._run_btn.grid(row=0, column=6, padx=4, pady=12)
            self._analyze_btn.grid(row=0, column=7, padx=4, pady=12)
        else:
            self._multi_btn.grid(row=0, column=6, padx=4, pady=12)

    def _on_mode_changed(self, value: str) -> None:
        new_mode = "multi" if value == "Multi" else "single"
        if new_mode == self._mode:
            return
        self._mode = new_mode
        self._config = {**self._config, "mode": new_mode}
        save_config(self._config)

        self._apply_mode_to_toolbar()
        self._show_detail_panel(multi=(new_mode == "multi"))
        self.selected_sample = ""

        if self.input_path and self.input_path.is_dir():
            self._load_path()

    # -- Path Management ---------------------------------------

    def _browse_path(self) -> None:
        initial = self._path_var.get().strip() or self._last_path
        if initial and not Path(initial).is_dir():
            initial = ""
        path = filedialog.askdirectory(
            title="Select Data Directory",
            initialdir=initial or None,
        )
        if path:
            self._path_var.set(path)
            self._load_path()

    def _load_path(self) -> None:
        path_str = self._path_var.get().strip()
        if not path_str:
            self._set_status("Please select a path first")
            return

        path = Path(path_str)
        if not path.is_dir():
            self._set_status(f"Not a directory: {path}")
            return

        self.input_path = path
        self._last_path = str(path)
        save_config({**self._config, "last_path": str(path)})
        self._config = {**self._config, "last_path": str(path)}

        self.file_info = find_files(path)
        self.results = load_results(self.file_info["results_dir"])
        self.multi_results = load_multi_results(self.file_info["results_dir"])
        failed = load_failed(self.file_info["results_dir"])

        samples = self._build_sample_list(path, failed)
        self.sidebar.set_samples(samples)

        if self._mode == "multi" and self.multi_results:
            generate_multi_droplet_charts(
                self.multi_results, self.file_info["results_dir"],
            )
        self._load_charts()

        # Load TIF files for TIF Viewer
        tif_files = self.file_info["tif"]
        if not tif_files:
            # Also look for TIF files in subdirectories (multi-droplet)
            tif_files = sorted(path.rglob("*.tif"))
        self.tif_viewer.load_tif_files(tif_files)

        n_nd2 = len(self.file_info["nd2"])
        n_tif = len(self.file_info["tif"])
        if self._mode == "multi":
            self._set_status(
                f"[Multi] Loaded: {path.name} -- "
                f"{len(self.multi_results)} analyzed, {n_tif} TIF"
            )
        else:
            self._set_status(
                f"[Single] Loaded: {path.name} -- "
                f"{len(self.results)} analyzed, {n_nd2} ND2, {n_tif} TIF"
            )

    def _build_sample_list(
        self, path: Path, failed: set[str],
    ) -> list[tuple[str, str]]:
        """Build the sidebar sample list filtered by current mode."""
        samples: list[tuple[str, str]] = []
        seen: set[str] = set()

        if self._mode == "multi":
            for name in sorted(self.multi_results.keys()):
                samples.append((name, "ok"))
                seen.add(name)
            for name in sorted(failed):
                # Multi-droplet failures come from {name}_multi_FAILED.json
                # which load_failed normalizes to bare name.
                if name not in seen:
                    samples.append((name, "fail"))
                    seen.add(name)
            for d in sorted(path.iterdir()):
                if d.is_dir() and (d / "BF.tif").exists() and d.name not in seen:
                    samples.append((d.name, "pending"))
                    seen.add(d.name)
            return samples

        # single mode
        multi_droplet_dirs: set[Path] = {
            d for d in path.iterdir()
            if d.is_dir() and (d / "BF.tif").exists()
        }

        for name in sorted(self.results.keys()):
            samples.append((name, "ok"))
            seen.add(name)
        for name in sorted(failed):
            if name not in seen and name not in self.multi_results:
                samples.append((name, "fail"))
                seen.add(name)

        for f in self.file_info["tif"]:
            if any(f.parent == md for md in multi_droplet_dirs):
                continue
            candidates = [f.stem, f.stem.replace(".ome", "")]
            if not any(c in seen for c in candidates):
                samples.append((f.stem, "pending"))
                seen.add(f.stem)

        for f in self.file_info["nd2"]:
            stem = f.stem
            if not any(n.startswith(stem) for n in seen) and stem not in seen:
                samples.append((stem, "pending"))
                seen.add(stem)

        return samples

    # -- Tab Changed -------------------------------------------

    def _on_tab_changed(self) -> None:
        current = self.tabview.get()
        if current == "Charts":
            self.chart_viewer.refit()
        elif current == "Images":
            self.after(50, self.image_viewer._fit)

    # -- Sample Selection --------------------------------------

    def _on_sample_selected(self, name: str) -> None:
        self.selected_sample = name
        self.sidebar.highlight_sample(name)

        if self._mode == "multi":
            if name not in self.multi_results:
                self._set_status(f"No multi-droplet results for: {name}")
                return
            data = self.multi_results[name]
            self.multi_panel.update_data(name, data)
            self._show_detail_panel(multi=True)
            if self.file_info:
                img_path = (
                    self.file_info["results_dir"] / f"{name}_multi_analysis.png"
                )
                self.image_viewer.show_image(img_path)
            self.tabview.set("Detail")
            self._set_status(f"Selected: {name} (multi-droplet)")
            return

        if name not in self.results:
            self._set_status(f"No single-droplet results for: {name}")
            return
        data = self.results[name]
        self.detail_panel.update_data(name, data)
        self._show_detail_panel(multi=False)
        if self.file_info:
            img_path = self.file_info["results_dir"] / f"{name}_analysis.png"
            self.image_viewer.show_image(img_path)
        self.tabview.set("Detail")
        self._set_status(f"Selected: {name}")

    def _show_detail_panel(self, *, multi: bool) -> None:
        """Switch the Detail tab to show either single- or multi-droplet view."""
        if multi:
            self.detail_panel.pack_forget()
            self.multi_panel.pack(fill="both", expand=True)
        else:
            self.multi_panel.pack_forget()
            self.detail_panel.pack(fill="both", expand=True)

    # -- Pipeline Execution ------------------------------------

    def _run_pipeline(self) -> None:
        if self._is_running or not self.input_path:
            return
        self._set_running(True)
        self._set_status("Running pipeline... this may take a while")

        def worker() -> None:
            result = run_full_pipeline(self.input_path)
            self.after(0, lambda: self._on_run_done(result))

        threading.Thread(target=worker, daemon=True).start()

    def _run_analysis(self) -> None:
        if self._is_running or not self.input_path:
            return

        tif_dir = self.input_path / "output" / "ometif"
        if not tif_dir.exists():
            tif_dir = self.input_path
        results_dir = self.input_path / "output" / "results"

        self._set_running(True)
        self._set_status("Analyzing TIF files... please wait")

        def worker() -> None:
            result = run_analysis_only(tif_dir, results_dir)
            self.after(0, lambda: self._on_run_done(result))

        threading.Thread(target=worker, daemon=True).start()

    def _run_multi_droplet(self) -> None:
        """Run multi-droplet analysis on subdirectories with BF.tif."""
        if self._is_running or not self.input_path:
            return

        self._set_running(True)
        self._set_status("Running multi-droplet analysis...")

        input_path = self.input_path

        def worker() -> None:
            result = run_multi_droplet_analysis(input_path)
            self.after(0, lambda: self._on_run_done(result))

        threading.Thread(target=worker, daemon=True).start()

    def _set_running(self, running: bool) -> None:
        self._is_running = running
        state = "disabled" if running else "normal"
        self._run_btn.configure(state=state)
        self._analyze_btn.configure(state=state)
        self._multi_btn.configure(state=state)

    def _on_run_done(self, result: RunResult) -> None:
        self._set_running(False)
        self._set_status(result.message)
        self._load_path()

    # -- Charts & Report ---------------------------------------

    def _load_charts(self) -> None:
        if not self.file_info:
            return
        results_dir = self.file_info["results_dir"]
        if self._mode == "multi":
            charts = sorted(results_dir.glob("multi_method*_AD_vs_HC.png"))
        else:
            charts = sorted(results_dir.glob("comparison_*.png"))
        self.chart_viewer.load_charts(charts)

    def _open_report(self) -> None:
        if not self.file_info:
            self._set_status("Load a path first")
            return
        report = self.file_info["results_dir"] / "report.html"
        if report.exists():
            webbrowser.open(report.as_uri())
        else:
            self._set_status("No report found. Run the pipeline first.")

    # -- Status Bar --------------------------------------------

    def _set_status(self, text: str) -> None:
        self._status_var.set(f"  {text}")
