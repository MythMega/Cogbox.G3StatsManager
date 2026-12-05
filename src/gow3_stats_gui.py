#!/usr/bin/env python3
"""Interface graphique pour les statistiques Gears of War 3 (PlayerStorage.dat).

Ouvre un fichier brut ou compressé, affiche les entrées avec leurs noms,
permet de modifier une valeur ou d'ajouter une entrée, puis enregistre en
conservant le format d'origine. Le XUID est demandé pour réécrire un fichier
compressé, car le SHA-1 en dépend.

L'interface existe en anglais (par défaut), en français et en espagnol ; les
textes vivent dans gow3_i18n.py. Le dernier fichier ouvert et la langue sont
mémorisés dans %APPDATA%/JMD/CogboxGears3StatsManager/config.ini ; au
démarrage, une question propose de rouvrir ce fichier.

Les profils sont lus par chemin relatif : le dossier profiles/<n>/identity.json
situé à côté du dossier de jeu (cog/Gears3/user/...) fournit les noms et les
XUID, proposés dans une liste avec une option « Custom… ».

Le travail de lecture/écriture et de compression LZO1X vit dans
gow3_playerstorage.py ; cette fenêtre ne fait que l'interface.

Mode --self-test [rapport] : vérifie l'exécutable sans ouvrir de fenêtre et
écrit le résultat dans le rapport (par défaut : gow3_selftest.txt du dossier
temporaire). Le code de sortie vaut 0 en cas de réussite.
"""
from __future__ import annotations

import configparser
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# En mode fenêtré (PyInstaller --windowed), stdout et stderr valent None ;
# or le module principal écrit ses avertissements sur stderr.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gow3_i18n import (  # noqa: E402
    DEFAULT_LANGUAGE,
    LANGUAGE_NAMES,
    set_language,
    tr,
)
from gow3_playerstorage import (  # noqa: E402
    TYPE_FLOAT,
    TYPE_INT,
    BoolItem,
    Entry,
    HashError,
    LzoError,
    NullItem,
    Storage,
    StorageError,
    load_storage,
    names_for,
    resolve_id,
)

PROFILES_FOLDER = "profiles"
IDENTITY_FILE = "identity.json"

# Fichier de configuration : %APPDATA%/JMD/CogboxGears3StatsManager/config.ini
CONFIG_DIR = (
    Path(os.environ.get("APPDATA") or (Path.home() / ".config"))
    / "JMD"
    / "CogboxGears3StatsManager"
)
CONFIG_FILE = CONFIG_DIR / "config.ini"

# (code interne, clé de traduction) des choix du sélecteur de type.
TYPE_CHOICES = (("auto", "type.auto"), ("int", "type.int"), ("float", "type.float"))


def type_values() -> tuple[str, ...]:
    """Libellés affichés du sélecteur de type, dans la langue courante."""
    return tuple(tr(key) for _code, key in TYPE_CHOICES)


def type_code(label: str) -> str:
    """Retrouve le code (auto, int ou float) depuis le libellé affiché."""
    for code, key in TYPE_CHOICES:
        if tr(key) == label:
            return code
    return "auto"


def read_settings() -> dict[str, str]:
    """Lit config.ini et renvoie les clés de la section [general]."""
    try:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(CONFIG_FILE, encoding="utf-8")
        if parser.has_section("general"):
            return dict(parser["general"])
    except (OSError, configparser.Error):
        pass
    return {}


def write_settings(settings: dict[str, str]) -> None:
    """Écrit config.ini (dossier créé au besoin) sans jamais lever d'erreur."""
    parser = configparser.ConfigParser(interpolation=None)
    parser["general"] = settings
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with CONFIG_FILE.open("w", encoding="utf-8") as handle:
            parser.write(handle)
    except OSError:
        pass


def parse_xuid(text: str) -> int | None:
    """Lit le champ XUID : vide = None, sinon un entier 64 bits."""
    text = text.strip()
    if not text:
        return None
    try:
        xuid = int(text, 0)
    except ValueError:
        raise StorageError(tr("xuid.invalid_number")) from None
    if not 0 <= xuid <= 0xFFFFFFFFFFFFFFFF:
        raise StorageError(tr("xuid.out_of_range"))
    return xuid


