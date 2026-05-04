#!/usr/bin/env python3
"""FluorScope — Fluorescence Analysis GUI.

Usage:
    python run_gui.py [path_to_nd2_directory]

Example:
    python run_gui.py ./nd2
    python run_gui.py /data/experiment_01
"""

import sys
from pathlib import Path


def main() -> None:
    # Ensure project root is importable
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    try:
        import customtkinter  # noqa: F401
    except ImportError:
        print("Error: customtkinter is required for the GUI.")
        print("Install with:  pip install customtkinter Pillow")
        sys.exit(1)

    initial_path = None
    if len(sys.argv) > 1:
        p = Path(sys.argv[1]).resolve()
        if p.is_dir():
            initial_path = p
        else:
            print(f"Warning: not a directory, ignoring: {p}")

    from gui.app import FluorScopeApp

    app = FluorScopeApp(initial_path=initial_path)
    app.mainloop()


if __name__ == "__main__":
    main()
