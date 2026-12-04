"""
Look inside Vinnie's notebook (the memory store).

    python inspect_memory.py                           # every file, in full
    python inspect_memory.py --diff session1 session2  # what changed between two snapshots
    python inspect_memory.py --history                 # audit trail: every write, newest first

Snapshots are written by run_session.py to outputs/memory_after_<label>.json.
"""

import difflib
import json
import sys

from common import OUTPUT_DIR, check_managed_agents, get_client, load_ids, snapshot_memory


def show_all(client, store_id: str) -> None:
    files = snapshot_memory(client, store_id)
    print(f"Memory store {store_id}: {len(files)} files\n" + "=" * 64)
    if not files:
        print("(empty: run  python run_session.py 1)")
    for path, content in files.items():
        print(f"\n--- {path} ---\n{content.rstrip()}")


def load_snapshot(label: str) -> dict:
    path = OUTPUT_DIR / f"memory_after_{label}.json"
    if not path.exists():
        raise SystemExit(f"No snapshot {path.name}. Run that session first.")
    return json.loads(path.read_text())


def show_diff(before_label: str, after_label: str) -> None:
    before, after = load_snapshot(before_label), load_snapshot(after_label)
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(p for p in set(before) & set(after) if before[p] != after[p])
    same = len(set(before) & set(after)) - len(changed)

    print(f"Notebook changes: {before_label} -> {after_label}")
    print(f"  {len(added)} new, {len(changed)} changed, {len(removed)} removed, {same} untouched")
    print("=" * 64)
    for path in added:
        print(f"\n+++ NEW  {path}\n{after[path].rstrip()}")
    for path in changed:
        print(f"\n~~~ CHANGED  {path}")
        diff = difflib.unified_diff(
            before[path].splitlines(), after[path].splitlines(), lineterm="", n=1
        )
        for line in list(diff)[2:]:  # skip the two file-name header lines
            print(line)
    for path in removed:
        print(f"\n--- REMOVED  {path}")


def show_history(client, store_id: str) -> None:
    paths = {}
    for item in client.beta.memory_stores.memories.list(store_id, path_prefix="/"):
        if item.type == "memory":
            paths[item.id] = item.path
    print(f"Write history for {store_id} (newest first)\n" + "=" * 64)
    for version in client.beta.memory_stores.memory_versions.list(store_id):
        when = str(getattr(version, "created_at", ""))[:19]
        actor = getattr(getattr(version, "created_by", None), "type", "?")
        path = paths.get(getattr(version, "memory_id", None)) or getattr(version, "path", "?")
        print(f"{when}  {version.operation:<9} {path}  (by {actor})")


def main() -> None:
    if "--diff" in sys.argv:
        position = sys.argv.index("--diff")
        labels = sys.argv[position + 1:position + 3]
        if len(labels) != 2:
            raise SystemExit("Usage: python inspect_memory.py --diff session1 session2")
        show_diff(*labels)
        return
    client = get_client()
    check_managed_agents(client)
    store_id = load_ids()["memory_store_id"]
    if "--history" in sys.argv:
        show_history(client, store_id)
    else:
        show_all(client, store_id)


if __name__ == "__main__":
    main()