def parse_value(text: str, forced: str) -> tuple[int, int | float]:
    """Convertit la valeur saisie en (type, valeur), avec contrôles de plage."""
    text = text.strip()
    if not text:
        raise StorageError(tr("value.empty"))
    wants_float = forced == "float" or (
        forced == "auto" and ("." in text or "e" in text.lower())
    )
    if wants_float:
        try:
            value = float(text)
        except ValueError:
            raise StorageError(tr("value.invalid_float", text=text)) from None
        if not math.isfinite(value):
            raise StorageError(tr("value.not_finite"))
        try:
            struct.pack(">f", value)
        except (OverflowError, struct.error):
            raise StorageError(tr("value.float_out_of_range")) from None
        return TYPE_FLOAT, value
    try:
        value = int(text, 0)
    except ValueError:
        raise StorageError(tr("value.invalid_int", text=text)) from None
    if not -0x80000000 <= value <= 0x7FFFFFFF:
        raise StorageError(tr("value.int_out_of_range"))
    return TYPE_INT, value


def format_entry_value(item: Entry) -> str:
    if item.dtype == TYPE_FLOAT:
        return format(float(item.value), ".9g")
    return str(int(item.value))


def find_profiles_folder(path: Path) -> Path | None:
    """Trouve le dossier « profiles » par chemin relatif au fichier ouvert.

    Un profil garde son identité dans cog/profiles/<n>/identity.json, à côté
    des dossiers de jeu (cog/Gears3/user/...). On remonte donc les parents
    du PlayerStorage.dat jusqu'à rencontrer ce dossier.
    """
    start = path if path.is_dir() else path.parent
    for depth, ancestor in enumerate([start, *start.parents]):
        if depth > 10:
            break
        folder = ancestor / PROFILES_FOLDER
        if folder.is_dir() and any(folder.glob(f"*/{IDENTITY_FILE}")):
            return folder
    return None


def read_identities(folder: Path) -> list[tuple[str, int]]:
    """Lit chaque identity.json : renvoie (nom#discriminant, XUID) par numéro."""
    found: list[tuple[int, str, int]] = []
    for profile in folder.iterdir():
        file = profile / IDENTITY_FILE
        if not file.is_file():
            continue
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        name = data.get("display_name")
        if not isinstance(name, str) or not name.strip():
            continue
        try:
            xuid = int(str(data.get("xuid")).strip())
        except (TypeError, ValueError):
            continue
        if not 0 <= xuid <= 0xFFFFFFFFFFFFFFFF:
            continue
        discriminator = str(data.get("discriminator") or "").strip()
        label = f"{name}#{discriminator}" if discriminator else name
        order = int(profile.name) if profile.name.isdigit() else 1 << 30
        found.append((order, label, xuid))
    found.sort(key=lambda entry: entry[0])
    return [(label, xuid) for _order, label, xuid in found]


