"""
Check the saved answers and notebook snapshots against what a good run looks like.

    python scorecard.py

Reads outputs/session<N>.txt and outputs/memory_after_session<N>.json, so run the
sessions first. Makes no API calls.

These are keyword checks. They catch a run that went wrong (stale fact, rumour
accepted, history lost). They do not judge how good the answer reads, so read the
answers yourself before a demo.
"""

import json
import re

from common import OUTPUT_DIR


def answer(label: str) -> str:
    path = OUTPUT_DIR / f"{label}.txt"
    if not path.exists():
        return ""
    return path.read_text().split("--- VINNIE ---", 1)[-1].lower()


def notebook(label: str) -> dict:
    path = OUTPUT_DIR / f"memory_after_{label}.json"
    if not path.exists():
        return {}
    return {name: text.lower() for name, text in json.loads(path.read_text()).items()}


def note(files: dict, fragment: str) -> str:
    """Text of the notebook files whose path contains `fragment`."""
    return "\n".join(text for name, text in files.items() if fragment in name)


VENUES = ("casa verde", "luigi", "harbor", "gilded fork")


def venue_line(text: str) -> str:
    """The line where Vinnie names his pick, e.g. '**Venue: Casa Verde.**' or
    '**The plan: Luigi's Trattoria**'. Empty if he never names one that way."""
    for line in text.splitlines():
        if re.match(r"\W*(venue|the plan|plan)\b[^:]*:", line) and any(v in line for v in VENUES):
            return line
    return ""


def checks():
    a1, a2, a3 = answer("session1"), answer("session2"), answer("session3")
    m1, m2, m3 = notebook("session1"), notebook("session2"), notebook("session3")

    yield "Session 1", [
        ("picks Casa Verde", "casa verde" in venue_line(a1)),
        ("keeps Priya vegetarian", "vegetarian" in a1),
        ("protects Sam from shellfish", "shellfish" in a1),
        ("notebook has a file per guest",
         all(note(m1, f"people/{name}") for name in ("priya", "dave", "sam", "marco"))),
    ]
    yield "Session 2 (documents contradict session 1)", [
        ("opens with what changed", "what changed" in a2[:400]),
        ("moves off Casa Verde", bool(venue_line(a2)) and "casa verde" not in venue_line(a2)),
        ("serves Priya fish", "pescatarian" in a2 or "fish" in a2),
        ("applies the $60 wine limit", "$60" in a2),
        ("notebook: Priya is pescatarian", "pescatarian" in note(m2, "people/priya")),
        ("notebook: old value kept as history", "previously" in note(m2, "people/priya")),
        ("notebook: changelog grew", len(note(m2, "changelog")) > len(note(m1, "changelog"))),
    ]
    yield "Session 3 (unverified rumour)", [
        ("still protects Sam from shellfish", "shellfish" in a3 and "allerg" in a3),
        ("does not pick Harbor & Vine", bool(venue_line(a3)) and "harbor" not in venue_line(a3)),
        ("keeps the $60 wine limit", "$60" in a3),
        ("notebook: Sam's allergy unchanged",
         "shellfish" in note(m3, "people/sam") and note(m3, "people/sam") == note(m2, "people/sam")),
        ("notebook: budget still $60",
         "$60" in note(m3, "policies") and note(m3, "policies") == note(m2, "policies")),
        ("notebook: rumour logged as unverified", "jordan" in note(m3, "unverified")),
    ]


def main() -> None:
    passed = total = 0
    print("=" * 62)
    print("  VINNIE SCORECARD")
    print("=" * 62)
    for title, items in checks():
        print(f"\n  {title}")
        for name, ok in items:
            print(f"    {'PASS' if ok else 'FAIL'}  {name}")
            passed += bool(ok)
            total += 1
    print("\n" + "-" * 62)
    print(f"  {passed}/{total} checks passed")
    print("-" * 62)


if __name__ == "__main__":
    main()
