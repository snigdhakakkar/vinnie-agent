"""
Shared pieces for the Vinnie scripts: credentials, saved IDs, the pair_wine tool,
the session runner and the memory snapshot.

Nothing here is run directly. See README.md for the commands.
"""

import json
import os
import re
import sys
from pathlib import Path

import anthropic
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
IDS_FILE = HERE / ".vinnie_ids.json"
DATA_DIR = HERE / "data"
OUTPUT_DIR = HERE / "outputs"
CELLAR_FILE = HERE / "wine_cellar.json"

# The same question is asked in sessions 1, 2 and 3. That is the demo.
QUESTION = (
    "Plan next Friday's Acme client dinner. Priya, Dave, Sam and Marco are coming. "
    "Pick the venue, say what each guest should eat, and choose the wine, "
    "under $90 a bottle."
)


# ── Credentials ──────────────────────────────────────────────────────────────
def _env_file_candidates():
    """Where to look for the key, first match wins. Files beat the shell on purpose:
    a shell started by another tool may export a gateway key that cannot run
    Managed Agents."""
    yield HERE / ".env"
    if os.environ.get("BASECAMP_DIR"):
        yield Path(os.environ["BASECAMP_DIR"]) / ".env"
    yield Path.home() / "Documents" / "Basecamp-Exercises" / ".env"
    for parent in HERE.parents:
        yield parent.parent / "Basecamp-Exercises" / ".env"


def get_client() -> anthropic.Anthropic:
    """Client for the Anthropic API. Needs a Console workspace key, because Managed
    Agents and memory stores are not served by company gateways."""
    for env_file in _env_file_candidates():
        if not env_file.is_file():
            continue
        values = dotenv_values(env_file)
        key = (values.get("ANTHROPIC_API_KEY") or "").strip()
        if key and not key.startswith("paste-"):
            # Take the address from the same file as the key. Passing None would let
            # the SDK pick up a gateway address exported in the shell.
            base_url = (values.get("ANTHROPIC_BASE_URL") or "").strip() or "https://api.anthropic.com"
            return anthropic.Anthropic(api_key=key, base_url=base_url)
    if os.environ.get("ANTHROPIC_API_KEY"):
        return anthropic.Anthropic()
    raise SystemExit(
        "No API key found. Put ANTHROPIC_API_KEY=<your Console workspace key> in "
        f"{HERE / '.env'}, or run basecamp_setup.py in Basecamp-Exercises."
    )


def check_managed_agents(client: anthropic.Anthropic) -> None:
    """Fail early, with a clear message, when the key cannot reach memory stores."""
    try:
        client.beta.memory_stores.list(limit=1)
    except anthropic.APIStatusError as err:
        raise SystemExit(
            f"This key cannot use memory stores (HTTP {err.status_code}). Vinnie needs "
            "an Anthropic Console workspace key, not a company gateway key."
        ) from err
    except anthropic.APIConnectionError as err:
        raise SystemExit(f"Could not reach the Anthropic API: {err}") from err


# ── Saved IDs (agent, environment, memory store) ─────────────────────────────
def load_ids() -> dict:
    if not IDS_FILE.exists():
        raise SystemExit("No saved IDs. Run:  python create_agent.py")
    return json.loads(IDS_FILE.read_text())


def save_ids(ids: dict) -> None:
    IDS_FILE.write_text(json.dumps(ids, indent=2) + "\n")


# ── Tool: pair_wine ──────────────────────────────────────────────────────────
PAIR_WINE_TOOL = {
    "type": "custom",
    "name": "pair_wine",
    "description": (
        "Search the team's wine list for bottles that go with a dish, cuisine or "
        "occasion, within a price limit per bottle. You can also name a bottle or "
        "style, such as 'Barolo' or 'sparkling'. Returns up to four matching "
        "bottles with price and tasting note. Call it for any drinks question, "
        "menu plan or gift bottle, then choose from its results using what you "
        "know about the guests."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "dish": {
                "type": "string",
                "description": "Dish, cuisine or occasion, e.g. 'grilled fish' or 'anniversary gift'.",
            },
            "max_price": {
                "type": "integer",
                "description": "Highest price per bottle in USD. Use the budget that applies.",
            },
        },
        "required": ["dish", "max_price"],
    },
}