class StatsEditor(tk.Tk):
    """Fenêtre unique : ouvrir, filtrer, modifier, enregistrer."""

    # Désactivés par --self-test : pas de relecture du dernier fichier ni
    # d'écriture de config.ini pendant un contrôle automatique.
    autoload = True
    persist_config = True

    def __init__(self) -> None:
        super().__init__()
        self.storage: Storage | None = None
        self.file_path: Path | None = None
        self.fmt = "raw"
        self.loaded_xuid: int | None = None
        self.dirty = False
        self._rows: dict[str, object] = {}
        settings = read_settings()
        self.language = set_language(settings.get("language", DEFAULT_LANGUAGE))
        # Fichier mémorisé : gardé tant qu'aucun fichier n'est ouvert, pour
        # que la relecture ne soit pas effacée par le premier enregistrement.
        self._remembered = settings.get("last_file", "").strip()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.update_title()
        self.save_settings()
        if self.autoload:
            self.load_remembered()

    # -- construction de l'interface ------------------------------------

    def _build(self) -> None:
        style = ttk.Style(self)
        style.configure("Treeview", rowheight=24)
        style.configure("Hint.TLabel", foreground="#555")

        toolbar = ttk.Frame(self, padding=(8, 8, 8, 4))
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text=tr("button.open"), command=self.open_file).pack(
            side="left"
        )
        ttk.Button(toolbar, text=tr("button.save"), command=self.save_in_place).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(toolbar, text=tr("button.save_as"), command=self.save_as).pack(
            side="left", padx=(6, 0)
        )
        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(toolbar, text=tr("label.profile")).pack(side="left")
        self.profile_map: dict[str, int] = {}
        self.profile_var = tk.StringVar(value=tr("profile.custom"))
        self.profile_box = ttk.Combobox(
            toolbar,
            textvariable=self.profile_var,
            values=(tr("profile.custom"),),
            state="readonly",
            width=18,
        )
        self.profile_box.pack(side="left", padx=(4, 10))
        self.profile_box.bind("<<ComboboxSelected>>", lambda event: self.on_profile())
        ttk.Label(toolbar, text=tr("label.xuid")).pack(side="left")
        self.xuid_var = tk.StringVar()
        self.xuid_entry = ttk.Entry(toolbar, textvariable=self.xuid_var, width=22)
        self.xuid_entry.pack(side="left", padx=(4, 0))
        ttk.Label(
            toolbar,
            text=tr("label.xuid_hint"),
            style="Hint.TLabel",
        ).pack(side="left", padx=(6, 0))

        self.language_var = tk.StringVar(value=LANGUAGE_NAMES[self.language])
        self.language_box = ttk.Combobox(
            toolbar,
            textvariable=self.language_var,
            values=tuple(LANGUAGE_NAMES.values()),
            state="readonly",
            width=10,
        )
        self.language_box.pack(side="right")
        self.language_box.bind("<<ComboboxSelected>>", lambda event: self.on_language())
        ttk.Label(toolbar, text=tr("label.language")).pack(
            side="right", padx=(10, 4)
        )

        search = ttk.Frame(self, padding=(8, 0, 8, 6))
        search.pack(fill="x")
        ttk.Label(search, text=tr("label.filter")).pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self.refresh_rows())
        ttk.Entry(search, textvariable=self.filter_var).pack(
            side="left", fill="x", expand=True, padx=(4, 6)
        )
        ttk.Button(
            search, text=tr("button.clear"), command=lambda: self.filter_var.set("")
        ).pack(side="left")
        self.count_var = tk.StringVar(value=tr("status.no_file"))
        ttk.Label(
            search, textvariable=self.count_var, style="Hint.TLabel", anchor="e",
            width=30,
        ).pack(side="left", padx=(8, 0))

        table = ttk.Frame(self, padding=(8, 0, 8, 0))
        table.pack(fill="both", expand=True)
        columns = ("id", "name", "type", "value")
        self.tree = ttk.Treeview(
            table, columns=columns, show="headings", selectmode="browse"
        )
        headings = {
            "id": (tr("tree.id"), 90, "center", False),
            "name": (tr("tree.names"), 460, "w", True),
            "type": (tr("tree.type"), 80, "center", False),
            "value": (tr("tree.value"), 150, "e", False),
        }
        for key, (text, width, anchor, stretch) in headings.items():
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor=anchor, stretch=stretch)
        self.tree.tag_configure("odd", background="#f4f6f8")
        yscroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        edit = ttk.LabelFrame(self, text=tr("label.frame_edit"), padding=(8, 6))
        edit.pack(fill="x", padx=8, pady=(6, 4))
        ttk.Label(edit, text=tr("label.id_or_name")).grid(row=0, column=0, sticky="w")
        self.id_var = tk.StringVar()
        ttk.Entry(edit, textvariable=self.id_var, width=26).grid(
            row=0, column=1, sticky="w", padx=(4, 12)
        )
        ttk.Label(edit, text=tr("label.type")).grid(row=0, column=2, sticky="w")
        self.type_var = tk.StringVar(value=tr("type.auto"))
        ttk.Combobox(
            edit,
            textvariable=self.type_var,
            values=type_values(),
            state="readonly",
            width=10,
        ).grid(row=0, column=3, sticky="w", padx=(4, 12))
        ttk.Label(edit, text=tr("label.value")).grid(row=0, column=4, sticky="w")
        self.value_var = tk.StringVar()
        self.value_entry = ttk.Entry(edit, textvariable=self.value_var, width=20)
        self.value_entry.grid(row=0, column=5, sticky="w", padx=(4, 12))
        self.value_entry.bind("<Return>", lambda event: self.apply_edit(add=False))
        self.apply_button = ttk.Button(
            edit, text=tr("button.apply"), command=lambda: self.apply_edit(add=False)
        )
        self.apply_button.grid(row=0, column=6, padx=(0, 6))
        self.add_button = ttk.Button(
            edit, text=tr("button.add"), command=lambda: self.apply_edit(add=True)
        )
        self.add_button.grid(row=0, column=7)
        ttk.Label(
            edit,
            text=tr("hint.edit"),
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=8, sticky="w", pady=(6, 0))

        self.status_var = tk.StringVar(value=tr("status.no_file"))
        ttk.Label(
            self,
            textvariable=self.status_var,
            anchor="w",
            padding=(10, 5),
            relief="sunken",
            style="Hint.TLabel",
        ).pack(fill="x", side="bottom")

        self.bind("<Control-o>", lambda event: self.open_file())
        self.bind("<Control-s>", lambda event: self.save_in_place())
        self.bind("<Control-Shift-S>", lambda event: self.save_as())

    # -- état ------------------------------------------------------------

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def update_title(self) -> None:
        name = self.file_path.name if self.file_path else tr("title.no_file")
        mark = " *" if self.dirty else ""
        self.title(f"{tr('app.name')} — {name}{mark}")

    def on_profile(self) -> None:
        """Applique le profil choisi : son XUID remplit le champ."""
        xuid = self.profile_map.get(self.profile_var.get())
        if xuid is None:
            # « Custom… » : le XUID se saisit à la main.
            self.xuid_entry.state(["!readonly"])
            self.xuid_entry.focus_set()
            return
        self.xuid_var.set(str(xuid))
        self.xuid_entry.state(["readonly"])

    def reset_profiles(self, path: Path | None) -> None:
        """Remplit la liste des profils trouvés à côté du fichier ouvert."""
        self.profile_map.clear()
        custom = tr("profile.custom")
        labels = [custom]
        folder = find_profiles_folder(path) if path is not None else None
        if folder is not None:
            for label, xuid in read_identities(folder):
                key = label if label not in self.profile_map else f"{label} ({xuid})"
                self.profile_map[key] = xuid
                labels.append(key)
        self.profile_box.configure(values=labels)

    def sync_profile(self) -> None:
        """Sélectionne le profil dont le XUID est celui du champ XUID."""
        try:
            xuid = parse_xuid(self.xuid_var.get())
        except StorageError:
            xuid = None
        for label, value in self.profile_map.items():
            if xuid is not None and value == xuid:
                self.profile_var.set(label)
                self.xuid_entry.state(["readonly"])
                return
        self.profile_var.set(tr("profile.custom"))
        self.xuid_entry.state(["!readonly"])

    def save_settings(self) -> None:
        """Mémorise la langue et le fichier courant dans config.ini."""
        if not self.persist_config:
            return
        settings = {"language": self.language}
        if self.file_path is not None:
            self._remembered = str(self.file_path)
        # Sans fichier ouvert, conserver celui mémorisé au démarrage.
        if self._remembered:
            settings["last_file"] = self._remembered
        write_settings(settings)

    def load_remembered(self) -> None:
        """Propose de rouvrir le dernier fichier mémorisé dans config.ini."""
        if not self._remembered:
            return
        candidate = Path(self._remembered)
        if not candidate.exists():
            return
        if not messagebox.askyesno(
            tr("dialog.reopen"),
            tr("body.reopen", path=candidate),
        ):
            return
        self.load_file(candidate)

    def on_language(self) -> None:
        """Applique la langue choisie, la mémorise et reconstruit les textes."""
        chosen = self.language_var.get()
        code = next(
            (key for key, name in LANGUAGE_NAMES.items() if name == chosen),
            DEFAULT_LANGUAGE,
        )
        if code == self.language:
            return
        self.language = set_language(code)
        self.save_settings()
        self.rebuild_ui()

    def rebuild_ui(self) -> None:
        """Reconstruit les widgets avec les textes de la nouvelle langue."""
        selected = None
        if self.tree.selection():
            selected = self._rows.get(self.tree.selection()[0])
        filter_text = self.filter_var.get()
        xuid_text = self.xuid_var.get()
        for child in self.winfo_children():
            child.destroy()
        self._build()
        self.filter_var.set(filter_text)
        self.xuid_var.set(xuid_text)
        self.reset_profiles(self.file_path)
        if self.storage is not None:
            self.sync_profile()
        self.refresh_rows(select=selected)
        self.update_title()
        if self.storage is not None:
            self.set_status(self.describe_loaded())
        if selected is not None:
            self.on_select()

    def describe_loaded(self) -> str:
        """Résume le fichier chargé : hash, blocs nuls et format."""
        if self.storage is None:
            return tr("status.no_file")
        notes: list[str] = []
        if self.storage.packaged:
            if self.storage.xuid is None:
                notes.append(tr("status.hash_not_checked"))
            else:
                notes.append(tr("status.hash_checked"))
        placeholders = sum(
            1 for item in self.storage.items if isinstance(item, NullItem)
        )
        if placeholders:
            notes.append(tr("status.nulled", count=placeholders))
        if self.fmt == "packaged":
            notes.append(tr("status.packaged_format"))
        else:
            notes.append(tr("status.raw_format"))
        return " ".join(notes)

    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        return messagebox.askyesno(
            tr("dialog.unsaved"),
            tr("body.unsaved"),
        )

    # -- ouverture --------------------------------------------------------

    def open_file(self) -> None:
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(
            title=tr("dialog.open_title"),
            filetypes=(
                (tr("filetype.player_storage"), "*.dat"),
                (tr("filetype.all"), "*.*"),
            ),
        )
        if path:
            self.load_file(Path(path))

    @staticmethod
    def resolve_dat(path: Path) -> Path:
        """Si le chemin est un dossier PlayerStorage.dat, prend le fichier qu'il contient."""
        if path.is_file():
            return path
        if path.is_dir():
            inner = path / path.name
            if inner.is_file():
                return inner
            candidates = sorted(path.glob("*.dat"))
            if len(candidates) == 1:
                return candidates[0]
        raise StorageError(tr("body.no_dat", path=path))

    def load_file(self, path: Path) -> None:
        try:
            path = self.resolve_dat(path)
        except StorageError as exc:
            messagebox.showerror(tr("dialog.read_failed"), str(exc))
            return
        try:
            xuid = parse_xuid(self.xuid_var.get())
        except StorageError as exc:
            messagebox.showerror(tr("dialog.bad_xuid"), str(exc))
            return
        try:
            storage = load_storage(str(path), "auto", xuid)
        except HashError:
            messagebox.showerror(tr("dialog.read_failed"), tr("body.hash_error"))
            return
        except (StorageError, LzoError, OSError, ValueError) as exc:
            messagebox.showerror(tr("dialog.read_failed"), str(exc))
            return

        self.storage = storage
        self.file_path = path
        self.fmt = "packaged" if storage.packaged else "raw"
        self.loaded_xuid = storage.xuid
        self.dirty = False
        if storage.xuid is not None:
            self.xuid_var.set(str(storage.xuid))
        self.id_var.set("")
        self.value_var.set("")
        self.refresh_rows()
        self.update_title()
        self.reset_profiles(self.file_path)
        self.sync_profile()
        self.save_settings()
        self.set_status(self.describe_loaded())

    # -- affichage --------------------------------------------------------

    @staticmethod
    def row_values(item: object) -> tuple[str, str, str, str]:
        if isinstance(item, BoolItem):
            kind = "bool"
            value = "true" if item.value else "false"
            entry_id = item.id
        elif isinstance(item, Entry):
            kind = "float" if item.dtype == TYPE_FLOAT else "int"
            value = format_entry_value(item)
            entry_id = item.id
        else:  # ne devrait pas arriver : les blocs nuls sont masqués
            return ("", "", "", "")
        return (f"0x{entry_id:04X}", names_for(entry_id), kind, value)

    def refresh_rows(self, select: object | None = None) -> None:
        if self.storage is None:
            self.tree.delete(*self.tree.get_children())
            self._rows.clear()
            self.count_var.set(tr("status.no_file"))
            return

        current = None
        if self.tree.selection():
            current = self._rows.get(self.tree.selection()[0])
        keep = select if select is not None else current
        self.tree.delete(*self.tree.get_children())
        self._rows.clear()

        needle = self.filter_var.get().strip().lower()
        items = [item for item in self.storage.items if not isinstance(item, NullItem)]
        items.sort(key=lambda item: (item.id, item.dtype))
        shown = 0
        for index, item in enumerate(items):
            values = self.row_values(item)
            haystack = (
                f"{values[0]} {item.id} {values[1]} {values[2]} {values[3]}".lower()
            )
            if needle and needle not in haystack:
                continue
            iid = f"e{index}"
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=values,
                tags=("odd",) if shown % 2 else (),
            )
            self._rows[iid] = item
            shown += 1
        self.count_var.set(tr("status.count", shown=shown, total=len(items)))

        if keep is not None:
            for iid, item in self._rows.items():
                if item is keep:
                    self.tree.selection_set(iid)
                    self.tree.see(iid)
                    break

    def on_select(self, _event: object = None) -> None:
        selection = self.tree.selection()
        item = self._rows.get(selection[0]) if selection else None
        if item is None:
            return
        if isinstance(item, BoolItem):
            self.id_var.set(f"0x{item.id:04X}")
            self.value_var.set("true" if item.value else "false")
            self.apply_button.state(["disabled"])
            self.add_button.state(["disabled"])
            self.set_status(tr("status.bool_selected"))
            return
        if isinstance(item, Entry):
            self.id_var.set(f"0x{item.id:04X}")
            self.type_var.set(
                tr("type.float") if item.dtype == TYPE_FLOAT else tr("type.int")
            )
            self.value_var.set(format_entry_value(item))
            self.apply_button.state(["!disabled"])
            self.add_button.state(["!disabled"])
            self.set_status(
                tr("status.selected", id=item.id, name=names_for(item.id))
            )

    # -- édition ----------------------------------------------------------

    def apply_edit(self, add: bool) -> None:
        if self.storage is None:
            messagebox.showinfo(tr("dialog.no_file"), tr("body.open_first"))
            return
        try:
            entry_id = resolve_id(self.id_var.get())
        except StorageError as exc:
            messagebox.showerror(tr("dialog.bad_id"), str(exc))
            return
        if not 0 <= entry_id <= 0xFFFFFFFF:
            messagebox.showerror(tr("dialog.bad_id"), tr("body.bad_id_range"))
            return
        forced = type_code(self.type_var.get())
        try:
            dtype, value = parse_value(self.value_var.get(), forced)
        except StorageError as exc:
            messagebox.showerror(tr("dialog.bad_value"), str(exc))
            return

        if any(
            isinstance(item, BoolItem) and item.id == entry_id
            for item in self.storage.items
        ):
            messagebox.showerror(
                tr("dialog.readonly"),
                tr("body.bool_readonly", id=entry_id),
            )
            return

        selected = self.tree.selection()
        chosen = self._rows.get(selected[0]) if selected else None
        target = (
            chosen
            if isinstance(chosen, Entry) and chosen.id == entry_id
            else self.storage.find(entry_id)
        )

        if target is None:
            if not add:
                messagebox.showinfo(
                    tr("dialog.missing"),
                    tr("body.missing_entry", id=entry_id),
                )
                return
            target = Entry(entry_id, dtype, value, 2, 0)
            self.storage.items.append(target)
            action = tr("status.added", id=entry_id, value=format_entry_value(target))
        else:
            if add:
                messagebox.showinfo(
                    tr("dialog.existing"),
                    tr("body.existing_entry", id=entry_id),
                )
                return
            action = tr(
                "status.modified", id=entry_id, value=format_entry_value(target)
            )
            target.dtype = dtype
            target.value = value
            action = tr(
                "status.modified", id=entry_id, value=format_entry_value(target)
            )

        self.dirty = True
        self.refresh_rows(select=target)
        self.update_title()
        self.set_status(action)

    # -- écriture ---------------------------------------------------------

    def serialize(self) -> tuple[bytes, int | None] | None:
        """Construit les octets à écrire ; None si l'utilisateur a annulé."""
        if self.storage is None:
            raise StorageError(tr("body.open_first"))
        xuid = parse_xuid(self.xuid_var.get())
        if self.fmt == "packaged":
            if xuid is None:
                raise StorageError(tr("body.xuid_required"))
            if self.loaded_xuid is not None and xuid != self.loaded_xuid:
                if not messagebox.askyesno(
                    tr("dialog.xuid_differs"),
                    tr("body.xuid_differs", entered=xuid, loaded=self.loaded_xuid),
                ):
                    return None
            return self.storage.to_packaged(xuid), xuid
        return self.storage.to_raw(), xuid

    def write_file(self, path: Path) -> None:
        if self.storage is None:
            messagebox.showinfo(tr("dialog.no_file"), tr("body.open_first"))
            return
        try:
            result = self.serialize()
        except StorageError as exc:
            messagebox.showerror(tr("dialog.write_failed"), str(exc))
            return
        if result is None:
            self.set_status(tr("body.cancelled"))
            return
        data, xuid = result

        tmp = path.with_name(path.name + ".tmp")
        backup = path.with_name(path.name + ".bak")
        made_backup = False
        try:
            tmp.write_bytes(data)
            if path.exists():
                shutil.copy2(path, backup)
                made_backup = True
            os.replace(tmp, path)
        except OSError as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            messagebox.showerror(
                tr("dialog.write_failed"),
                tr("body.write_refused", error=exc),
            )
            return

        # Relire ce qui vient d'être écrit : contrôle du format et du SHA-1.
        try:
            storage = load_storage(str(path), "auto", xuid)
        except (StorageError, LzoError, HashError, ValueError) as exc:
            backup_note = (
                tr("body.backup_exists", name=backup.name) if made_backup else ""
            )
            messagebox.showwarning(
                tr("dialog.verify"),
                tr("body.verify_failed", error=exc) + backup_note,
            )
            return

        self.storage = storage
        self.file_path = path
        self.fmt = "packaged" if storage.packaged else "raw"
        self.loaded_xuid = storage.xuid
        self.dirty = False
        if storage.xuid is not None:
            self.xuid_var.set(str(storage.xuid))
        self.refresh_rows()
        self.update_title()
        self.reset_profiles(self.file_path)
        self.sync_profile()
        self.save_settings()
        note = tr("status.backup_note", name=backup.name) if made_backup else ""
        self.set_status(tr("status.written", path=path, note=note))

    def save_in_place(self) -> None:
        if self.storage is None or self.file_path is None:
            messagebox.showinfo(tr("dialog.no_file"), tr("body.open_first"))
            return
        if not self.dirty:
            self.set_status(tr("status.no_change"))
            return
        path = self.file_path
        if not messagebox.askyesno(
            tr("dialog.overwrite"),
            tr("body.overwrite_in_place", name=path.name),
        ):
            return
        self.write_file(path)

    def save_as(self) -> None:
        if self.storage is None or self.file_path is None:
            messagebox.showinfo(tr("dialog.no_file"), tr("body.open_first"))
            return
        path = filedialog.asksaveasfilename(
            title=tr("dialog.save_as_title"),
            initialdir=str(self.file_path.parent),
            initialfile=self.file_path.name + ".edited",
            defaultextension=".dat",
            filetypes=(
                (tr("filetype.player_storage"), "*.dat"),
                (tr("filetype.all"), "*.*"),
            ),
        )
        if not path:
            return
        target = Path(path)
        if target.exists() and not messagebox.askyesno(
            tr("dialog.replace"),
            tr("body.replace_ask", name=target.name),
        ):
            return
        self.write_file(target)

    # -- fermeture --------------------------------------------------------

    def on_close(self) -> None:
        if self.confirm_discard():
            self.destroy()


