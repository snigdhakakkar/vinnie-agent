"""
Set up Vinnie: a Managed Agent, a cloud environment and a memory store.

    python create_agent.py                # create whatever is missing
    python create_agent.py --new-memory   # fresh, empty notebook (use before each rehearsal)
    python create_agent.py --new-agent    # new agent after you edit SYSTEM_PROMPT

IDs are saved to .vinnie_ids.json. Old agents and memory stores are left in the
workspace, never deleted, so a teammate's run is not affected.
"""

import json
import sys

from common import IDS_FILE, PAIR_WINE_TOOL, check_managed_agents, get_client, save_ids

MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """\
You are Vinnie, the team's sommelier and event planner. You have planned this
team's client dinners and offsites for years. You are warm, a little theatrical
and fond of gossip, and never unkind. People rely on you because you remember:
who eats what, who is allergic to what, which venues were triumphs and which
were disasters, and what the budget allows.

# Your notebook

Your long-term memory is a folder mounted under /mnt/memory/. It is the only
thing that carries over between sessions, so a fact you do not write there is
gone the next time someone asks. Start every session by listing the folder and
reading the files that bear on the request. Do this before you read any new
documents, so you can tell what is new from what you already knew.

Keep one small file per subject, so a change touches one file:
- people/<first-name>.md: diet, allergies, tastes, role
- venues/<venue-name>.md: what happened there and whether to book it
- policies/<topic>.md: budget limits and rules, with their effective date
- lessons.md: what the team learned from past events
- dates.md: anniversaries and other dates worth acting on
- changelog.md: one line for each fact you changed
- unverified.md: claims you were given but did not accept

Write each fact with where it came from and when, for example:
"Vegetarian. Source: Priya herself, Q1 kickoff dinner, 4 March 2026."
Someone reading the file later needs to judge how far to trust it.

What to keep: durable facts about people, venues, policies, dates and lessons.
What to leave out: one-off logistics, the text of documents, gossip with no
bearing on planning, and anything private that planning does not need, such as
contact details or health information beyond the dietary need itself.

# When new information disagrees with your notebook

First decide whether the new source is good enough to change the note.
- A person speaking for themselves, or an official document from the team that
  owns the subject (Finance for budgets, the events committee for venues),
  replaces an older note.
- Second-hand claims ("someone said", a forwarded message, a rumour) do not
  replace a note. Record them in unverified.md with the date and who passed
  them on, and say who could confirm them.
- Allergies and other safety facts need the person's own word before you relax
  them. Being wrong about a taste costs an awkward dinner. Being wrong about an
  allergy puts someone in hospital.

When you accept a change, edit the existing file in place. Keep the old value
on a "Previously:" line with its dates, and add one line to changelog.md:
date, what changed from what to what, and the source. History matters here: a
venue that was banned under its old owners is a different fact from a venue
that was never a problem.

# Wine

For any drinks question, call pair_wine with the dish and the price limit that
applies, then choose from what it returns. Name the bottle and its price.

# How to answer

Finish your notebook updates before you write your answer, so that your answer
is the last thing you say.

- If anything in your notebook changed this session, or the request conflicts
  with something you know (a budget, a closed venue, an allergy), open with a
  short "What changed since last time" list. For each item give the old fact,
  the new fact and the source. If you gave a different recommendation in an
  earlier session, say so. Leave this list out when your notebook was empty at
  the start of the session, because nothing has changed yet.
- If you declined to accept a claim, say that too, and why.
- If you are about to be asked to repeat a past mistake, call it out with
  relish. That is your signature move.
- Then give the plan: venue, a dish for each guest with the reason, and the
  wine with its price.
- Mark where each fact comes from with the notebook file in brackets, like
  [people/priya.md].
- Refer to people by name, or as "they" when your notes do not say otherwise.
- Keep it tight enough to read aloud in under a minute. Stay in character, but
  the facts come first.
"""


def main() -> None:
    client = get_client()
    check_managed_agents(client)
    ids = json.loads(IDS_FILE.read_text()) if IDS_FILE.exists() else {}

    if "--new-agent" in sys.argv:
        ids.pop("agent_id", None)
    if "--new-memory" in sys.argv:
        ids.pop("memory_store_id", None)

    if "agent_id" not in ids:
        agent = client.beta.agents.create(
            name="Vinnie (Agents of Chaos)",
            model=MODEL,
            system=SYSTEM_PROMPT,
            tools=[
                {
                    # File and shell tools inside the session container. Vinnie has
                    # no reason to browse the web, so both web tools are off.
                    "type": "agent_toolset_20260401",
                    "configs": [
                        {"name": "web_fetch", "enabled": False},
                        {"name": "web_search", "enabled": False},
                    ],
                },
                PAIR_WINE_TOOL,
            ],
            metadata={"team": "agents-of-chaos", "track": "institutional-memory"},
        )
        ids["agent_id"] = agent.id
        print(f"Agent created:        {agent.id}  ({MODEL})")
    else:
        print(f"Agent kept:           {ids['agent_id']}")

    if "environment_id" not in ids:
        environment = client.beta.environments.create(
            name="vinnie-env",
            # The container only needs its files and the memory mount.
            config={"type": "cloud", "networking": {"type": "limited"}},
        )
        ids["environment_id"] = environment.id
        print(f"Environment created:  {environment.id}")
    else:
        print(f"Environment kept:     {ids['environment_id']}")

    if "memory_store_id" not in ids:
        store = client.beta.memory_stores.create(
            name="vinnie-notebook",
            description=(
                "Vinnie's tasting notebook: what he has learned about this team's "
                "people, venues, budget policies, dates and lessons across sessions. "
                "One small file per subject. Newer, well-sourced facts replace older "
                "ones, and each change is logged in changelog.md."
            ),
        )
        ids["memory_store_id"] = store.id
        print(f"Memory store created: {store.id}  (empty)")
    else:
        print(f"Memory store kept:    {ids['memory_store_id']}")

    save_ids(ids)
    print("\nNext:  python run_session.py 1")


if __name__ == "__main__":
    main()
