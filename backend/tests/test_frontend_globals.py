"""Bir rolga yuklanadigan skriptlar umumiy global maydonni bo'lishadi: takroriy nom butun faylni ishdan chiqaradi."""
import re
from collections import Counter
from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "frontend" / "js"


def test_no_duplicate_globals_per_role():
    app = (JS / "app.js").read_text(encoding="utf-8")
    block = re.search(r"const ROLE_SCRIPTS = \{(.*?)\n\};", app, re.S).group(1)
    roles = re.findall(r"(\w+): \[(.*?)\]", block)
    assert roles
    for role, items in roles:
        names = Counter()
        for script in ["icons", "core", "app", *re.findall(r'"(\w+)"', items)]:
            text = (JS / f"{script}.js").read_text(encoding="utf-8")
            names.update(re.findall(r"^(?:async\s+)?(?:const|let|class|function)\s+([A-Za-z_$][\w$]*)", text, re.M))
        assert not [n for n, c in names.items() if c > 1], role
