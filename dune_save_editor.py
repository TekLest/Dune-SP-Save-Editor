import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from save_format import SaveFormatError, decode_game_database, encode_game_database
from save_data import (
    SaveDataError,
    add_inventory_item,
    friendly_item_name,
    get_item_durability,
    list_editable_inventories,
    list_owned_base_structures,
    list_owned_vehicles,
    remove_inventory_item,
    set_building_unlock,
    set_faction_reputation,
    set_structure_health,
    update_item_durability,
)


DEFAULT_SAVE_ROOT = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    / "DuneSandbox"
    / "Saved"
    / "Cloud"
    / "PlayerClientStorage"
    / "FLS_retail"
)


class SaveEditor:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Dune: Awakening Save Editor")
        self.root.geometry("1280x820")
        self.root.minsize(980, 620)

        self.save_dir: Path | None = None
        self.database_path: Path | None = None
        self.connection: sqlite3.Connection | None = None
        self.original_blob: bytes | None = None
        self.original_hash: str | None = None
        self.player_state_id: int | None = None
        self.player_controller_id: int | None = None
        self.dirty = False
        self.item_rows: list[tuple[str, tuple]] = []
        self.item_categories: dict[str, str] = {}
        self.item_inventory_ids: dict[str, int] = {}
        self.editable_inventories: dict[int, tuple] = {}
        self.inventory_filter_categories: dict[str, str | None] = {
            "All categories": None,
            "Character": "Character",
            "Base": "Base",
            "Vehicle": "Vehicle",
        }

        self._configure_theme()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_theme(self) -> None:
        self.colors = {
            "background": "#101416",
            "surface": "#181E20",
            "surface_raised": "#222A2D",
            "border": "#303B3E",
            "text": "#E8E6DF",
            "muted": "#9CA7A5",
            "accent": "#D99A52",
            "accent_hover": "#E8AA62",
            "accent_pressed": "#B97A35",
            "accent_wash": "#49351F",
            "danger": "#B85F55",
            "danger_hover": "#CE7166",
            "selection": "#354247",
        }
        self.root.configure(background=self.colors["background"])
        self.root.option_add("*TCombobox*Listbox.background", self.colors["surface_raised"])
        self.root.option_add("*TCombobox*Listbox.foreground", self.colors["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", self.colors["accent_wash"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", self.colors["text"])

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        background = self.colors["background"]
        surface = self.colors["surface"]
        raised = self.colors["surface_raised"]
        border = self.colors["border"]
        text = self.colors["text"]
        muted = self.colors["muted"]
        accent = self.colors["accent"]

        style.configure(
            ".",
            background=background,
            foreground=text,
            font=("Segoe UI", 10),
            borderwidth=0,
            focuscolor=accent,
        )
        style.configure("TFrame", background=background)
        style.configure("Topbar.TFrame", background=surface)
        style.configure("Panel.TFrame", background=surface, borderwidth=1, relief="solid")
        style.configure("TLabel", background=background, foreground=text)
        style.configure("Topbar.TLabel", background=surface, foreground=text)
        style.configure("Muted.TLabel", background=background, foreground=muted)
        style.configure("Panel.TLabel", background=surface, foreground=text)
        style.configure(
            "Brand.TLabel",
            background=surface,
            foreground=accent,
            font=("Segoe UI", 9, "bold"),
        )
        style.configure(
            "Title.TLabel",
            background=surface,
            foreground=text,
            font=("Segoe UI", 17, "bold"),
        )
        style.configure(
            "Context.TLabel",
            background=surface,
            foreground=text,
            font=("Segoe UI", 11, "bold"),
        )
        style.configure("Path.TLabel", background=surface, foreground=muted, font=("Segoe UI", 9))
        style.configure("Status.TLabel", background=raised, foreground=muted, padding=(14, 8))

        style.configure(
            "TButton",
            background=raised,
            foreground=text,
            padding=(12, 8),
            borderwidth=0,
            relief="flat",
            focusthickness=0,
        )
        style.map(
            "TButton",
            background=[
                ("disabled", surface),
                ("pressed", border),
                ("active", border),
            ],
            foreground=[("disabled", muted), ("active", text)],
        )
        style.configure(
            "Primary.TButton",
            background=accent,
            foreground="#17130E",
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[
                ("disabled", border),
                ("pressed", self.colors["accent_pressed"]),
                ("active", self.colors["accent_hover"]),
            ],
            foreground=[("disabled", muted), ("!disabled", "#17130E")],
        )
        style.configure("Danger.TButton", background=raised, foreground=self.colors["danger"])
        style.map(
            "Danger.TButton",
            background=[("pressed", border), ("active", "#3A2828")],
            foreground=[("active", self.colors["danger_hover"])],
        )

        style.configure(
            "TEntry",
            fieldbackground=raised,
            foreground=text,
            insertcolor=text,
            padding=(9, 7),
            borderwidth=1,
            relief="flat",
        )
        style.map(
            "TEntry",
            bordercolor=[("focus", accent), ("!focus", border)],
            lightcolor=[("focus", accent), ("!focus", raised)],
            darkcolor=[("focus", accent), ("!focus", raised)],
        )
        style.configure(
            "TCombobox",
            fieldbackground=raised,
            background=raised,
            foreground=text,
            arrowcolor=muted,
            padding=(8, 6),
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", raised), ("!disabled", raised)],
            foreground=[("readonly", text), ("!disabled", text)],
            selectbackground=[("readonly", raised)],
            selectforeground=[("readonly", text)],
        )
        style.configure(
            "TSpinbox",
            fieldbackground=raised,
            foreground=text,
            arrowcolor=muted,
            padding=(8, 6),
            borderwidth=0,
            relief="flat",
        )
        style.configure("TLabelFrame", background=background, bordercolor=border, relief="flat")
        style.configure(
            "TLabelframe.Label",
            background=background,
            foreground=muted,
            font=("Segoe UI", 9, "bold"),
        )
        style.configure("TSeparator", background=border)

        style.configure("TNotebook", background=background, borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure(
            "TNotebook.Tab",
            background=surface,
            foreground=muted,
            padding=(17, 10),
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", self.colors["accent_wash"]), ("active", raised)],
            foreground=[("selected", accent), ("active", text)],
            expand=[("selected", (0, 0, 0, 0))],
        )

        style.configure(
            "Treeview",
            background=surface,
            fieldbackground=surface,
            foreground=text,
            rowheight=29,
            borderwidth=0,
            relief="flat",
            font=("Segoe UI", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", self.colors["selection"])],
            foreground=[("selected", text)],
        )
        style.configure(
            "Treeview.Heading",
            background=raised,
            foreground=muted,
            padding=(9, 8),
            borderwidth=0,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview.Heading",
            background=[("active", border)],
            foreground=[("active", text)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=raised,
            troughcolor=surface,
            borderwidth=0,
            arrowsize=12,
        )
        style.configure(
            "Horizontal.TScrollbar",
            background=raised,
            troughcolor=surface,
            borderwidth=0,
            arrowsize=12,
        )

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, style="Topbar.TFrame", padding=(20, 14))
        header.pack(fill="x")
        identity = ttk.Frame(header, style="Topbar.TFrame")
        identity.pack(side="left", fill="y")
        ttk.Label(identity, text="DUNE  /  SOLO SAVE TOOLKIT", style="Brand.TLabel").pack(
            anchor="w"
        )
        ttk.Label(identity, text="Save editor", style="Title.TLabel").pack(anchor="w", pady=(2, 0))

        actions = ttk.Frame(header, style="Topbar.TFrame")
        actions.pack(side="right")
        ttk.Button(
            actions, text="Open save folder", style="TButton", command=self.open_folder
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions, text="Restore backup", style="TButton", command=self.restore_backup
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions, text="Discard edits", style="Danger.TButton", command=self.discard_edits
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions, text="Save changes", style="TButton", command=self.save_changes
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions, text="Save as copy", style="Primary.TButton", command=self.save_as_copy
        ).pack(side="left")

        context = ttk.Frame(self.root, style="Panel.TFrame", padding=(16, 10))
        context.pack(fill="x", padx=20, pady=(14, 8))
        self.character_label = ttk.Label(
            context, text="No save loaded", style="Context.TLabel"
        )
        self.character_label.pack(anchor="w")
        self.path_label = ttk.Label(context, text="", style="Path.TLabel")
        self.path_label.pack(anchor="w", pady=(3, 0))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(8, 14))

        inventory_tab = ttk.Frame(self.notebook, padding=(12, 12))
        self.notebook.add(inventory_tab, text="INVENTORY")
        ttk.Label(
            inventory_tab,
            text="Search and manage character gear, base storage, and recognized vehicle cargo.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        filter_row = ttk.Frame(inventory_tab)
        filter_row.pack(fill="x", pady=(0, 6))
        ttk.Label(filter_row, text="Search").pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_row, textvariable=self.search_var, width=42)
        search_entry.pack(side="left", padx=(8, 18))
        ttk.Label(filter_row, text="Category").pack(side="left")
        self.inventory_filter_var = tk.StringVar(value="All categories")
        self.inventory_filter = ttk.Combobox(
            filter_row,
            textvariable=self.inventory_filter_var,
            state="readonly",
            width=18,
            values=tuple(self.inventory_filter_categories),
        )
        self.inventory_filter.pack(side="left", padx=(8, 0))
        self.search_var.trace_add("write", self._filter_items)
        self.inventory_filter.bind("<<ComboboxSelected>>", self._filter_items)

        item_actions = ttk.Frame(inventory_tab, style="Panel.TFrame", padding=(8, 7))
        item_actions.pack(fill="x", pady=(2, 8))
        ttk.Button(
            item_actions,
            text="Edit quantity",
            style="TButton",
            command=self.edit_quantity,
        ).pack(side="left", padx=(0, 7))
        ttk.Button(
            item_actions,
            text="Edit durability",
            style="TButton",
            command=self.edit_durability,
        ).pack(side="left", padx=(0, 7))
        ttk.Separator(item_actions, orient="vertical").pack(
            side="left", fill="y", padx=5, pady=4
        )
        ttk.Button(
            item_actions,
            text="Add item",
            style="Primary.TButton",
            command=self.add_item,
        ).pack(side="left", padx=(5, 7))
        ttk.Button(
            item_actions,
            text="Remove item",
            style="Danger.TButton",
            command=self.remove_item,
        ).pack(side="left")

        columns = (
            "item_id",
            "inventory",
            "type",
            "name",
            "template_id",
            "quantity",
            "durability",
            "quality",
            "slot",
        )
        self.items = ttk.Treeview(
            inventory_tab, columns=columns, show="headings", selectmode="browse"
        )
        headings = {
            "item_id": ("Item ID", 80),
            "inventory": ("Inventory / owner", 220),
            "type": ("Type", 55),
            "name": ("Readable name", 230),
            "template_id": ("Template ID", 280),
            "quantity": ("Quantity", 80),
            "durability": ("Current / max", 120),
            "quality": ("Quality", 60),
            "slot": ("Slot", 45),
        }
        for column, (title, width) in headings.items():
            self.items.heading(column, text=title)
            self.items.column(column, width=width, minwidth=45, anchor="w")

        y_scroll = ttk.Scrollbar(inventory_tab, orient="vertical", command=self.items.yview)
        x_scroll = ttk.Scrollbar(inventory_tab, orient="horizontal", command=self.items.xview)
        self.items.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.items.pack(fill="both", expand=True, side="left")
        y_scroll.pack(fill="y", side="right")
        x_scroll.pack(fill="x", side="bottom")

        progression_tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(progression_tab, text="CHARACTER")
        ttk.Label(
            progression_tab,
            text="Edit faction reputation and building unlock records. Story-node data is not edited.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        panels = ttk.Frame(progression_tab)
        panels.pack(fill="both", expand=True)
        reputation_panel = ttk.LabelFrame(panels, text="Faction reputation", padding=8)
        reputation_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        reputation_columns = ("faction_id", "faction", "reputation")
        self.reputations = ttk.Treeview(
            reputation_panel, columns=reputation_columns, show="headings", selectmode="browse"
        )
        for column, title, width in (
            ("faction_id", "ID", 50),
            ("faction", "Faction", 180),
            ("reputation", "Reputation", 100),
        ):
            self.reputations.heading(column, text=title)
            self.reputations.column(column, width=width, minwidth=50, anchor="w")
        self.reputations.pack(fill="both", expand=True)
        ttk.Button(
            reputation_panel,
            text="Edit selected reputation",
            style="TButton",
            command=self.edit_reputation,
        ).pack(anchor="w", pady=(8, 0))

        unlock_panel = ttk.LabelFrame(panels, text="Building progression unlocks", padding=8)
        unlock_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        unlock_columns = ("unlock_type", "name")
        self.unlocks = ttk.Treeview(
            unlock_panel, columns=unlock_columns, show="headings", selectmode="browse"
        )
        self.unlocks.heading("unlock_type", text="Kind")
        self.unlocks.heading("name", text="Internal ID")
        self.unlocks.column("unlock_type", width=150, minwidth=100, anchor="w")
        self.unlocks.column("name", width=370, minwidth=180, anchor="w")
        self.unlocks.pack(fill="both", expand=True)
        unlock_buttons = ttk.Frame(unlock_panel)
        unlock_buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(
            unlock_buttons,
            text="Add building set…",
            style="TButton",
            command=lambda: self.add_building_unlock("building_set"),
        ).pack(side="left")
        ttk.Button(
            unlock_buttons,
            text="Add buildable piece…",
            style="TButton",
            command=lambda: self.add_building_unlock("buildable_piece"),
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            unlock_buttons,
            text="Remove selected",
            style="Danger.TButton",
            command=self.remove_building_unlock,
        ).pack(side="left", padx=(8, 0))
        ttk.Label(
            unlock_panel,
            text="Only exact game asset IDs are recognized. Added IDs are not checked against game assets.",
            wraplength=560,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        world_tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(world_tab, text="WORLD")
        world_panels = ttk.Frame(world_tab)
        world_panels.pack(fill="both", expand=True)
        vehicle_panel = ttk.LabelFrame(world_panels, text="Player vehicles", padding=8)
        vehicle_panel.pack(fill="both", expand=True, pady=(0, 6))
        vehicle_columns = ("vehicle_id", "name", "map", "modules", "module_list")
        self.vehicles = ttk.Treeview(
            vehicle_panel, columns=vehicle_columns, show="headings", selectmode="browse"
        )
        for column, title, width in (
            ("vehicle_id", "ID", 55),
            ("name", "Vehicle", 200),
            ("map", "Map", 100),
            ("modules", "Modules", 65),
            ("module_list", "Installed modules (read-only)", 360),
        ):
            self.vehicles.heading(column, text=title)
            self.vehicles.column(column, width=width, minwidth=60, anchor="w")
        self.vehicles.pack(side="left", fill="both", expand=True)
        vehicle_scroll = ttk.Scrollbar(
            vehicle_panel, orient="vertical", command=self.vehicles.yview
        )
        self.vehicles.configure(yscrollcommand=vehicle_scroll.set)
        vehicle_scroll.pack(side="right", fill="y")
        ttk.Label(
            vehicle_panel,
            text="Vehicle module stats use a binary format and are view-only. WPS vehicle cargo appears in Inventory when present.",
            wraplength=660,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        base_panel = ttk.LabelFrame(world_panels, text="Owned base structures", padding=8)
        base_panel.pack(fill="both", expand=True, pady=(6, 0))
        base_columns = ("kind", "id", "instance", "name", "health", "sand")
        self.structures = ttk.Treeview(
            base_panel, columns=base_columns, show="headings", selectmode="browse"
        )
        for column, title, width in (
            ("kind", "Kind", 100),
            ("id", "ID", 55),
            ("instance", "Instance", 65),
            ("name", "Structure", 210),
            ("health", "Stored health", 90),
            ("sand", "Sand", 55),
        ):
            self.structures.heading(column, text=title)
            self.structures.column(column, width=width, minwidth=50, anchor="w")
        self.structures.pack(side="left", fill="both", expand=True)
        structure_scroll = ttk.Scrollbar(
            base_panel, orient="vertical", command=self.structures.yview
        )
        self.structures.configure(yscrollcommand=structure_scroll.set)
        structure_scroll.pack(side="right", fill="y")
        ttk.Button(
            base_panel,
            text="Edit selected health",
            style="Primary.TButton",
            command=self.edit_structure_health,
        ).pack(anchor="w", pady=(8, 0))
        ttk.Label(
            base_panel,
            text="Health maximums are not stored in these tables; set a value you know is valid.",
            wraplength=560,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        self.status = tk.StringVar(value="Open a save folder to inspect its solo character inventory.")
        ttk.Label(
            self.root, textvariable=self.status, style="Status.TLabel"
        ).pack(fill="x", side="bottom")
        self.items.bind("<Double-1>", self._double_click)
        self.reputations.bind("<Double-1>", lambda _event: self.edit_reputation())

    def open_folder(self) -> None:
        selected = filedialog.askdirectory(
            title="Select the Dune: Awakening save folder containing game.db",
            initialdir=str(self.save_dir or DEFAULT_SAVE_ROOT),
        )
        if not selected:
            return
        self.load_folder(Path(selected))

    def load_folder(self, folder: Path) -> None:
        database_path = folder / "game.db"
        try:
            original_blob = database_path.read_bytes()
            raw_database = decode_game_database(original_blob)
            connection = sqlite3.connect(":memory:")
            connection.deserialize(raw_database)
            connection.execute("PRAGMA foreign_keys = ON")
            check = connection.execute("PRAGMA integrity_check").fetchone()
            if check != ("ok",):
                raise SaveFormatError(f"SQLite integrity check failed: {check[0] if check else 'unknown'}")
            self._validate_schema(connection)
            character = connection.execute(
                """
                SELECT id, character_name, player_pawn_id, player_controller_id
                FROM player_state ORDER BY id LIMIT 1
                """
            ).fetchone()
            if character is None:
                raise SaveFormatError("No character was found in this save database.")
        except (OSError, sqlite3.Error, SaveFormatError) as error:
            if "connection" in locals():
                connection.close()
            messagebox.showerror("Could not open save", str(error), parent=self.root)
            return

        self._close_connection()
        self.connection = connection
        self.save_dir = folder
        self.database_path = database_path
        self.original_blob = original_blob
        self.original_hash = self._sha256(original_blob)
        self.player_state_id = character[0]
        self.player_controller_id = character[3]
        self.dirty = False
        self.character_label.configure(text=f"Character: {character[1]}")
        self.path_label.configure(text=str(folder))
        self.status.set("Loaded read-only in memory. Edits are not written until you save.")
        self._refresh_items()
        self._refresh_character()
        self._refresh_world()

    @staticmethod
    def _validate_schema(connection: sqlite3.Connection) -> None:
        required = {
            "player_state": {"id", "character_name", "player_pawn_id", "player_controller_id"},
            "inventories": {
                "id",
                "actor_id",
                "vehicle_module_id",
                "inventory_type",
                "max_item_count",
                "max_item_volume",
            },
            "items": {
                "id",
                "inventory_id",
                "position_index",
                "is_new",
                "acquisition_time",
                "quality_level",
                "stack_size",
                "template_id",
                "stats",
                "volume_override",
            },
            "actor_fgl_entities": {"actor_id", "entity_id"},
            "permission_actor_rank": {"permission_actor_id", "player_id", "rank"},
            "placeables": {"id", "owner_entity_id", "building_type", "health"},
            "vehicle_module_inventories": {"inventory_id"},
            "vehicle_modules": {"id", "vehicle_id", "template_id", "stats"},
            "vehicles": {"id"},
            "actors": {"id", "class", "map"},
            "recovered_vehicles": {"character_id", "vehicle_id"},
            "backup_vehicles": {"character_id", "vehicle_id"},
            "building_instances": {
                "building_id",
                "instance_id",
                "building_type",
                "owner_entity_id",
                "health",
                "sand_buildup",
            },
            "items_id_sequencer": {"next_id"},
            "player_faction_reputation": {"actor_id", "faction_id", "reputation_amount"},
            "factions": {"id", "name"},
            "building_progression_learned_building_sets": {
                "character_id",
                "learned_building_set",
            },
            "building_progression_new_buildable_pieces": {
                "character_id",
                "new_buildable_piece",
            },
        }
        present = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        missing_tables = sorted(set(required) - present)
        if missing_tables:
            raise SaveFormatError(f"Missing expected save tables: {', '.join(missing_tables)}.")
        for table, expected_columns in required.items():
            columns = {
                row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
            }
            missing_columns = sorted(expected_columns - columns)
            if missing_columns:
                raise SaveFormatError(
                    f"Table {table} is missing expected columns: {', '.join(missing_columns)}."
                )

    def _refresh_items(self) -> None:
        self.item_rows.clear()
        self.item_categories.clear()
        self.item_inventory_ids.clear()
        self.editable_inventories.clear()
        if self.connection is None:
            self._filter_items()
            return

        pawn = self.connection.execute(
            "SELECT player_pawn_id FROM player_state WHERE id = ?",
            (self.player_state_id,),
        ).fetchone()
        if pawn is None or pawn[0] is None:
            self.status.set("No player character inventory was found.")
            self._filter_items()
            return

        inventory_rows = list_editable_inventories(
            self.connection, int(pawn[0]), self.player_controller_id
        )
        self.editable_inventories = {row[0]: row for row in inventory_rows}
        inventory_ids = tuple(self.editable_inventories)
        if not inventory_ids:
            self._filter_items()
            self.status.set("No editable character, base, or vehicle inventories were found.")
            return

        self.inventory_filter.configure(values=tuple(self.inventory_filter_categories))
        if self.inventory_filter_var.get() not in self.inventory_filter_categories:
            self.inventory_filter_var.set("All categories")

        placeholders = ",".join("?" for _ in inventory_ids)
        rows = self.connection.execute(
            f"""
            SELECT item.id, inventory.id, inventory.inventory_type, item.template_id,
                   item.stack_size, item.quality_level, item.position_index, item.stats
            FROM inventories AS inventory
            JOIN items AS item ON item.inventory_id = inventory.id
            WHERE inventory.id IN ({placeholders})
            ORDER BY inventory.id, item.position_index
            """,
            inventory_ids,
        )
        count = 0
        try:
            for row in rows:
                durability = get_item_durability(row[7])
                durability_text = (
                    f"{durability[0]:g} / {durability[1]:g}" if durability is not None else "—"
                )
                inventory_info = self.editable_inventories[row[1]]
                inventory_label = f"{inventory_info[4]}: {inventory_info[5]} (#{row[1]})"
                values = (
                    row[0],
                    inventory_label,
                    row[2],
                    friendly_item_name(row[3]),
                    row[3],
                    row[4],
                    durability_text,
                    row[5],
                    row[6],
                )
                self.item_rows.append((str(row[0]), values))
                self.item_categories[str(row[0])] = self.editable_inventories[row[1]][4]
                self.item_inventory_ids[str(row[0])] = row[1]
                count += 1
        except SaveDataError as error:
            messagebox.showerror("Could not read item stats", str(error), parent=self.root)
            return
        self._filter_items()
        self.status.set(
            f"{count} character/base/vehicle inventory items. Changes remain in memory until saved."
            if self.dirty
            else f"{count} character/base/vehicle inventory items loaded; original save is unchanged."
        )

    def _filter_items(self, *_args) -> None:
        for item_id in self.items.get_children():
            self.items.delete(item_id)
        search = self.search_var.get().strip().casefold()
        category = self.inventory_filter_categories.get(self.inventory_filter_var.get())
        for item_id, values in self.item_rows:
            if category is not None and self.item_categories.get(item_id) != category:
                continue
            if search and search not in " ".join(str(value) for value in values).casefold():
                continue
            self.items.insert("", "end", iid=item_id, values=values)

    def add_item(self) -> None:
        if self.connection is None:
            messagebox.showinfo("Open a save first", "Open a save folder before adding items.", parent=self.root)
            return
        pawn = self.connection.execute(
            "SELECT player_pawn_id FROM player_state WHERE id = ?",
            (self.player_state_id,),
        ).fetchone()
        if pawn is None or pawn[0] is None:
            messagebox.showerror("No character", "No player inventory was found.", parent=self.root)
            return

        inventory_rows = list_editable_inventories(
            self.connection, int(pawn[0]), self.player_controller_id
        )
        catalog = self.connection.execute(
            """
            SELECT DISTINCT candidate.template_id
            FROM items AS candidate
            WHERE NOT EXISTS (
                SELECT 1 FROM inventories AS nested WHERE nested.item_id = candidate.id
            )
            ORDER BY candidate.template_id
            """
        ).fetchall()
        eligible_inventories = [
            row for row in inventory_rows if row[2] is not None
        ]
        if not eligible_inventories or not catalog:
            messagebox.showinfo(
                "No items available",
                "This save has no eligible inventory or item templates to copy.",
                parent=self.root,
            )
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Add an item")
        dialog.geometry("760x560")
        dialog.minsize(620, 420)
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(
            dialog,
            text="Choose a template already present in this save. Modded items need their original mods installed.",
            wraplength=720,
            padding=(10, 10, 10, 6),
        ).pack(anchor="w")
        search_var = tk.StringVar()
        search_row = ttk.Frame(dialog, padding=(10, 0, 10, 6))
        search_row.pack(fill="x")
        ttk.Label(search_row, text="Search").pack(side="left")
        search_entry = ttk.Entry(search_row, textvariable=search_var)
        search_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))

        catalog_tree = ttk.Treeview(
            dialog,
            columns=("name", "template"),
            show="headings",
            selectmode="browse",
        )
        catalog_tree.heading("name", text="Readable name")
        catalog_tree.heading("template", text="Template ID")
        catalog_tree.column("name", width=250, minwidth=160)
        catalog_tree.column("template", width=390, minwidth=240)
        catalog_tree.pack(fill="both", expand=True, padx=10)

        catalog_map = {
            f"template:{index}": template_id for index, (template_id,) in enumerate(catalog)
        }

        def filter_catalog(*_args) -> None:
            for catalog_id in catalog_tree.get_children():
                catalog_tree.delete(catalog_id)
            term = search_var.get().strip().casefold()
            for catalog_id, template_id in catalog_map.items():
                name = friendly_item_name(template_id)
                if term and term not in f"{name} {template_id}".casefold():
                    continue
                catalog_tree.insert(
                    "",
                    "end",
                    iid=catalog_id,
                    values=(name, template_id),
                )

        search_var.trace_add("write", filter_catalog)
        filter_catalog()

        options_row = ttk.Frame(dialog, padding=10)
        options_row.pack(fill="x")
        ttk.Label(options_row, text="Target inventory").grid(row=0, column=0, sticky="w")
        inventory_map: dict[str, int] = {}
        inventory_choices = []
        for inventory_id, inventory_type, max_count, max_volume, category, owner in eligible_inventories:
            count = self.connection.execute(
                "SELECT COUNT(*) FROM items WHERE inventory_id = ?", (inventory_id,)
            ).fetchone()[0]
            capacity = "unlimited" if max_count < 0 else str(max_count)
            label = (
                f"{category}: {owner} (#{inventory_id}, "
                f"{count}/{capacity}, type {inventory_type})"
            )
            inventory_map[label] = inventory_id
            inventory_choices.append(label)
        inventory_var = tk.StringVar(value=inventory_choices[0])
        ttk.Combobox(
            options_row,
            textvariable=inventory_var,
            values=inventory_choices,
            state="readonly",
            width=46,
        ).grid(row=0, column=1, sticky="w", padx=(8, 18))
        ttk.Label(options_row, text="Quantity").grid(row=0, column=2, sticky="w")
        quantity_var = tk.StringVar(value="1")
        ttk.Spinbox(
            options_row,
            from_=1,
            to=2_147_483_647,
            textvariable=quantity_var,
            width=14,
        ).grid(row=0, column=3, sticky="w", padx=(8, 0))
        ttk.Label(
            dialog,
            text="Item volume limits are not modeled; check capacity in-game after editing.",
            wraplength=720,
            padding=(10, 0, 10, 8),
        ).pack(anchor="w")

        buttons = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        buttons.pack(fill="x")

        def commit_item() -> None:
            selection = catalog_tree.selection()
            if not selection:
                messagebox.showinfo("Select a template", "Choose an item template first.", parent=dialog)
                return
            try:
                quantity = int(quantity_var.get())
                item_id = add_inventory_item(
                    self.connection,
                    int(pawn[0]),
                    self.player_controller_id,
                    inventory_map[inventory_var.get()],
                    catalog_map[selection[0]],
                    quantity,
                )
            except (KeyError, ValueError, SaveDataError, sqlite3.Error) as error:
                messagebox.showerror("Could not add item", str(error), parent=dialog)
                return

            self.dirty = True
            self.search_var.set("")
            target_inventory = self.editable_inventories.get(
                inventory_map[inventory_var.get()]
            )
            if target_inventory is not None:
                self.inventory_filter_var.set(target_inventory[4])
            self._refresh_items()
            if self.items.exists(str(item_id)):
                self.items.selection_set(str(item_id))
            self.status.set("Added item in memory; save or save as a copy to write it.")
            dialog.destroy()

        ttk.Button(buttons, text="Add item", command=commit_item).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(
            side="right", padx=(0, 8)
        )
        catalog_tree.bind("<Double-1>", lambda _event: commit_item())
        search_entry.focus_set()

    def remove_item(self) -> None:
        selected = self.items.selection()
        if not selected or self.connection is None:
            messagebox.showinfo("Select an item", "Select an inventory item first.", parent=self.root)
            return
        item = self.items.item(selected[0], "values")
        item_id = int(item[0])
        inventory_id = self.item_inventory_ids.get(str(item_id))
        if inventory_id is None:
            messagebox.showerror("Could not remove item", "Inventory details are unavailable.", parent=self.root)
            return
        _, _, _, name, template_id = item[:5]
        if not messagebox.askyesno(
            "Remove item?",
            f"Remove {name} ({template_id}) from inventory #{inventory_id}?",
            parent=self.root,
        ):
            return
        pawn = self.connection.execute(
            "SELECT player_pawn_id FROM player_state WHERE id = ?",
            (self.player_state_id,),
        ).fetchone()
        if pawn is None or pawn[0] is None or self.player_controller_id is None:
            messagebox.showerror("No character", "No player inventory was found.", parent=self.root)
            return
        try:
            remove_inventory_item(
                self.connection,
                int(pawn[0]),
                self.player_controller_id,
                inventory_id,
                item_id,
            )
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Could not remove item", str(error), parent=self.root)
            return
        self.dirty = True
        self._refresh_items()
        self.status.set(f"Removed {name}; change is in memory until saved.")

    def _refresh_character(self) -> None:
        for item in self.reputations.get_children():
            self.reputations.delete(item)
        for item in self.unlocks.get_children():
            self.unlocks.delete(item)
        if (
            self.connection is None
            or self.player_state_id is None
            or self.player_controller_id is None
        ):
            return

        for faction_id, faction_name, amount in self.connection.execute(
            """
            SELECT faction.id, faction.name, reputation.reputation_amount
            FROM factions AS faction
            LEFT JOIN player_faction_reputation AS reputation
              ON reputation.faction_id = faction.id AND reputation.actor_id = ?
            ORDER BY faction.name
            """,
            (self.player_controller_id,),
        ):
            self.reputations.insert(
                "",
                "end",
                iid=f"faction:{faction_id}",
                values=(faction_id, faction_name, amount if amount is not None else "—"),
            )

        unlock_queries = (
            (
                "building_set",
                "Building set",
                "SELECT learned_building_set FROM building_progression_learned_building_sets "
                "WHERE character_id = ? ORDER BY learned_building_set",
            ),
            (
                "buildable_piece",
                "Buildable piece",
                "SELECT new_buildable_piece FROM building_progression_new_buildable_pieces "
                "WHERE character_id = ? ORDER BY new_buildable_piece",
            ),
        )
        for unlock_type, label, query in unlock_queries:
            for (name,) in self.connection.execute(query, (self.player_state_id,)):
                self.unlocks.insert(
                    "",
                    "end",
                    iid=f"{unlock_type}:{name}",
                    values=(label, name),
                )

    def _refresh_world(self) -> None:
        for item in self.vehicles.get_children():
            self.vehicles.delete(item)
        for item in self.structures.get_children():
            self.structures.delete(item)
        if (
            self.connection is None
            or self.player_state_id is None
            or self.player_controller_id is None
        ):
            return

        for vehicle_id, vehicle_class, map_name, module_count, modules in list_owned_vehicles(
            self.connection, self.player_state_id, self.player_controller_id
        ):
            self.vehicles.insert(
                "",
                "end",
                iid=f"vehicle:{vehicle_id}",
                values=(
                    vehicle_id,
                    friendly_item_name(vehicle_class or "Unknown vehicle"),
                    map_name or "—",
                    module_count,
                    modules or "—",
                ),
            )

        for kind, structure_id, instance_id, structure_type, health, sand in list_owned_base_structures(
            self.connection, self.player_controller_id
        ):
            iid = f"structure:{kind}:{structure_id}:{instance_id}"
            self.structures.insert(
                "",
                "end",
                iid=iid,
                values=(
                    kind,
                    structure_id,
                    instance_id,
                    friendly_item_name(structure_type or "Unknown structure"),
                    health if health is not None else "—",
                    sand if sand is not None else "—",
                ),
            )

    def edit_structure_health(self) -> None:
        selected = self.structures.selection()
        if (
            not selected
            or self.connection is None
            or self.player_controller_id is None
        ):
            messagebox.showinfo(
                "Select a structure",
                "Select an owned base structure first.",
                parent=self.root,
            )
            return

        values = self.structures.item(selected[0], "values")
        kind, structure_id, instance_id, name, current, _sand = values
        if current == "—":
            messagebox.showinfo(
                "Health unavailable",
                f"{name} does not have a stored health value that this editor can change.",
                parent=self.root,
            )
            return
        new_health = simpledialog.askfloat(
            "Edit base structure health",
            f"{name}\nEnter a value between 0 and 100,000,000:",
            initialvalue=float(current),
            minvalue=0,
            maxvalue=100_000_000,
            parent=self.root,
        )
        if new_health is None or new_health == float(current):
            return
        try:
            set_structure_health(
                self.connection,
                self.player_controller_id,
                str(kind),
                int(structure_id),
                int(instance_id),
                new_health,
            )
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Could not edit structure", str(error), parent=self.root)
            return
        self.dirty = True
        self._refresh_world()
        self.status.set(f"Changed {name} health; change is in memory until saved.")

    def edit_quantity(self) -> None:
        selected = self.items.selection()
        if not selected or self.connection is None:
            messagebox.showinfo("Select an item", "Select an inventory item first.", parent=self.root)
            return

        item = self.items.item(selected[0], "values")
        item_id = str(item[0])
        inventory_id = self.item_inventory_ids.get(item_id)
        if inventory_id is None:
            messagebox.showerror("Edit failed", "Inventory details are unavailable.", parent=self.root)
            return
        _, _, _, _, template_id, current_quantity = item[:6]
        quantity = simpledialog.askinteger(
            "Edit stack quantity",
            f"{template_id}\nEnter a quantity from 1 to 2,147,483,647:",
            initialvalue=int(current_quantity),
            minvalue=1,
            maxvalue=2_147_483_647,
            parent=self.root,
        )
        if quantity is None or quantity == int(current_quantity):
            return

        cursor = self.connection.execute(
            "UPDATE items SET stack_size = ? WHERE id = ? AND inventory_id = ?",
            (quantity, int(item_id), inventory_id),
        )
        if cursor.rowcount != 1:
            messagebox.showerror(
                "Edit failed",
                "The selected item could not be updated. Reload the save and try again.",
                parent=self.root,
            )
            return
        self.connection.commit()
        self.dirty = True
        self._refresh_items()
        self.items.selection_set(item_id)
        self.status.set(f"Changed {template_id} quantity to {quantity}; not yet written to disk.")

    def edit_durability(self) -> None:
        selected = self.items.selection()
        if not selected or self.connection is None:
            messagebox.showinfo("Select an item", "Select an inventory item first.", parent=self.root)
            return

        item = self.items.item(selected[0], "values")
        item_id = str(item[0])
        inventory_id = self.item_inventory_ids.get(item_id)
        if inventory_id is None:
            messagebox.showerror("Edit failed", "Inventory details are unavailable.", parent=self.root)
            return
        _, _, _, _, template_id = item[:5]
        row = self.connection.execute(
            "SELECT stats FROM items WHERE id = ? AND inventory_id = ?",
            (int(item_id), inventory_id),
        ).fetchone()
        if row is None:
            messagebox.showerror("Edit failed", "The selected item no longer exists.", parent=self.root)
            return

        try:
            durability = get_item_durability(row[0])
        except SaveDataError as error:
            messagebox.showerror("Could not read item stats", str(error), parent=self.root)
            return
        if durability is None:
            messagebox.showinfo(
                "No durability data",
                f"{template_id} does not have editable durability values.",
                parent=self.root,
            )
            return

        current = simpledialog.askfloat(
            "Edit item durability",
            f"{template_id}\nEnter current durability (0 to {durability[1]:g}):",
            initialvalue=durability[0],
            minvalue=0,
            maxvalue=durability[1],
            parent=self.root,
        )
        if current is None or current == durability[0]:
            return

        try:
            updated_stats = update_item_durability(row[0], current)
            cursor = self.connection.execute(
                "UPDATE items SET stats = ? WHERE id = ? AND inventory_id = ?",
                (updated_stats, int(item_id), inventory_id),
            )
            if cursor.rowcount != 1:
                raise SaveDataError("The selected item could not be updated.")
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Edit failed", str(error), parent=self.root)
            return

        self.dirty = True
        self._refresh_items()
        self.items.selection_set(item_id)
        self.status.set(
            f"Changed {template_id} durability to {current:g}; not yet written to disk."
        )

    def edit_reputation(self) -> None:
        selected = self.reputations.selection()
        if not selected or self.connection is None or self.player_controller_id is None:
            return
        faction_id, faction_name, current_text = self.reputations.item(
            selected[0], "values"
        )
        current = int(current_text) if current_text != "—" else 0
        amount = simpledialog.askinteger(
            "Edit faction reputation",
            f"{faction_name}\nEnter reputation amount:",
            initialvalue=current,
            minvalue=-2_147_483_648,
            maxvalue=2_147_483_647,
            parent=self.root,
        )
        if amount is None or amount == current:
            return
        try:
            set_faction_reputation(
                self.connection,
                self.player_controller_id,
                int(faction_id),
                amount,
            )
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Edit failed", str(error), parent=self.root)
            return
        self.dirty = True
        self._refresh_character()
        self.reputations.selection_set(selected[0])
        self.status.set(f"Changed {faction_name} reputation to {amount}; not yet written to disk.")

    def add_building_unlock(self, unlock_type: str) -> None:
        if self.connection is None or self.player_state_id is None:
            return
        label = "building set" if unlock_type == "building_set" else "buildable piece"
        name = simpledialog.askstring(
            f"Add {label}",
            "Enter the exact internal game asset ID.\n"
            "Only IDs that exist in the game will be recognized.",
            parent=self.root,
        )
        if name is None:
            return
        name = name.strip()
        try:
            set_building_unlock(
                self.connection, self.player_state_id, unlock_type, name, True
            )
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Could not add unlock", str(error), parent=self.root)
            return
        self.dirty = True
        self._refresh_character()
        item_id = f"{unlock_type}:{name}"
        if self.unlocks.exists(item_id):
            self.unlocks.selection_set(item_id)
        self.status.set(
            f"Added {label} {name}; it is not verified against installed game assets."
        )

    def remove_building_unlock(self) -> None:
        selected = self.unlocks.selection()
        if (
            not selected
            or self.connection is None
            or self.player_state_id is None
        ):
            return
        unlock_type, name = selected[0].split(":", maxsplit=1)
        if not messagebox.askyesno(
            "Remove progression unlock?",
            f"Remove {name} from the character's progression?",
            parent=self.root,
        ):
            return
        try:
            set_building_unlock(
                self.connection, self.player_state_id, unlock_type, name, False
            )
            self.connection.commit()
        except (SaveDataError, sqlite3.Error) as error:
            messagebox.showerror("Could not remove unlock", str(error), parent=self.root)
            return
        self.dirty = True
        self._refresh_character()
        self.status.set(f"Removed {name}; change is in memory until saved.")

    def _double_click(self, event: tk.Event) -> None:
        if self.items.identify_region(event.x, event.y) == "cell":
            self.edit_quantity()

    def save_as_copy(self) -> None:
        if (
            self.connection is None
            or self.save_dir is None
            or self.original_blob is None
            or self.original_hash is None
        ):
            messagebox.showinfo("Open a save first", "Open a save folder before saving a copy.", parent=self.root)
            return

        parent_text = filedialog.askdirectory(
            title="Choose where to create the full save-folder copy",
            initialdir=str(self.save_dir.parent),
        )
        if not parent_text:
            return
        parent = Path(parent_text)
        destination = parent / f"DuneSaveCopy_{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}"
        try:
            if self._sha256(self.database_path.read_bytes()) != self.original_hash:
                raise SaveFormatError(
                    "game.db changed on disk after it was opened. Reload the save before copying."
                )
            if self.save_dir.resolve() == parent.resolve() or self.save_dir.resolve() in destination.resolve().parents:
                raise SaveFormatError("Choose a destination outside the active save folder.")
            if destination.exists():
                raise SaveFormatError(f"The copy destination already exists: {destination}")

            encoded = self._encode_current_database()
            with tempfile.TemporaryDirectory(
                prefix=".dune-save-editor-",
                dir=parent,
            ) as staging_name:
                staged = Path(staging_name) / "account"
                shutil.copytree(self.save_dir, staged)
                staged_database = staged / "game.db"
                copied_original = staged_database.read_bytes()
                if self._sha256(copied_original) != self.original_hash:
                    raise SaveFormatError(
                        "The source save changed while copying. The staged copy was discarded."
                    )

                timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                backup_path = staged / f"game.db.backup-before-edit-{timestamp}"
                shutil.copy2(staged_database, backup_path)
                if backup_path.read_bytes() != copied_original:
                    raise SaveFormatError("The copy's original database backup did not verify.")
                self._write_atomically(staged_database, encoded)
                os.replace(staged, destination)
        except (OSError, sqlite3.Error, SaveFormatError) as error:
            messagebox.showerror("Could not save copy", str(error), parent=self.root)
            return

        self._close_connection()
        self.load_folder(destination)
        self.status.set(f"Saved and switched to copy: {destination}")
        messagebox.showinfo(
            "Save copy created",
            f"A full save-folder copy was created here:\n{destination}\n\n"
            "The original folder was left unchanged. Keep required mods installed when using modded content.",
            parent=self.root,
        )

    def restore_backup(self) -> None:
        if (
            self.connection is None
            or self.save_dir is None
            or self.database_path is None
            or self.original_blob is None
            or self.original_hash is None
        ):
            messagebox.showinfo("Open a save first", "Open a save folder before restoring a backup.", parent=self.root)
            return
        backups = sorted(
            self.save_dir.glob("game.db.backup-*"),
            key=lambda path: path.name,
            reverse=True,
        )
        if not backups:
            messagebox.showinfo(
                "No backups found",
                "There are no game.db.backup-* files in the active save folder yet.",
                parent=self.root,
            )
            return

        backup_name = filedialog.askopenfilename(
            title="Choose a game.db backup to restore",
            initialdir=str(self.save_dir),
            filetypes=(("Save backups", "game.db.backup-*"), ("All files", "*.*")),
        )
        if not backup_name:
            return
        backup_path = Path(backup_name)
        try:
            if backup_path.parent.resolve() != self.save_dir.resolve() or not backup_path.name.startswith(
                "game.db.backup-"
            ):
                raise SaveFormatError("Choose a backup file from the active save folder.")
            if self._sha256(self.database_path.read_bytes()) != self.original_hash:
                raise SaveFormatError(
                    "game.db changed on disk after it was opened. Reload the save before restoring."
                )

            backup_blob = backup_path.read_bytes()
            self._validate_save_container(backup_blob)
        except (OSError, sqlite3.Error, SaveFormatError) as error:
            messagebox.showerror("Invalid backup", str(error), parent=self.root)
            return

        if not messagebox.askyesno(
            "Restore this backup?",
            "The current game.db will first be copied to another timestamped backup. "
            "Unsaved edits in memory will be discarded.\n\nContinue?",
            icon="warning",
            parent=self.root,
        ):
            return

        try:
            if self._sha256(self.database_path.read_bytes()) != self.original_hash:
                raise SaveFormatError(
                    "game.db changed while the restore prompt was open. Reload the save before restoring."
                )
            backup_blob = backup_path.read_bytes()
            self._validate_save_container(backup_blob)
            current_blob = self.database_path.read_bytes()
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            snapshot_path = self.database_path.with_name(
                f"game.db.backup-before-restore-{timestamp}"
            )
            shutil.copy2(self.database_path, snapshot_path)
            if snapshot_path.read_bytes() != current_blob:
                raise SaveFormatError("The pre-restore snapshot did not verify.")
            self._write_atomically(self.database_path, backup_blob)
        except (OSError, SaveFormatError) as error:
            messagebox.showerror("Restore failed", str(error), parent=self.root)
            return

        self.load_folder(self.save_dir)
        self.status.set(f"Restored backup: {backup_path.name}")

    def _encode_current_database(self) -> bytes:
        if self.connection is None:
            raise SaveFormatError("No save database is loaded.")
        self.connection.commit()
        raw_database = self.connection.serialize()
        self._validate_raw_database(raw_database)
        return encode_game_database(raw_database)

    def _validate_save_container(self, encoded: bytes) -> None:
        self._validate_raw_database(decode_game_database(encoded))

    def _validate_raw_database(self, raw_database: bytes) -> None:
        validation = sqlite3.connect(":memory:")
        try:
            validation.deserialize(raw_database)
            result = validation.execute("PRAGMA integrity_check").fetchone()
            if result != ("ok",):
                raise SaveFormatError(
                    f"Edited database failed integrity check: {result[0] if result else 'unknown'}"
                )
            self._validate_schema(validation)
        finally:
            validation.close()

    @staticmethod
    def _write_atomically(path: Path, content: bytes) -> None:
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def save_changes(self) -> None:
        if not self.dirty:
            messagebox.showinfo("No changes", "There are no edits to save.", parent=self.root)
            return
        if (
            self.connection is None
            or self.database_path is None
            or self.original_blob is None
            or self.original_hash is None
        ):
            return

        confirmed = messagebox.askyesno(
            "Write save changes?",
            "Close Dune: Awakening before continuing.\n\n"
            "This will create a timestamped backup of game.db, then replace it with "
            "the edited save.\n\nContinue?",
            icon="warning",
            parent=self.root,
        )
        if not confirmed:
            return

        temporary_path: Path | None = None
        try:
            if self._sha256(self.database_path.read_bytes()) != self.original_hash:
                raise SaveFormatError(
                    "game.db changed on disk after it was opened. Reload the save before editing."
                )

            encoded = self._encode_current_database()
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup_path = self.database_path.with_name(f"game.db.backup-{timestamp}")
            shutil.copy2(self.database_path, backup_path)
            if backup_path.read_bytes() != self.original_blob:
                raise SaveFormatError("The backup did not match the originally opened save.")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=self.database_path.parent,
                prefix=".game.db.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(encoded)
                temporary.flush()
                os.fsync(temporary.fileno())

            if self._sha256(self.database_path.read_bytes()) != self.original_hash:
                raise SaveFormatError(
                    "game.db changed while saving. The backup was kept and the original was not replaced."
                )
            os.replace(temporary_path, self.database_path)
            temporary_path = None
        except (OSError, sqlite3.Error, SaveFormatError) as error:
            messagebox.showerror("Save failed", str(error), parent=self.root)
            return
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError as cleanup_error:
                    messagebox.showwarning(
                        "Temporary file cleanup failed",
                        f"Could not remove temporary file {temporary_path}: {cleanup_error}",
                        parent=self.root,
                    )

        self.original_blob = encoded
        self.original_hash = self._sha256(encoded)
        self.dirty = False
        self.status.set(f"Saved successfully. Backup: {backup_path.name}")
        messagebox.showinfo(
            "Save complete",
            f"Your edited save was written.\nBackup created:\n{backup_path}",
            parent=self.root,
        )

    def discard_edits(self) -> None:
        if not self.dirty or self.database_path is None or self.save_dir is None:
            return
        if not messagebox.askyesno(
            "Discard unsaved edits?",
            "Reload the original save from disk and discard in-memory edits?",
            parent=self.root,
        ):
            return
        self.load_folder(self.save_dir)

    def _on_close(self) -> None:
        if self.dirty and not messagebox.askyesno(
            "Discard unsaved edits?",
            "You have unsaved edits. Close without writing them?",
            parent=self.root,
        ):
            return
        self._close_connection()
        self.root.destroy()

    def _close_connection(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    @staticmethod
    def _sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()


def main() -> None:
    root = tk.Tk()
    SaveEditor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
