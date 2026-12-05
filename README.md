
sDune: Awakening Single-Player Save Editor

Documentation for a Windows desktop prototype that inspects and edits selected Dune: Awakening solo-save data.

> **This repository currently contains documentation only.** It does not include the editor source code or a downloadable executable. Do not expect to build or run the application from this repository alone.

## Documentation

- [User guide](docs/USER_GUIDE.md): safe setup, supported edits, backups, and troubleshooting.
- [Developer overview](docs/DEVELOPER_GUIDE.md): save format, architecture, safety model, tests, and packaging.

## Prototype capabilities

- Search character and owned-base inventories; inspect recognized vehicle cargo when present.
- Edit stack quantities and supported item durability; add templates already present in the save or remove eligible items.
- Edit faction reputation and building progression records.
- Inspect owned vehicles and edit health on structures recognized as part of the player's base.

The editor is an independent community project and is not affiliated with or endorsed by Funcom. It does not contact a server or modify game files until the user explicitly saves or restores.

## Safety first

Always close the game before editing. Use **Save as copy** where possible, keep a separate backup, and remember that a copied save folder is not automatically selected by the game. Modded items require their corresponding mods to remain installed. Read the [user guide](docs/USER_GUIDE.md) before making changes.

## License

See [LICENSE](LICENSE).
