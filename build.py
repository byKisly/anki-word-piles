"""Build the Anki add-on using only the Python standard library."""
from pathlib import Path
import ast
import json
import zipfile

root = Path(__file__).resolve().parent
source = root / 'word_piles'
output = root / 'dist/Word_Piles_0.3.0.ankiaddon'
output.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(source.iterdir()):
        if path.name not in {"__init__.py","core.py","history.py","service.py","settings.py","ui.py","config.md","config.json","manifest.json"}:
            continue
        if path.suffix == '.py':
            ast.parse(path.read_text())
        if path.suffix == '.json':
            json.loads(path.read_text())
        archive.write(path, path.name)
    for name in ('README.md', 'README.ru.md', 'CHANGELOG.md', 'LICENSE'):
        archive.write(root / name, name)
with zipfile.ZipFile(output) as archive:
    assert archive.testzip() is None
    assert {'__init__.py', 'manifest.json'} <= set(archive.namelist())
print(output)
