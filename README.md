# SIC Studio

SIC Studio is a Windows desktop assembler for SIC and SIC/XE assembly programs.

## Features

- Assemble standard SIC programs or SIC/XE programs.
- Inspect the symbol table, listing, object code, H/T/M/E records, and pass details.
- Export an assembly listing or object records from the File menu.
- Edit source with line numbers and syntax highlighting.

The target defaults to **SIC**. Choose **SIC/XE** in the toolbar for format 1–4 instructions, immediate and indirect operands, base/PC-relative addressing, and modification records.

## Run from source

Requires Python 3.14 and the packages in `requirements.txt`.

```powershell
python -m pip install -r requirements.txt
python main.py
```

## Build a Windows release package

Run this from PowerShell on Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_release.ps1
```

The first run creates a local `.venv`, installs the pinned build dependencies, and bundles the app. The distributable ZIP is written to `release/` and contains the application folder; extract it and launch `SIC Studio.exe`.

## Create a GitHub release

After committing the release files, create and push a version tag, then create a GitHub release for that tag and upload the ZIP from `release/`:

```powershell
git tag -a v1.0.0 -m "SIC Studio 1.0.0"
git push origin v1.0.0
```

## Release version

See [`VERSION`](VERSION).
