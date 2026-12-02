"""Modern companion dashboard for Merlin and sponsor-provided host programs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def _find_project_root() -> Path:
    """Locate Merlin data both from source and a frozen executable."""
    candidates = []
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates.extend((executable_dir, executable_dir.parent))
    candidates.append(Path(__file__).resolve().parent.parent)
    for candidate in candidates:
        if (candidate / "config" / "config.json").is_file():
            return candidate
    return candidates[0]


PROJECT_ROOT = _find_project_root()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.atomic_io import atomic_write_text
from Dashboard.settings_model import ADVANCED_FIELDS, COMMON_FIELDS, SettingsModel

STATUS_PATH = PROJECT_ROOT / "Logs" / "runtime_status.json"
CONFIG_PATH = PROJECT_ROOT / "config" / "dashboard.json"
RUNTIME_CONFIG_PATH = PROJECT_ROOT / "config" / "config.json"
_bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
TUTORIAL_PATH = (
    _bundle_root / "Dashboard" / "tutorial.txt"
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent / "tutorial.txt"
)


def _python_script_command(script: Path) -> list[str]:
    """Return a real Python command, even when this module is frozen."""
    if not getattr(sys, "frozen", False):
        return [sys.executable, str(script)]

    python = shutil.which("python")
    if python:
        return [python, str(script)]

    py_launcher = shutil.which("py")
    if py_launcher:
        return [py_launcher, "-3.11", str(script)]

    raise FileNotFoundError(
        "Python was not found. Install Python 3.11 and ensure 'python' or 'py' "
        "is available from the command line."
    )


ACTIVE_MERLIN_STATES = {
    "starting",
    "ready",
    "connected",
    "listening",
    "wake_word_detected",
    "listening_for_command",
    "recording",
    "recording_complete",
    "transcribing",
    "processing",
    "busy",
    "awaiting_confirmation",
    "listening_for_confirmation",
    "recording_confirmation",
}


def _runtime_status_is_active(status: dict, now: datetime | None = None) -> bool:
    """Return whether a fresh runtime status belongs to an active Merlin."""
    try:
        updated = datetime.fromisoformat(status["updated_at"])
        current = now or datetime.now(updated.tzinfo)
        age_seconds = (current - updated).total_seconds()
    except (KeyError, TypeError, ValueError):
        return False
    return 0 <= age_seconds <= 10 and status.get("merlin_state") in ACTIVE_MERLIN_STATES


BACKGROUND = "#0f172a"
SURFACE = "#172033"
SURFACE_ALT = "#1e293b"
BORDER = "#334155"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
ACCENT = "#38bdf8"
SUCCESS = "#22c55e"
WARNING = "#f59e0b"
DANGER = "#ef4444"

PILL_IDLE_BG = "#1e293b"
PILL_IDLE_FG = "#64748b"
PILL_DONE_BG = "#14532d"
PILL_DONE_FG = "#86efac"
PILL_ACTIVE_BLUE_BG = "#0c4a6e"
PILL_ACTIVE_BLUE_FG = "#7dd3fc"
PILL_ACTIVE_GREEN_BG = "#14532d"
PILL_ACTIVE_GREEN_FG = "#86efac"
PILL_ACTIVE_WARN_BG = "#78350f"
PILL_ACTIVE_WARN_FG = "#fde68a"

PIPELINE_STAGES = (
    "1. Wake Word",
    "2. Listening",
    "3. Recording",
    "4. Recording Complete",
    "5. Processing",
)

MERLIN_STAGE_INFO = {
    "offline": ("Offline", DANGER, -1, -1, "5. Processing", None),
    "starting": ("Starting...", WARNING, -1, -1, "5. Processing", None),
    "ready": ("Ready", SUCCESS, 0, -1, "5. Processing", (PILL_ACTIVE_GREEN_BG, PILL_ACTIVE_GREEN_FG)),
    "connected": ("Ready", SUCCESS, 0, -1, "5. Processing", (PILL_ACTIVE_GREEN_BG, PILL_ACTIVE_GREEN_FG)),
    "listening": ("Listening", SUCCESS, 0, -1, "5. Processing", (PILL_ACTIVE_GREEN_BG, PILL_ACTIVE_GREEN_FG)),
    "wake_word_detected": ("Wake Word Detected", ACCENT, 1, 0, "5. Processing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "listening_for_command": ("Listening For Command", ACCENT, 1, 0, "5. Processing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "recording": ("Recording...", WARNING, 2, 1, "5. Processing", (PILL_ACTIVE_WARN_BG, PILL_ACTIVE_WARN_FG)),
    "recording_complete": ("Recording Complete", ACCENT, 3, 2, "5. Processing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "transcribing": ("Transcribing...", ACCENT, 4, 3, "5. Transcribing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "processing": ("Processing...", ACCENT, 4, 3, "5. Processing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "busy": ("Processing...", ACCENT, 4, 3, "5. Processing", (PILL_ACTIVE_BLUE_BG, PILL_ACTIVE_BLUE_FG)),
    "awaiting_confirmation": ("Awaiting Confirmation", WARNING, 4, 3, "5. Confirming", (PILL_ACTIVE_WARN_BG, PILL_ACTIVE_WARN_FG)),
    "listening_for_confirmation": ("Listening For Confirm", WARNING, 1, 0, "5. Confirming", (PILL_ACTIVE_WARN_BG, PILL_ACTIVE_WARN_FG)),
    "recording_confirmation": ("Recording Confirm...", WARNING, 2, 1, "5. Confirming", (PILL_ACTIVE_WARN_BG, PILL_ACTIVE_WARN_FG)),
}

OUTCOME_COLORS = {
    "verified": SUCCESS,
    "undone": WARNING,
    "awaiting_confirmation": WARNING,
    "low_confidence": DANGER,
    "cancelled": DANGER,
    "blocked": DANGER,
    "failed": DANGER,
    "rejected": DANGER,
    "skipped": MUTED,
    "no_speech": MUTED,
    "ignored_noise": MUTED,
}


class MerlinDashboard:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Merlin Control Center")
        self.root.geometry("1180x760")
        self.root.minsize(940, 620)
        self.root.configure(bg=BACKGROUND)
        self.config = self._load_config()
        self.processes: dict[str, subprocess.Popen] = {}
        self._last_changes = None
        self._current_changes = []

        self.merlin_state = tk.StringVar(value="Offline")
        self.server_state = tk.StringVar(value="Disconnected")
        self.model_state = tk.StringVar(value="—")
        self.last_command = tk.StringVar(value="No command received")
        self.last_transcription = tk.StringVar(value="—")
        self.last_change = tk.StringVar(value="No change implemented yet")
        self.message = tk.StringVar(value="Start Merlin to begin.")
        self.path_summary = tk.StringVar()
        self.endpoint_state = tk.StringVar(value="127.0.0.1:10013")
        self.outcome_state = tk.StringVar(value="—")
        self.history_filter = tk.StringVar(value="All")
        self.stage_pills: list[tk.Label] = []
        self.settings_model = SettingsModel(RUNTIME_CONFIG_PATH)
        self.setting_vars: dict[str, tk.Variable] = {}

        self._configure_styles()
        self._build_ui()
        self._refresh_path_summary()
        self._poll_status()

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Dark.TFrame",
            background=BACKGROUND,
        )
        style.configure(
            "Surface.TFrame",
            background=SURFACE,
            relief="flat",
        )
        style.configure(
            "Title.TLabel",
            background=BACKGROUND,
            foreground=TEXT,
            font=("Segoe UI Semibold", 24),
        )
        style.configure(
            "Subtitle.TLabel",
            background=BACKGROUND,
            foreground=MUTED,
            font=("Segoe UI", 10),
        )
        style.configure(
            "CardTitle.TLabel",
            background=SURFACE,
            foreground=MUTED,
            font=("Segoe UI Semibold", 9),
        )
        style.configure(
            "CardValue.TLabel",
            background=SURFACE,
            foreground=TEXT,
            font=("Segoe UI Semibold", 16),
        )
        style.configure(
            "SurfaceText.TLabel",
            background=SURFACE,
            foreground=TEXT,
            font=("Segoe UI", 10),
        )
        style.configure(
            "MutedSurface.TLabel",
            background=SURFACE,
            foreground=MUTED,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#082f49",
            borderwidth=0,
            padding=(18, 10),
            font=("Segoe UI Semibold", 10),
        )
        style.map("Primary.TButton", background=[("active", "#7dd3fc")])
        style.configure(
            "Secondary.TButton",
            background=SURFACE_ALT,
            foreground=TEXT,
            bordercolor=BORDER,
            padding=(16, 10),
            font=("Segoe UI Semibold", 10),
        )
        style.map("Secondary.TButton", background=[("active", BORDER)])
        style.configure(
            "Changes.Treeview",
            background=SURFACE,
            fieldbackground=SURFACE,
            foreground=TEXT,
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Changes.Treeview.Heading",
            background=SURFACE_ALT,
            foreground=MUTED,
            borderwidth=0,
            padding=(8, 8),
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "Changes.Treeview",
            background=[("selected", "#075985")],
            foreground=[("selected", TEXT)],
        )

    def _build_ui(self):
        shell = ttk.Frame(self.root, style="Dark.TFrame", padding=16)
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(0, weight=1)
        notebook = ttk.Notebook(shell)
        notebook.grid(row=0, column=0, sticky="nsew")
        status_tab = ttk.Frame(notebook, style="Dark.TFrame", padding=18)
        settings_tab = ttk.Frame(notebook, style="Dark.TFrame", padding=18)
        guide_tab = ttk.Frame(notebook, style="Dark.TFrame", padding=18)
        notebook.add(status_tab, text="Status & History")
        notebook.add(settings_tab, text="Settings")
        notebook.add(guide_tab, text="Tutorial")

        outer = status_tab
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)

        header = ttk.Frame(outer, style="Dark.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Merlin Control Center", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            header,
            text="Live status and verified command outcomes",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        ttk.Button(
            header,
            text="Open Logs",
            command=self._open_logs,
            style="Secondary.TButton",
        ).grid(row=0, column=1, rowspan=2, padx=(8, 0))

        cards = ttk.Frame(outer, style="Dark.TFrame")
        cards.grid(row=1, column=0, sticky="ew", pady=(22, 16))
        for column in range(3):
            cards.columnconfigure(column, weight=1, uniform="cards")
        self.merlin_indicator = self._status_card(
            cards, 0, "MERLIN", self.merlin_state
        )
        self.server_indicator = self._status_card(
            cards, 1, "SIMULATOR SERVER", self.server_state
        )
        self.model_indicator = self._status_card(
            cards, 2, "ACTIVE MODEL", self.model_state, indicator=False
        )

        actions = ttk.Frame(outer, style="Dark.TFrame")
        actions.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        ttk.Button(
            actions,
            text="Start Merlin",
            command=self._start_merlin,
            style="Primary.TButton",
        ).pack(side="left")
        ttk.Button(
            actions,
            text="Launch DemoHost",
            command=lambda: self._launch_external("demo_host_path", "DemoHost"),
            style="Secondary.TButton",
        ).pack(side="left", padx=(10, 0))
        ttk.Button(
            actions,
            text="Launch IOS",
            command=lambda: self._launch_external("ios_path", "IOS"),
            style="Secondary.TButton",
        ).pack(side="left", padx=(10, 0))
        ttk.Button(
            actions,
            text="Configure Paths",
            command=self._configure_paths,
            style="Secondary.TButton",
        ).pack(side="right")

        command_panel = ttk.Frame(outer, style="Surface.TFrame", padding=18)
        command_panel.grid(row=3, column=0, sticky="ew", pady=(0, 16))
        command_panel.columnconfigure(1, weight=1)
        command_panel.columnconfigure(3, weight=1)
        ttk.Label(
            command_panel, text="VOICE PIPELINE & LATEST RESULT", style="CardTitle.TLabel"
        ).grid(row=0, column=0, columnspan=4, sticky="w")

        stage_strip = ttk.Frame(command_panel, style="Surface.TFrame")
        stage_strip.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(10, 12))
        self.stage_pills = []
        for idx, label in enumerate(PIPELINE_STAGES):
            stage_strip.columnconfigure(idx, weight=1, uniform="stages")
            pill = tk.Label(
                stage_strip,
                text=label,
                bg=PILL_IDLE_BG,
                fg=PILL_IDLE_FG,
                padx=10,
                pady=6,
                font=("Segoe UI Semibold", 9),
                anchor="center",
            )
            pill.grid(
                row=0,
                column=idx,
                sticky="ew",
                padx=(0 if idx == 0 else 4, 0 if idx == len(PIPELINE_STAGES) - 1 else 4),
            )
            self.stage_pills.append(pill)

        ttk.Label(command_panel, text="Live Status", style="MutedSurface.TLabel").grid(
            row=2, column=0, sticky="nw", pady=(2, 0)
        )
        self.live_status_label = tk.Label(
            command_panel,
            textvariable=self.message,
            bg=SURFACE,
            fg=TEXT,
            font=("Segoe UI Semibold", 10),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.live_status_label.grid(
            row=2, column=1, columnspan=3, sticky="w", padx=(16, 0), pady=(2, 0)
        )

        ttk.Label(
            command_panel, text="Change Implemented", style="MutedSurface.TLabel"
        ).grid(row=3, column=0, sticky="nw", pady=(8, 0))
        self.change_value_label = tk.Label(
            command_panel,
            textvariable=self.last_change,
            bg=SURFACE,
            fg=TEXT,
            font=("Segoe UI Semibold", 10),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.change_value_label.grid(
            row=3, column=1, columnspan=3, sticky="w", padx=(16, 0), pady=(8, 0)
        )

        ttk.Label(command_panel, text="Command", style="MutedSurface.TLabel").grid(
            row=4, column=0, sticky="nw", pady=(8, 0)
        )
        ttk.Label(
            command_panel,
            textvariable=self.last_command,
            style="SurfaceText.TLabel",
        ).grid(row=4, column=1, sticky="w", padx=(16, 20), pady=(8, 0))
        ttk.Label(command_panel, text="Outcome", style="MutedSurface.TLabel").grid(
            row=4, column=2, sticky="nw", pady=(8, 0)
        )
        self.outcome_value_label = tk.Label(
            command_panel,
            textvariable=self.outcome_state,
            bg=SURFACE,
            fg=TEXT,
            font=("Segoe UI Semibold", 10),
            anchor="w",
        )
        self.outcome_value_label.grid(
            row=4, column=3, sticky="w", padx=(16, 0), pady=(8, 0)
        )

        ttk.Label(
            command_panel, text="Transcription", style="MutedSurface.TLabel"
        ).grid(row=5, column=0, sticky="nw", pady=(8, 0))
        ttk.Label(
            command_panel,
            textvariable=self.last_transcription,
            style="SurfaceText.TLabel",
            wraplength=420,
        ).grid(row=5, column=1, sticky="w", padx=(16, 20), pady=(8, 0))
        ttk.Label(command_panel, text="Endpoint", style="MutedSurface.TLabel").grid(
            row=5, column=2, sticky="nw", pady=(8, 0)
        )
        ttk.Label(
            command_panel, textvariable=self.endpoint_state, style="SurfaceText.TLabel"
        ).grid(row=5, column=3, sticky="w", padx=(16, 0), pady=(8, 0))

        changes_panel = ttk.Frame(outer, style="Surface.TFrame", padding=18)
        changes_panel.grid(row=4, column=0, sticky="nsew")
        changes_panel.columnconfigure(0, weight=1)
        changes_panel.rowconfigure(1, weight=1)
        ttk.Label(
            changes_panel,
            text="COMMAND OUTCOME HISTORY",
            style="CardTitle.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))
        filter_box = ttk.Combobox(
            changes_panel,
            textvariable=self.history_filter,
            values=("All", "Verified", "Skipped", "Failed", "Undone"),
            state="readonly",
            width=14,
        )
        filter_box.grid(row=0, column=0, sticky="e", pady=(0, 10))
        filter_box.bind("<<ComboboxSelected>>", lambda _event: self._render_changes())

        columns = ("time", "display_name", "source", "variable", "value", "indices", "status")
        self.changes = ttk.Treeview(
            changes_panel,
            columns=columns,
            show="headings",
            style="Changes.Treeview",
            selectmode="browse",
        )
        headings = {
            "time": "Time",
            "display_name": "Change",
            "source": "Source",
            "variable": "Host Variable",
            "value": "Value",
            "indices": "Index",
            "status": "Outcome",
        }
        widths = {
            "time": 100,
            "display_name": 230,
            "source": 150,
            "variable": 260,
            "value": 150,
            "indices": 80,
            "status": 110,
        }
        for column in columns:
            self.changes.heading(column, text=headings[column])
            self.changes.column(
                column,
                width=widths[column],
                minwidth=80,
                stretch=column in {"display_name", "variable", "source"},
            )
        scrollbar = ttk.Scrollbar(
            changes_panel, orient="vertical", command=self.changes.yview
        )
        self.changes.configure(yscrollcommand=scrollbar.set)
        self.changes.grid(row=1, column=0, sticky="nsew")
        scrollbar.grid(row=1, column=1, sticky="ns")

        footer = ttk.Frame(outer, style="Dark.TFrame")
        footer.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(
            footer, textvariable=self.message, style="Subtitle.TLabel"
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            footer, textvariable=self.path_summary, style="Subtitle.TLabel"
        ).grid(row=0, column=1, sticky="e")
        self._build_settings_tab(settings_tab)
        self._build_guide_tab(guide_tab)

    def _build_settings_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=1)
        common = ttk.LabelFrame(parent, text="Common settings", padding=14)
        advanced = ttk.LabelFrame(parent, text="Advanced settings", padding=14)
        common.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        advanced.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        values = self.settings_model.values()
        for frame, fields in ((common, COMMON_FIELDS), (advanced, ADVANCED_FIELDS)):
            frame.columnconfigure(1, weight=1)
            for row, (dotted, label, kind, choices) in enumerate(fields):
                ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
                value = values[dotted]
                if kind == "bool":
                    variable = tk.BooleanVar(value=bool(value))
                    widget = ttk.Checkbutton(frame, variable=variable)
                else:
                    variable = tk.StringVar(value=str(value))
                    widget = (
                        ttk.Combobox(frame, textvariable=variable, values=choices, state="readonly")
                        if kind == "choice"
                        else ttk.Entry(frame, textvariable=variable)
                    )
                self.setting_vars[dotted] = variable
                widget.grid(row=row, column=1, sticky="ew", padx=(12, 0), pady=5)

        ranges = ttk.LabelFrame(parent, text="Advanced variable ranges (JSON)", padding=12)
        ranges.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
        parent.rowconfigure(1, weight=1)
        self.variable_ranges = tk.Text(
            ranges, height=9, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=("Consolas", 10),
        )
        self.variable_ranges.pack(fill="both", expand=True)
        self.variable_ranges.insert(
            "1.0", json.dumps(self.settings_model.data.get("variable_range", {}), indent=2)
        )
        button_row = ttk.Frame(parent, style="Dark.TFrame")
        button_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Label(
            button_row,
            text="Settings are validated and saved atomically. Restart Merlin to apply them.",
            style="Subtitle.TLabel",
        ).pack(side="left")
        ttk.Button(
            button_row, text="Save Settings", command=self._save_runtime_settings,
            style="Primary.TButton",
        ).pack(side="right")

    def _save_runtime_settings(self):
        try:
            values = {key: variable.get() for key, variable in self.setting_vars.items()}
            ranges = self.variable_ranges.get("1.0", "end").strip()
            self.settings_model.save(values, ranges)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return
        self.message.set("Settings saved. Restart Merlin to apply changes.")
        messagebox.showinfo("Settings saved", "Restart Merlin to apply the new settings.")

    def _build_guide_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        actions = ttk.Frame(parent, style="Dark.TFrame")
        actions.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Button(
            actions, text="Open Logs", command=self._open_logs, style="Secondary.TButton"
        ).pack(side="left")
        ttk.Button(
            actions, text="Run Command Generator", command=self._start_command_generator,
            style="Secondary.TButton",
        ).pack(side="left", padx=(8, 0))
        guide = tk.Text(
            parent, wrap="word", bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            relief="flat", padx=18, pady=18, font=("Segoe UI", 10),
        )
        guide.grid(row=1, column=0, sticky="nsew")
        try:
            guide.insert("1.0", TUTORIAL_PATH.read_text(encoding="utf-8"))
        except OSError as exc:
            guide.insert("1.0", f"Tutorial unavailable: {exc}")
        guide.configure(state="disabled")

    def _start_command_generator(self):
        try:
            creation_flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            subprocess.Popen(
                _python_script_command(PROJECT_ROOT / "Tools" / "command_generator.py"),
                cwd=PROJECT_ROOT,
                creationflags=creation_flags,
            )
        except (OSError, FileNotFoundError) as exc:
            messagebox.showerror("Unable to start command generator", str(exc))

    def _status_card(self, parent, column, title, variable, indicator=True):
        card = ttk.Frame(parent, style="Surface.TFrame", padding=18)
        card.grid(
            row=0,
            column=column,
            sticky="ew",
            padx=(0 if column == 0 else 6, 0 if column == 2 else 6),
        )
        card.columnconfigure(1, weight=1)
        dot = tk.Label(
            card,
            text="●" if indicator else "◆",
            fg=MUTED,
            bg=SURFACE,
            font=("Segoe UI", 14),
        )
        dot.grid(row=0, column=0, rowspan=2, padx=(0, 12))
        ttk.Label(card, text=title, style="CardTitle.TLabel").grid(
            row=0, column=1, sticky="w"
        )
        ttk.Label(card, textvariable=variable, style="CardValue.TLabel").grid(
            row=1, column=1, sticky="w", pady=(3, 0)
        )
        return dot

    def _load_config(self):
        defaults = {"demo_host_path": "", "ios_path": ""}
        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as file:
                loaded = json.load(file)
            defaults.update(
                {key: value for key, value in loaded.items() if key in defaults}
            )
        except (OSError, json.JSONDecodeError):
            pass
        return defaults

    def _save_config(self):
        atomic_write_text(
            CONFIG_PATH,
            json.dumps(self.config, indent=2) + "\n",
        )
        self._refresh_path_summary()

    def _resolve_path(self, configured_path):
        path = Path(configured_path)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()

    def _start_merlin(self):
        existing = self.processes.get("merlin")
        if existing and existing.poll() is None:
            messagebox.showinfo("Merlin", "Merlin is already running.")
            return
        try:
            status = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            status = {}
        if _runtime_status_is_active(status):
            self.message.set("Merlin is already running.")
            messagebox.showinfo(
                "Merlin",
                "An active Merlin session is already running. "
                "Use that session instead of starting another one.",
            )
            return
        try:
            creation_flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            self.processes["merlin"] = subprocess.Popen(
                _python_script_command(PROJECT_ROOT / "Pipeline" / "main.py"),
                cwd=PROJECT_ROOT,
                creationflags=creation_flags,
            )
            self.message.set("Merlin is starting in a separate console.")
        except (OSError, FileNotFoundError) as exc:
            messagebox.showerror("Unable to start Merlin", str(exc))

    def _launch_external(self, config_key, display_name):
        path = self._resolve_path(self.config.get(config_key, ""))
        if not path.is_file():
            selected = filedialog.askopenfilename(
                title=f"Select {display_name} executable",
                filetypes=[("Windows applications", "*.exe"), ("All files", "*.*")],
            )
            if not selected:
                return
            path = Path(selected)
            self.config[config_key] = str(path)
            self._save_config()

        existing = self.processes.get(config_key)
        if existing and existing.poll() is None:
            messagebox.showinfo(display_name, f"{display_name} is already running.")
            return
        try:
            self.processes[config_key] = subprocess.Popen(
                [str(path)],
                cwd=path.parent,
            )
            self.message.set(f"{display_name} launched.")
        except OSError as exc:
            messagebox.showerror(f"Unable to launch {display_name}", str(exc))

    def _configure_paths(self):
        for config_key, display_name in (
            ("demo_host_path", "DemoHost"),
            ("ios_path", "IOS"),
        ):
            selected = filedialog.askopenfilename(
                title=f"Select {display_name} executable",
                initialdir=str(self._resolve_path(self.config.get(config_key, "")).parent),
                filetypes=[("Windows applications", "*.exe"), ("All files", "*.*")],
            )
            if selected:
                self.config[config_key] = selected
        self._save_config()

    def _open_logs(self):
        log_directory = PROJECT_ROOT / "Logs"
        log_directory.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(log_directory)
        except OSError as exc:
            messagebox.showerror("Unable to open logs", str(exc))

    def _refresh_path_summary(self):
        demo_ready = self._resolve_path(self.config.get("demo_host_path", "")).is_file()
        ios_ready = self._resolve_path(self.config.get("ios_path", "")).is_file()
        self.path_summary.set(
            f"DemoHost {'✓' if demo_ready else 'not set'}   "
            f"IOS {'✓' if ios_ready else 'not set'}"
        )

    def _poll_status(self):
        try:
            with STATUS_PATH.open("r", encoding="utf-8") as file:
                status = json.load(file)
            updated = datetime.fromisoformat(status["updated_at"])
            age = (datetime.now(updated.tzinfo) - updated).total_seconds()
            if age > 8:
                status["merlin_state"] = "offline"
                status["server_state"] = "unknown"
                status["message"] = "Merlin status is stale."
            self._render_status(status)
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            self._render_status(
                {
                    "merlin_state": "offline",
                    "server_state": "disconnected",
                    "active_model": "—",
                    "last_transcription": "",
                    "last_command": "",
                    "message": "Waiting for Merlin status.",
                    "requested_changes": [],
                }
            )
        self.root.after(200, self._poll_status)

    def _update_stage_pills(self, merlin_state: str) -> tuple[str, str]:
        info = MERLIN_STAGE_INFO.get(
            merlin_state,
            (
                merlin_state.replace("_", " ").title(),
                ACCENT if merlin_state in ACTIVE_MERLIN_STATES else DANGER,
                -1,
                -1,
                "5. Processing",
                None,
            ),
        )
        label, dot_color, active_idx, done_through, fifth_label, active_palette = info
        for idx, pill in enumerate(self.stage_pills):
            base_text = fifth_label if idx == 4 else PIPELINE_STAGES[idx]
            if idx == active_idx and active_palette is not None:
                bg, fg = active_palette
                pill.configure(text=f"● {base_text}", bg=bg, fg=fg)
            elif idx <= done_through:
                pill.configure(text=f"✓ {base_text}", bg=PILL_DONE_BG, fg=PILL_DONE_FG)
            else:
                pill.configure(text=base_text, bg=PILL_IDLE_BG, fg=PILL_IDLE_FG)
        return label, dot_color

    def _format_last_change(self, status: dict) -> str:
        explicit = str(status.get("last_change") or "").strip()
        if explicit:
            return explicit
        changes = status.get("requested_changes") or []
        outcome = str(status.get("last_outcome") or "").casefold()
        if changes and outcome in {"verified", "undone", "skipped", "failed"}:
            latest = changes[0]
            dims = latest.get("dimensions") or []
            var = latest.get("variable", "")
            target = f"{var}[{','.join(str(i) for i in dims)}]" if dims else var
            name = latest.get("display_name") or var
            value = latest.get("value", "")
            if outcome == "verified":
                return f"{name} ({target}) = {value}"
            if outcome == "undone":
                return f"Undone: {name} restored to {value}"
            if outcome == "skipped":
                return f"None — {name} ({target}) already {value}"
            if outcome == "failed":
                return f"None — Failed to set {name} ({target}) = {value}"
        if outcome:
            return "None"
        return "No change implemented yet"

    def _render_status(self, status):
        merlin = str(status.get("merlin_state", "offline"))
        server = str(status.get("server_state", "disconnected"))
        merlin_label, merlin_color = self._update_stage_pills(merlin)
        self.merlin_state.set(merlin_label)
        self.server_state.set(server.replace("_", " ").title())
        self.model_state.set(str(status.get("active_model", "—")).title())
        self.last_transcription.set(status.get("last_transcription") or "—")
        self.last_command.set(status.get("last_command") or "No command received")
        raw_outcome = str(status.get("last_outcome") or "")
        self.outcome_state.set(
            raw_outcome.replace("_", " ").title() if raw_outcome else "—"
        )
        self.last_change.set(self._format_last_change(status))
        self.endpoint_state.set(str(status.get("server_endpoint") or "—"))
        self.message.set(status.get("message") or "")

        outcome_color = OUTCOME_COLORS.get(raw_outcome.casefold(), TEXT)
        self.outcome_value_label.configure(fg=outcome_color)
        self.change_value_label.configure(fg=outcome_color)
        self.live_status_label.configure(fg=merlin_color if merlin != "listening" else TEXT)

        self.merlin_indicator.configure(fg=merlin_color)
        server_colors = {
            "connected": SUCCESS,
            "reconnecting": WARNING,
            "disconnected": DANGER,
            "unknown": MUTED,
        }
        self.server_indicator.configure(fg=server_colors.get(server, MUTED))
        self.model_indicator.configure(fg=ACCENT)

        changes = status.get("requested_changes", [])
        fingerprint = json.dumps(changes, sort_keys=True, default=str)
        if fingerprint == self._last_changes:
            return
        self._last_changes = fingerprint
        self._current_changes = changes
        self._render_changes()

    def _render_changes(self):
        self.changes.delete(*self.changes.get_children())
        selected = self.history_filter.get().casefold()
        for change in self._current_changes:
            outcome = str(change.get("outcome") or change.get("status") or "")
            if selected != "all" and outcome.casefold() != selected:
                continue
            timestamp = str(change.get("time", ""))
            self.changes.insert(
                "",
                "end",
                iid=change.get("id") or None,
                values=(
                    timestamp,
                    change.get("display_name", ""),
                    change.get("command_source", ""),
                    change.get("variable", ""),
                    change.get("value", ""),
                    ",".join(str(item) for item in change.get("dimensions", [])) or "—",
                    outcome.replace("_", " ").title(),
                ),
            )


def main():
    root = tk.Tk()
    MerlinDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
