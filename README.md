# GOW3 Stats Editor
<img width="1393" height="615" alt="image" src="https://github.com/user-attachments/assets/7eb2a467-6a4d-4457-bcb4-2a8cc0204e27" />

Stat editor for the Gears of War 3 `PlayerStorage.dat`.

## How to use

1. Open the exe
2. Load the PlayerStorage.dat
3. Select a profile XUID
4. Edit the Data ( /!\ Do not edit what you don't recognize )
    - Search and select an Entry
    - Edit the value down below
5. Save

## Files

- `src/gow3_stats_gui.py` — tkinter UI: open, edit, save. Language and last file are stored in `config.ini`.
- `src/gow3_playerstorage.py` — reads/writes PlayerStorage (LZO1X, SHA-1); also a CLI.
- `src/gow3_playerstorage_ids.py` — stat ID to name table.
- `src/gow3_i18n.py` — English, French and Spanish texts.

## Build

```
build.bat
```

The result is `dist\GOW3_Stats_Editor.exe`.

## Disclaimer

Use only with the official Cogbox repository: https://github.com/Shagg88/COGBox

Close Gears 3 before editing. The stats file is `\Gears3\user\B13EBABEBABEBABE\4D5308AB\00000001\PlayerStorage.dat`.

I am not the Cogbox developer. Back up your files before use.
