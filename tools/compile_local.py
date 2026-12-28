from pathlib import Path
import py_compile

root = Path(__file__).resolve().parents[1]
target = root / "build" / "app"
target.mkdir(parents=True, exist_ok=True)
for name in ("desktop","token_store","artwork","control","devices","server","service","ui_text"):
    py_compile.compile(str(root / (name + ".py")), str(target / (name + ".pyc")), doraise=True)
