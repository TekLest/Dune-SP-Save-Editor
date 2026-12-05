# Developer Overview

This document describes the editor prototype. The GitHub repository currently publishes these documents only; source files and the executable are not included.

## Components

| File | Responsibility |
|---|---|
| `dune_save_editor.py` | Tkinter UI, in-memory database lifecycle, validation, copy/restore, and save coordination. |
| `save_format.py` | Decoder and encoder for the game's compressed SQLite container. |
| `save_data.py` | Narrow, parameterized SQLite helpers for inventory, durability, reputation, progression, vehicles, and base structures. |
| `test_save_format.py` | Container round-trip and malformed-input tests. |
| `test_save_data.py` | Focused tests for data edits and ownership checks. |
| `build-exe.ps1` | Windows PyInstaller one-file, windowed build. |
| `requirements-build.txt` | Pinned PyInstaller build dependency. |

## Save container

The editor supports the observed version-1 `game.db` container:

1. 4-byte little-endian format version (`1`).
2. 4-byte little-endian expected uncompressed byte count.
3. Zlib-compressed SQLite database bytes.

The decoder validates the header, decompressed length, compression stream, and SQLite signature. It applies a maximum accepted database size before decoding.

## Database lifecycle and write safety

1. Read the active `game.db` bytes and retain their SHA-256 digest.
2. Decode and deserialize the database into an in-memory SQLite connection.
3. Validate required tables/columns and run `PRAGMA integrity_check`.
4. Apply scoped data edits in memory; SQL values are parameterized and editable table names are allowlisted.
5. Before writing, confirm user intent and ensure the on-disk database still matches the originally opened hash.
6. Serialize and validate the edited SQLite database, encode the game container, and create a timestamped backup.
7. Write a temporary file in the same directory, flush it, and replace `game.db` atomically. Recheck the active file hash before replacement.

The copy workflow copies the complete save directory to a new destination, verifies the copied database and pre-edit backup, applies the in-memory changes there, and leaves the source folder untouched. Restore validates the selected backup and snapshots the current database before an atomic replacement.

## Data scope

- Inventories are selected through the character pawn, player-owned base entities, or recognized vehicle-module inventory records.
- New item stacks clone a non-container template already present in the save and advance the save's `items_id_sequencer`.
- Durability editing changes only recognized `FItemStackAndDurabilityStats` values and preserves other JSON fields.
- Faction reputation and building progression updates use targeted inserts, upserts, and deletes.
- Base health edits first verify that the selected structure is returned by the player's ownership query.
- Vehicle module `stats` and journey/story progression are opaque or binary and intentionally left unchanged.

The editor does not model every game invariant, including complete stack/volume constraints, valid progression asset IDs, and structure-specific maximum health. Changes are therefore best-effort and must be tested with backups.

## Run and test from source

Requires Windows, Python 3.11 or newer, and Tkinter:

```powershell
py -3 dune_save_editor.py
py -3 -m unittest -v
```

## Build the standalone Windows executable

Build on Windows for Windows; PyInstaller is not a cross-compiler. With the source tree available:

```powershell
python -m pip install -r .\requirements-build.txt
.\build-exe.ps1
```

The build produces `dist\DuneSaveEditor.exe` with Python and the required Tk/Tcl runtime bundled. The resulting executable is a single-file, windowed app. The save data is not bundled. The build is unsigned and may trigger a Windows reputation warning.

## Contribution checklist

- Keep all save transformations narrow and parameterized.
- Add a focused unit test for newly supported transformations or ownership boundaries.
- Do not rewrite unknown/modded stats or binary payloads.
- Run `python -m unittest -v` and `python -m py_compile dune_save_editor.py save_data.py save_format.py`.
- Test writes only against temporary copies; never use a user's active save as a test target.
