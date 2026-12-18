"""The glossary (CONTEXT.md) is the only vocabulary: no old name may creep back into code, UI, tests or the README.

Allowed on purpose: the frozen migrations (they record what the schema was), the migration test that builds the
old shape, and the throwaway spike (step 0), which predates the glossary.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = re.compile(r"\b(facts?|Facts?|fact_\w+|analytes?|Analytes?|read_a|read_b|readb|READ_A|auto_accepted|"
                 r"suppressed_duplicate|superseded|review_items|allowed_senders|reviewers?)\b")
ALLOW = {"tests/test_migration_0008.py", "tests/test_vocabulary.py"}
ALLOW_DIRS = ("migrations/", "tests/spike/", "ui/src/api/")  # ui/src/api is generated from the API, checked there


def _files():
    for base in ("careledger", "tests", "ui/src"):
        for p in (ROOT / base).rglob("*"):
            if p.suffix in (".py", ".ts", ".tsx", ".css") and "node_modules" not in p.parts:
                yield p
    yield ROOT / "README.md"


def test_no_old_names_left():
    found = []
    for p in _files():
        rel = p.relative_to(ROOT).as_posix()
        if rel in ALLOW or rel.startswith(ALLOW_DIRS):
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if "vocabulary: old name on purpose" in line:
                continue  # e.g. a test proving an old cache id is a miss
            for m in OLD.finditer(line):
                found.append(f"{rel}:{n}: {m.group(0)}")
    assert found == [], "\n".join(found[:40])


def test_every_class_the_ui_uses_is_styled():
    # Step 9's rename once changed className="fact-panel" in the components but not in the CSS: the review panel
    # and the timeline cards rendered unstyled, and no test noticed.
    css = " ".join(p.read_text(encoding="utf-8") for p in (ROOT / "ui" / "src").rglob("*.css"))
    defined = set(re.findall(r"\.([A-Za-z][\w-]*)", css))
    used = set()
    for p in (ROOT / "ui" / "src").rglob("*.tsx"):
        for lit in re.findall(r"className=\"([^\"]+)\"", p.read_text(encoding="utf-8")):
            used |= set(lit.split())
    structural = {"review", "shell", "timeline", "who"}  # page hooks that have never had a style of their own
    assert sorted(used - defined - structural) == []
