# PyInstaller-Konfiguration – Financial Forensics Dashboard
# Build:    .venv\Scripts\pyinstaller desktop\FinForensics.spec --noconfirm
# Ausgabe: dist\FinForensics\FinForensics.exe

from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files, collect_submodules, copy_metadata,
)

ROOT = Path(SPECPATH).parent

datas = [
    # Streamlit führt diese Dateien als Quelltext aus
    (str(ROOT / "dashboard" / "app.py"), "dashboard"),
    (str(ROOT / "dashboard" / "backends.py"), "dashboard"),
    (str(ROOT / "dashboard" / "charts.py"), "dashboard"),
    (str(ROOT / "dashboard" / "query_builder.py"), "dashboard"),
    # Beispieldaten (synthetisch)
    (str(ROOT / "data" / "raw" / "transactions.csv"), "data/raw"),
    (str(ROOT / "data" / "raw" / "entities.csv"), "data/raw"),
]
datas += collect_data_files("streamlit")
datas += collect_data_files("altair")
# altair → Datendateien, die jsonschema zur Laufzeit liest
for pkg in ("jsonschema", "jsonschema_specifications", "rfc3987_syntax", "lark"):
    datas += collect_data_files(pkg)
datas += copy_metadata("streamlit")
datas += copy_metadata("neo4j")
datas += copy_metadata("pandas")
datas += copy_metadata("altair")

# Da die Dashboard-Dateien als Daten eingebunden sind, erkennt PyInstaller
# deren Importe nicht selbst; sie werden hier explizit angegeben.
hiddenimports = (
    collect_submodules("streamlit")
    + collect_submodules("neo4j")
    + collect_submodules("altair")
    + ["pandas", "webview", "webview.platforms.edgechromium", "clr"]
)

a = Analysis(
    [str(ROOT / "desktop" / "launcher.py")],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=[
        "tkinter", "matplotlib", "IPython", "jupyter", "jupyterlab",
        "notebook", "ipykernel", "pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FinForensics",
    console=False,          # kein Konsolenfenster
    icon=None,
    upx=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="FinForensics",
    upx=False,
)