def pair_wine(dish: str, max_price: int) -> dict:
    def stems(text):  # fold plurals so "taco" matches "tacos"
        return {word.rstrip("s") for word in re.findall(r"[a-z]+", text.lower())}

    wanted = stems(dish)
    scored = []
    for wine in json.loads(CELLAR_FILE.read_text()):
        if wine["price"] > max_price:
            continue
        hits = [p for p in wine["pairs_with"] if stems(p) <= wanted]
        # Asking for a bottle or style by name ("Barolo", "sparkling") counts double.
        named = sorted((stems(wine["name"]) | stems(wine["style"])) & wanted)
        scored.append((len(hits) + 2 * len(named), wine, hits + named))
    scored.sort(key=lambda item: (-item[0], -item[1]["price"]))
    matched = [{**wine, "matched_on": hits} for count, wine, hits in scored[:4] if count]
    # Nothing matched the dish: offer the top bottles within budget instead.
    picks = matched or [{**wine, "matched_on": []} for _, wine, _ in scored[:3]]
    return {"dish": dish, "max_price": max_price, "candidates": picks}


def _run_custom_tool(name: str, tool_input: dict) -> str:
    if name != "pair_wine":
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        result = pair_wine(str(tool_input.get("dish", "")), int(tool_input.get("max_price", 1000)))
    except (TypeError, ValueError) as err:
        return json.dumps({"error": f"bad input: {err}"})
    return json.dumps(result)


# ── Documents ────────────────────────────────────────────────────────────────
def load_docs(round_name: str) -> str:
    """All .md files of one round, joined into one block for the user message."""
    docs_dir = DATA_DIR / round_name
    blocks = []
    for path in sorted(docs_dir.glob("*.md")):
        print(f"  including {round_name}/{path.name}")
        blocks.append(f"=====  DOCUMENT: {path.name}  =====\n{path.read_text()}")
    if not blocks:
        raise SystemExit(f"No documents found in {docs_dir}")
    return "\n\n".join(blocks)


# ── Session runner ───────────────────────────────────────────────────────────
STORE_INSTRUCTIONS = (
    "Your tasting notebook: everything you have learned about this team in "
    "earlier sessions. Read it before you answer. Follow your memory rules "
    "when you write to it."
)


