"""
Vinnie's demo UI: a local web page with the conversation on the left and his
notebook on the right.

    python app.py            # then open http://127.0.0.1:8765

Two ways to ask:
  - Live: starts a real session. Takes a minute or two, and the page shows what
    Vinnie is doing while you wait.
  - Replay: shows the saved answer and notebook from outputs/, instantly.

The server listens on this computer only. It uses the Python standard library,
so there is nothing extra to install.
"""

import datetime
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import (DATA_DIR, HERE, OUTPUT_DIR, QUESTION, check_managed_agents, get_client,
                    load_ids, run_turn, save_ids, snapshot_memory)

HOST, PORT = "127.0.0.1", int(os.environ.get("PORT", 8765))  # PORT=8766 python app.py to move it
INDEX = HERE / "ui" / "index.html"
LEARNED_QUESTION = (
    "No new documents today. Tell me what you have learned about this team across "
    "our sessions: what you know now, what changed along the way, and anything you "
    "were told but refused to believe."
)
PRESETS = [
    {"label": "session1", "name": "Session 1", "hint": "He learns the team", "round": "round1", "question": QUESTION},
    {"label": "session2", "name": "Session 2", "hint": "The facts change", "round": "round2", "question": QUESTION},
    {"label": "session3", "name": "Session 3", "hint": "A rumour arrives", "round": "round3", "question": QUESTION},
    {"label": "learned", "name": "What have you learned?", "hint": "The notebook talks back", "round": None,
     "question": LEARNED_QUESTION},
]
REPLAY_ORDER = ["session1", "session2", "session3", "learned"]

client = None
ask_lock = threading.Lock()  # one live session at a time keeps the notebook diff honest


def preset_payload() -> list:
    result = []
    for preset in PRESETS:
        docs = []
        if preset["round"]:
            for path in sorted((DATA_DIR / preset["round"]).glob("*.md")):
                docs.append({"name": path.name, "text": path.read_text()})
        result.append({**preset, "documents": docs,
                       "has_replay": (OUTPUT_DIR / f"{preset['label']}.txt").exists()})
    return result


def build_message(question: str, documents: list) -> str:
    parts = [f"Today is {datetime.date.today():%A %d %B %Y}."]
    if documents:
        parts.append("These documents came in since we last spoke. Read them, then answer the question.")
        for doc in documents:
            parts.append(f"=====  DOCUMENT: {doc['name']}  =====\n{doc['text']}")
        parts.append("==================================================")
    parts.append(f"QUESTION: {question}")
    return "\n\n".join(parts)


def load_replay(label: str) -> dict:
    answer_file = OUTPUT_DIR / f"{label}.txt"
    after_file = OUTPUT_DIR / f"memory_after_{label}.json"
    if not answer_file.exists() or not after_file.exists():
        raise FileNotFoundError(f"No saved run for {label}. Run:  python run_session.py {label.replace('session', '')}")
    position = REPLAY_ORDER.index(label)
    before = {}
    if position > 0:
        previous = OUTPUT_DIR / f"memory_after_{REPLAY_ORDER[position - 1]}.json"
        if previous.exists():
            before = json.loads(previous.read_text())
    return {
        "answer": answer_file.read_text().split("--- VINNIE ---", 1)[-1].strip(),
        "notebook_before": before,
        "notebook_after": json.loads(after_file.read_text()),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep the terminal quiet during a demo
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        try:
            if self.path in ("/", "/index.html"):
                body = INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/state":
                ids = load_ids()
                self.send_json({"presets": preset_payload(),
                                "notebook": snapshot_memory(client, ids["memory_store_id"]),
                                "memory_store_id": ids["memory_store_id"]})
            elif self.path.startswith("/api/replay/"):
                self.send_json(load_replay(self.path.rsplit("/", 1)[-1]))
            else:
                self.send_json({"error": "not found"}, 404)
        except FileNotFoundError as err:
            self.send_json({"error": str(err)}, 404)
        except Exception as err:  # show the reason in the page instead of a blank screen
            self.send_json({"error": f"{type(err).__name__}: {err}"}, 500)

    def do_POST(self):
        try:
            if self.path == "/api/ask":
                self.ask(self.read_json())
            elif self.path == "/api/reset":
                ids = load_ids()
                store = client.beta.memory_stores.create(
                    name="vinnie-notebook",
                    description="Vinnie's tasting notebook: what he has learned about this team "
                                "across sessions. One small file per subject.",
                )
                ids["memory_store_id"] = store.id
                save_ids(ids)
                self.send_json({"memory_store_id": store.id, "notebook": {}})
            else:
                self.send_json({"error": "not found"}, 404)
        except Exception as err:
            self.send_json({"error": f"{type(err).__name__}: {err}"}, 500)

    def ask(self, body: dict):
        """Run one live session and stream progress as server-sent events."""
        question = (body.get("question") or "").strip()
        documents = [d for d in body.get("documents") or [] if d.get("text", "").strip()]
        if not question:
            self.send_json({"error": "Type a question first."}, 400)
            return
        if not ask_lock.acquire(blocking=False):
            self.send_json({"error": "Vinnie is still working on the last question."}, 409)
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(event: dict):
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                self.wfile.flush()

            ids = load_ids()
            before = snapshot_memory(client, ids["memory_store_id"])
            send({"kind": "started"})
            try:
                result = run_turn(client, ids["agent_id"], ids["environment_id"], ids["memory_store_id"],
                                  f"UI: {question[:60]}", build_message(question, documents),
                                  echo=False, on_event=send)
                after = snapshot_memory(client, ids["memory_store_id"])
                send({"kind": "done", "answer": result["answer"], "notebook_before": before,
                      "notebook_after": after, "seconds": result["usage"].get("active_seconds")})
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser tab was closed; the session finishes on its own
            except Exception as err:
                send({"kind": "error", "message": f"{type(err).__name__}: {err}"})
        finally:
            ask_lock.release()


def main() -> None:
    global client
    client = get_client()
    check_managed_agents(client)
    load_ids()
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as err:
        sys.exit(f"Could not start on port {PORT}: {err}")
    print(f"Vinnie's table is set:  http://{HOST}:{PORT}   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCiao.")


if __name__ == "__main__":
    main()
