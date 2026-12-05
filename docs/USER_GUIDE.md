# User Guide

This guide covers the Dune: Awakening single-player save editor prototype. The GitHub repository currently contains documentation only; the app source and executable are not published here.

## Before you start

1. Close Dune: Awakening.
2. Keep a separate copy of the complete save folder before making changes.
3. If you are editing a modded save, keep the required mods installed. Items from WPS/NBS-related mods may be unsafe to load if their required mods are missing.
4. Use a Windows build of the editor. The standalone executable does not require Python; running the source does.

The save folder is normally under:

```text
%LOCALAPPDATA%\DuneSandbox\Saved\Cloud\PlayerClientStorage\FLS_retail\<account-id>
```

Select the folder containing `game.db`, not the `game.db` file itself.

## Recommended workflow

1. Start the editor and choose **Open save folder**.
2. Confirm the character name and save path shown near the top of the window.
3. Prefer **Save as copy**. Choose a destination outside the active save folder. The editor copies the complete folder, creates a pre-edit database backup in that copy, and switches to editing the copy.
4. Make a small change first. Check it in the editor before saving.
5. Use **Save changes** only when you intend to write to the folder currently shown. The editor asks for confirmation, checks for external changes, validates the database, and creates a timestamped backup before replacing `game.db`.
6. Keep the backup until you have confirmed the save works in-game.

### Important: a copy is not the game's active save

**Save as copy** leaves the original folder untouched, but Dune: Awakening continues to use its original cloud save location. The game will not automatically load the copied folder. The editor does not install or activate the copy in the game. Do not move or replace save files unless you understand the game's save and cloud-sync behavior and have another backup.

## Inventory

The Inventory tab lets you search readable item names and internal template IDs and filter by Character, Base, or Vehicle category.

- **Edit quantity** changes the selected stack.
- **Edit durability** is available only for items with a recognized durability structure.
- **Add item** clones a non-container item template already present in the save. Choose a destination inventory and quantity.
- **Remove item** deletes the selected eligible item from its inventory. Container items are not supported for removal.

Item volume and all game-specific item restrictions are not fully modeled. A stack accepted by the editor may still be invalid or over capacity in-game. Review edited inventory in-game before relying on it.

SolarisCoin appears as an inventory item and can be edited like a stack.

## Character

- **Faction reputation** edits the selected faction's stored integer reputation.
- **Building sets** and **buildable pieces** can be added or removed by exact internal asset ID.

The editor does not verify progression IDs against the game's asset catalog. Invalid IDs may be ignored by the game. Story-node progression is not edited.

## Vehicles and base

- The World tab lists vehicles identified as owned, recovered, or backed up for the character, along with installed module templates.
- Vehicle module binary stats are read-only.
- Base structures identified as belonging to the player's base can have their stored health edited.
- The game-specific maximum health for each structure is not known to the editor. Enter only a value you believe is valid.
- Recognized vehicle cargo appears in Inventory when the save contains the supported vehicle-module inventory records. Not every save has vehicle cargo in that format.

## Backups and restore

The editor creates timestamped `game.db.backup-*` files before a direct save. **Restore backup** accepts a backup from the active save folder, validates it, snapshots the current database, rechecks whether the current save changed, then restores atomically.

Restoring discards unsaved in-memory edits. It does not restore other files in the save folder; the full-folder backup created by **Save as copy** is separate.

## Mod compatibility

New items can only be created from templates already found in the save. The editor preserves the source template's stored stats and quality but cannot guarantee every mod's custom rules. Keep NBS Core and any relevant item mods installed for saves that contain their content. Do not remove mods from a save just because the editor can display the item's template name.

## Troubleshooting

| Issue | What to check |
|---|---|
| The editor cannot open the save | Choose the account folder containing `game.db`; confirm the file is not open or being synchronized by another process. |
| Unsupported format or missing-table message | The save may use a newer or different schema. Do not force the edit; keep an untouched backup and wait for editor support. |
| No items appear | Verify the correct character/save folder was selected and that the save includes the expected inventory data. |
| An item or unlock is not recognized in-game | Check the exact asset ID and ensure the mod that provides it is installed. |
| Windows warns about the executable | Unsigned prototype builds may trigger SmartScreen or antivirus warnings. Only run a build from a source you trust. |
| The original save changed outside the editor | Reload the save before saving or restoring. The editor intentionally blocks writes when it detects an external change. |

## Data safety notes

- Opening a save loads `game.db` into memory and does not write to disk.
- Writing is explicit; unsaved edits are discarded when the editor closes.
- Keep the game closed during save and restore operations.
- This prototype has no warranty. Always retain an independent backup.