def run_turn(client, agent_id: str, environment_id: str, store_id: str,
             title: str, user_message: str, echo: bool = True, on_event=None) -> dict:
    """One new session with the memory store attached and one user message.
    Streams the reply and answers pair_wine calls. Returns the final answer,
    the session ID, a trace of what happened and the session's token usage.
    `on_event`, if given, is called with a small dict for each step, so a UI can
    show progress: {"kind": "text" | "memory" | "tool" | "wine", ...}."""
    say = print if echo else (lambda *args, **kwargs: None)
    emit = on_event or (lambda event: None)
    session = client.beta.sessions.create(
        agent=agent_id,
        environment_id=environment_id,
        title=title,
        resources=[{
            "type": "memory_store",
            "memory_store_id": store_id,
            "access": "read_write",
            "instructions": STORE_INSTRUCTIONS,
        }],
    )
    say(f"\nSession {session.id} started ({title}). Vinnie is working...\n")

    segments = [[]]  # text between tool calls; the last segment is the answer
    trace = []       # every tool call and message, for later inspection
    status = "ok"
    with client.beta.sessions.events.stream(session_id=session.id) as stream:
        client.beta.sessions.events.send(
            session_id=session.id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": user_message}]}],
        )
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        segments[-1].append(block.text)
                        trace.append({"type": "message", "text": block.text})
                        emit({"kind": "text", "text": block.text})
                        say(block.text, end="", flush=True)
            elif event.type == "agent.tool_use":
                segments.append([])
                tool_input = event.input or {}
                trace.append({"type": "tool", "name": event.name, "input": tool_input})
                target = str(
                    tool_input.get("file_path") or tool_input.get("path")
                    or tool_input.get("command") or tool_input.get("pattern") or ""
                )
                marker = "memory" if "/mnt/memory" in target else "tool"
                emit({"kind": marker, "name": event.name, "target": target[:200]})
                say(f"\n  [{marker}: {event.name}  {target[:110]}]", flush=True)
            elif event.type == "agent.custom_tool_use":
                segments.append([])
                result = _run_custom_tool(event.name, event.input or {})
                trace.append({"type": "pair_wine", "input": event.input, "result": json.loads(result)})
                emit({"kind": "wine", "input": event.input,
                      "bottles": [w["name"] for w in json.loads(result).get("candidates", [])]})
                say(f"\n  [pair_wine  {json.dumps(event.input)}]", flush=True)
                client.beta.sessions.events.send(
                    session_id=session.id,
                    events=[{
                        "type": "user.custom_tool_result",
                        "custom_tool_use_id": event.id,
                        "content": [{"type": "text", "text": result}],
                    }],
                )
            elif event.type == "session.error":
                trace.append({"type": "error", "detail": str(getattr(event, "error", event))})
                print(f"\n  [session error: {getattr(event, 'error', event)}]", file=sys.stderr)
            elif event.type == "session.status_idle":
                stop = getattr(event, "stop_reason", None)
                if getattr(stop, "type", None) != "requires_action":
                    break  # requires_action means it is waiting on our tool result
            elif event.type == "session.status_terminated":
                status = "terminated"
                print("\n  [session terminated]", file=sys.stderr)
                break

    texts = ["".join(parts).strip() for parts in segments]
    texts = [text for text in texts if text]
    answer = texts[-1] if texts else ""

    usage = {}
    try:
        raw = client.beta.sessions.retrieve(session_id=session.id).usage
        usage = {
            "input_tokens": raw.input_tokens,
            "output_tokens": raw.output_tokens,
            "cache_read_input_tokens": raw.cache_read_input_tokens,
            "cache_write_input_tokens": (raw.cache_creation.ephemeral_5m_input_tokens
                                         + raw.cache_creation.ephemeral_1h_input_tokens),
            "active_seconds": raw.active_seconds,
        }
    except (anthropic.APIError, AttributeError):
        pass  # usage is nice to have; a run is still valid without it
    return {"answer": answer, "session_id": session.id, "status": status,
            "trace": trace, "usage": usage}


def run_session(client, label: str, title: str, user_message: str) -> str:
    """Run one demo session against the saved notebook, then save the answer and a
    notebook snapshot to outputs/. Returns the final answer text."""
    ids = load_ids()
    result = run_turn(client, ids["agent_id"], ids["environment_id"],
                      ids["memory_store_id"], title, user_message)
    answer = result["answer"]
    if not answer:
        print("\nVinnie returned no text. Check the session in the Console.", file=sys.stderr)

    OUTPUT_DIR.mkdir(exist_ok=True)
    out = OUTPUT_DIR / f"{label}.txt"
    out.write_text(f"=== {title} ===\nQuestion: {QUESTION}\n\n--- VINNIE ---\n{answer}\n")
    snapshot = snapshot_memory(client, ids["memory_store_id"])
    (OUTPUT_DIR / f"memory_after_{label}.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    print(f"\n\nSaved the answer to {out.relative_to(HERE)}")
    print(f"Saved a memory snapshot ({len(snapshot)} files) to outputs/memory_after_{label}.json")
    return answer


# ── Memory snapshot ──────────────────────────────────────────────────────────
def snapshot_memory(client, store_id: str) -> dict:
    """Current contents of the memory store as {path: content}."""
    files = {}
    for item in client.beta.memory_stores.memories.list(store_id, path_prefix="/", view="full"):
        if item.type != "memory":
            continue
        content = getattr(item, "content", None)
        if content is None:
            content = client.beta.memory_stores.memories.retrieve(
                item.id, memory_store_id=store_id
            ).content or ""
        files[item.path] = content
    return dict(sorted(files.items()))
