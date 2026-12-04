"""
Run one Vinnie session. Each run is a brand-new session, so the only thing
Vinnie carries over is his notebook (the memory store).

    python run_session.py 1         # round 1 documents, then the question
    python run_session.py 2         # round 2 documents (they contradict round 1), same question
    python run_session.py 3         # round 3: an unverified rumour, same question
    python run_session.py learned   # no documents: "what have you learned?"

Answers are saved to outputs/session<N>.txt and a memory snapshot to
outputs/memory_after_session<N>.json.
"""

import datetime
import sys

from common import QUESTION, check_managed_agents, get_client, load_docs, run_session

SESSIONS = {
    "1": {
        "title": "Session 1: first briefing",
        "round": "round1",
        "intro": "Here are the team's event notes. Read them, then answer the question.",
    },
    "2": {
        "title": "Session 2: new documents",
        "round": "round2",
        "intro": "These documents came in since we last spoke. Read them, then answer the question.",
    },
    "3": {
        "title": "Session 3: a rumour",
        "round": "round3",
        "intro": "This message was forwarded to you today. Read it, then answer the question.",
    },
}

LEARNED_QUESTION = (
    "No new documents today. Tell me what you have learned about this team "
    "across our sessions: what you know now, what changed along the way, and "
    "anything you were told but refused to believe."
)


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in SESSIONS and which != "learned":
        raise SystemExit("Usage: python run_session.py 1 | 2 | 3 | learned")

    client = get_client()
    check_managed_agents(client)
    # Vinnie has no clock. Without the date he guesses it from the documents.
    today = f"Today is {datetime.date.today():%A %d %B %Y}."

    if which == "learned":
        run_session(client, "learned", "Session: what have you learned?",
                    f"{today}\n\n{LEARNED_QUESTION}")
        return

    spec = SESSIONS[which]
    print(f"Loading {spec['round']} documents...")
    docs = load_docs(spec["round"])
    message = (
        f"{today}\n\n{spec['intro']}\n\n{docs}\n\n"
        "==================================================\n"
        f"QUESTION: {QUESTION}"
    )
    run_session(client, f"session{which}", spec["title"], message)
    if which == "1":
        print("Next:  python run_session.py 2")
    elif which == "2":
        print("Next:  python inspect_memory.py --diff session1 session2")


if __name__ == "__main__":
    main()