def enable_dpi_awareness() -> None:
    """Évite une fenêtre floue sur un écran à mise à l'échelle Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def _self_test_body(lines: list[str]) -> None:
    """Rejoue le parcours complet : lecture, édition, écriture, relecture."""
    xuid = 2533274790395904
    raw_bool = b"\x01" + (0x0ABC).to_bytes(4, "big") + b"\x00" + b"\x01"
    storage = Storage()
    storage.items = [
        Entry(0x020F, TYPE_INT, 420, 2, 0),
        Entry(0x02B, TYPE_FLOAT, 1.5, 2, 0),
        BoolItem(0x0ABC, 1, True, raw_bool),
    ]
    work = Path(tempfile.mkdtemp(prefix="gow3_selftest_"))
    packaged_path = work / "packaged.dat"
    packaged_path.write_bytes(storage.to_packaged(xuid))
    raw_path = work / "raw.dat"
    raw_path.write_bytes(storage.to_raw())

    dialogs = (
        messagebox.showerror,
        messagebox.showinfo,
        messagebox.showwarning,
        messagebox.askyesno,
    )

    def unexpected(*args: object, **kwargs: object) -> None:
        raise RuntimeError(f"dialogue inattendu : {args}")

    messagebox.showerror = unexpected
    messagebox.showinfo = unexpected
    messagebox.showwarning = unexpected
    messagebox.askyesno = lambda *args, **kwargs: True
    app: StatsEditor | None = None
    app2: StatsEditor | None = None
    try:
        app = StatsEditor()
        app.withdraw()
        app.xuid_var.set(str(xuid))
        app.load_file(packaged_path)
        assert len(app._rows) == 3, app._rows
        assert app.fmt == "packaged"
        assert not app.dirty

        app.id_var.set("0x020F")
        app.value_var.set("1234")
        app.type_var.set(tr("type.int"))
        app.apply_edit(add=False)
        assert app.dirty
        app.write_file(packaged_path)
        assert not app.dirty
        reread = load_storage(str(packaged_path), "packaged", xuid)
        assert reread.find(0x020F).value == 1234
        assert abs(reread.find(0x02B).value - 1.5) < 1e-6
        bools = [item for item in reread.items if isinstance(item, BoolItem)]
        assert len(bools) == 1 and bools[0].value is True
        lines.append("compressé : lecture, édition, écriture, SHA-1 OK")

        app.id_var.set("0x0A11")
        app.value_var.set("7.25")
        app.type_var.set(tr("type.float"))
        app.apply_edit(add=True)
        app.write_file(packaged_path)
        reread = load_storage(str(packaged_path), "packaged", xuid)
        assert abs(reread.find(0x0A11).value - 7.25) < 1e-6
        lines.append("ajout d'une entrée : OK")

        app.id_var.set("0x0ABC")
        app.value_var.set("0")
        app.type_var.set(tr("type.int"))
        try:
            app.apply_edit(add=False)
        except RuntimeError:
            lines.append("booléen : modification refusée, OK")
        else:
            raise AssertionError("le booléen aurait dû être refusé")

        app2 = StatsEditor()
        app2.withdraw()
        app2.load_file(raw_path)
        assert app2.fmt == "raw"
        app2.id_var.set("0x02B")
        app2.value_var.set("3.75")
        app2.type_var.set(tr("type.float"))
        app2.apply_edit(add=False)
        app2.write_file(raw_path)
        raw_now = load_storage(str(raw_path), "raw", None)
        assert abs(raw_now.find(0x02B).value - 3.75) < 1e-6
        lines.append("brut : lecture, édition, écriture OK")
        _self_test_ui(lines)
    finally:
        (
            messagebox.showerror,
            messagebox.showinfo,
            messagebox.showwarning,
            messagebox.askyesno,
        ) = dialogs
        if app is not None:
            app.destroy()
        if app2 is not None:
            app2.destroy()


def _self_test_ui(lines: list[str]) -> None:
    """Vérifie la bascule de langue et la relecture du dernier fichier.

    La fenêtre est créée puis retirée : aucun affichage, mais les widgets
    existent réellement et leurs textes sont ceux de la langue courante.
    config.ini est redirigé vers un dossier temporaire, donc les vrais
    réglages de l'utilisateur ne sont ni lus ni modifiés.
    """
    global CONFIG_DIR, CONFIG_FILE
    saved = (CONFIG_DIR, CONFIG_FILE)
    work = Path(tempfile.mkdtemp(prefix="gow3_config_"))
    CONFIG_DIR = work / "JMD" / "CogboxGears3StatsManager"
    CONFIG_FILE = CONFIG_DIR / "config.ini"
    autoload = StatsEditor.autoload
    persist = StatsEditor.persist_config
    app: StatsEditor | None = None
    try:
        xuid = 2533274790395904
        storage = Storage()
        storage.items = [Entry(0x020F, TYPE_INT, 420, 2, 0)]
        remembered = work / "remembered.dat"
        remembered.write_bytes(storage.to_packaged(xuid))
        write_settings({"language": "fr", "last_file": str(remembered)})

        StatsEditor.autoload = True
        StatsEditor.persist_config = True
        app = StatsEditor()
        app.withdraw()

        # Première fenêtre : config.ini fournit la langue et le fichier.
        assert app.file_path == remembered, app.file_path
        assert app.fmt == "packaged"
        assert app.language == "fr"
        assert len(app._rows) == 1, app._rows
        assert "Éditeur" in app.title(), app.title()
        assert app.apply_button.cget("text") == "Appliquer"
        assert app.tree.heading("name")["text"] == "Noms"
        assert app.status_var.get() == " ".join(
            (tr("status.hash_not_checked"), tr("status.packaged_format"))
        ), app.status_var.get()
        lines.append("config : langue et dernier fichier relus au démarrage, OK")

        # Bascule de langue sur la fenêtre : textes reconstruits, fichier gardé.
        app.language_var.set("Español")
        app.on_language()
        assert app.language == "es"
        assert app.apply_button.cget("text") == "Aplicar"
        assert app.tree.heading("value")["text"] == "Valor"
        assert app.count_var.get() == tr("status.count", shown=1, total=1)
        assert read_settings() == {"language": "es", "last_file": str(remembered)}
        assert len(app._rows) == 1

        app.language_var.set("English")
        app.on_language()
        assert app.language == "en"
        assert app.apply_button.cget("text") == "Apply"
        assert app.tree.heading("name")["text"] == "Names"
        assert read_settings()["language"] == "en"
        lines.append("interface : bascule fr → es → en des textes, fichier conservé, OK")

        # Seconde fenêtre : la langue changée et le fichier sont relus.
        again = StatsEditor()
        again.withdraw()
        try:
            assert again.language == "en"
            assert again.file_path == remembered
            assert again.apply_button.cget("text") == "Apply"
        finally:
            again.destroy()
        lines.append("config : langue changée et fichier relus par une nouvelle fenêtre, OK")

        # Proposition refusée : aucun fichier chargé, chemin conservé.
        ask = messagebox.askyesno
        messagebox.askyesno = lambda *args, **kwargs: False
        try:
            declined = StatsEditor()
            declined.withdraw()
            try:
                assert declined.storage is None
                assert declined.file_path is None
                assert read_settings()["last_file"] == str(remembered)
            finally:
                declined.destroy()
        finally:
            messagebox.askyesno = ask
        lines.append(
            "config : proposition refusée, aucun fichier chargé, chemin conservé, OK"
        )
    finally:
        StatsEditor.autoload = autoload
        StatsEditor.persist_config = persist
        if app is not None:
            app.destroy()
        CONFIG_DIR, CONFIG_FILE = saved


def self_test(report: Path) -> int:
    """Vérifie l'exécutable sans fenêtre visible et écrit le résultat."""
    autoload = StatsEditor.autoload
    persist_config = StatsEditor.persist_config
    StatsEditor.autoload = False
    StatsEditor.persist_config = False
    lines: list[str] = []
    try:
        _self_test_body(lines)
        lines.append("OK")
        code = 0
    except BaseException as exc:  # noqa: BLE001 - tout échec doit être rapporté
        lines.append(f"ÉCHEC : {exc!r}")
        code = 1
    finally:
        StatsEditor.autoload = autoload
        StatsEditor.persist_config = persist_config
    try:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        return 1
    return code


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == "--self-test":
        report = (
            Path(arguments[1])
            if len(arguments) > 1
            else Path(tempfile.gettempdir()) / "gow3_selftest.txt"
        )
        return self_test(report)
    enable_dpi_awareness()
    app = StatsEditor()
    if arguments:
        candidate = Path(arguments[0])
        if candidate.exists():
            app.load_file(candidate)
        else:
            app.set_status(tr("status.file_missing", path=candidate))
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
