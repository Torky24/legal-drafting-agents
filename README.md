# Legal drafting agents

Three AI agents that work for a law firm:

- The **learner** reads the firm's past documents and learns how the firm writes.
- The **drafter** writes a new document for a new case.
- The **reviewer** reads every draft before a lawyer signs it.

A lawyer uploads past documents, describes a new case in plain words, and gets a draft in the firm's own wording, with a list of what to check.

Built for the "Legal Document Pattern Learning System" challenge, with an AI coding assistant, as the brief allows. The challenge's brief and its sample documents belong to the company that set it, so they are not in this repository.

| Where to look | What is there |
|---|---|
| `README.md` (this file) | What it does, how to run it, how it works, what was measured |
| `DESIGN.md` | The long version: every design decision, what failed on the way, every known limit |
| `ANSWERS.md` | The written answers: the agent architecture, then the three additional questions |
| `demo/` | The walkthrough video's slides and script. The video itself is sent separately. |

## Run it

**What you need**

- Python 3.12 or newer, on macOS, Linux or Windows
- [uv](https://docs.astral.sh/uv/), which installs everything else
- An OpenAI API key that can use `gpt-6-luna`. A full run of the samples costs about three cents.
- A browser. There is no database, no Node and no Docker.
- The challenge's eight sample documents. Put the challenge folder next to the code as `ai-challenge/`, so the documents are in `ai-challenge/sample_documents/`.

**Start it**

```
cd legal-drafting-agents
uv sync
echo "OPENAI_API_KEY=sk-..." > .env
uv run python -m legal_agent serve
```

Then open http://localhost:8000. If that port is taken, add `--port 8001`.

**Use it**

1. **Learn.** Drop the eight files from `ai-challenge/sample_documents/` into the page (both folders at once) and press **Build the memory**. It takes two to three minutes. The learner sorts the documents into two kinds and learns one after the other. When it is done, each kind shows "Verified against the documents".
2. **Draft.** Open the Draft stage, click one of the two example cases (or describe your own) and press **Write the draft**. It takes about half a minute.
3. **Review.** Read the notes next to the draft. Press **Approve and download**, or **Edit first** and then approve, which also teaches the learner a lesson.

The team panel at the top shows what each agent is doing and what is on the board. **How they work together** opens what each agent reads, writes and may call.

Learning is not deterministic. If a kind does not pass verification, the page says so and that kind is not used for drafting; press the learn button again.

**The same run without the page**

```
uv run python -m legal_agent learn ai-challenge/sample_documents/*/*.md
uv run python -m legal_agent draft examples/new_dismissal_case.md
```

Both ways write the memory to `memory/` and one event log per run to `runs/`.

**Test it**

```
uv run pytest
```

This runs 84 tests against a scripted model. It needs no API key and takes about a second.

**All commands**

| Command | What it does |
|---|---|
| `uv run python -m legal_agent serve` | Starts the page and the API (`--port` to change the port) |
| `uv run python -m legal_agent learn <files>` | Uploads the files and learns from them |
| `uv run python -m legal_agent draft <file>` | Drafts a document for the case described in the file |
| `uv run python -m legal_agent reset` | Deletes the memory and the run logs, back to day zero |
| `uv run pytest` | 84 tests, no API calls |
| `uv run python -m legal_agent evaluate --trials 3` | Measures everything in "Results" from an empty memory (about 15 minutes, about 15 cents). Needs `ai-challenge/sample_documents/`. |
| `uvx ruff check && uvx ruff format --check` | Lint and formatting |

The model is `gpt-6-luna`. Set `OPENAI_MODEL` in `.env` to change it.

## How it works

There are three stages. The screen always shows the team (what each agent is doing, and what is on the board), every step, and the current result.

| Stage | You | The agents | Code |
|---|---|---|---|
| **Learn** | Upload past documents, unsorted | The learner sorts them by kind and proposes a template for each kind, one kind at a time | Checks every template against the documents it came from |
| **Draft** | Describe a new case | The drafter picks the kind, extracts the values, and writes the open sections | Fills in the fixed text word for word, does the arithmetic, checks the draft |
| **Review** | Read, edit or approve | The reviewer reads the draft and sends each problem to whoever can fix it | Delivers the messages and rejects a revision that fails the checks |

### The idea: a template, not notes

What the firm "knows" is stored as one template per kind of document. A template splits a document into two kinds of section:

- **Fixed**: always the same wording, apart from values such as names and dates. Code fills these in, so the model cannot reword them.
- **Written**: different for every case. The drafter writes these, following guidance the learner took from the past documents.

A template holds no client's personal details (see "Personal data").

A template is only used once code has verified it: every fixed line has to reproduce in at least two past documents and in at least half of them.

### The three agents

| Agent | Its job | Reads | Writes |
|---|---|---|---|
| **Learner** | Sorts uploads, learns a template per kind, turns a lawyer's edits into lessons | Past documents | The memory |
| **Drafter** | Picks the kind, extracts the values, writes the open sections, answers the reviewer | The memory, the case | The draft |
| **Reviewer** | Reads the finished draft with a fresh context | The draft, the case, the check results | Messages |

Each agent is made of four things:

| Part | What it is |
|---|---|
| **Instructions** | Who the agent is and how it works. They never change. |
| **Context** | What the agent is shown. It is built fresh for every request. |
| **Tools** | The few actions it may take: the learner has `classify_document` and `record_lesson`, the drafter has `calculate`, the reviewer has none. |
| **Typed reply** | The Pydantic model it has to answer with. |

No agent keeps a conversation. Every request starts from the agent's instructions plus what code puts in front of it, so each agent has its own context and the reviewer never sees the drafter's reasoning. Anything one agent knows about another's work reaches it through the memory or the board.

An agent takes its steps one at a time. It fans out only when it repeats the same request over separate items: the learner reading each document's values, and the drafter writing each open section. Code checks every one of those results.

All three use the same model. They differ in their instructions, their tools and what they are shown.

## How the agents talk to each other

The agents never call each other. They work through two pieces of shared state.

| Shared state | What it holds | How long it lives | Who writes to it |
|---|---|---|---|
| **The memory** | One template per kind of document, with its lessons and cautions | On disk, across runs | The learner. Code adds the shared layer and the drafts you approve. |
| **The board** | Typed messages between the agents | One draft | All three post to it. Each agent takes only its own messages. |

A message has four fields: `sender`, `to`, `text` and `section`. Every message is also written to the run's log and shown on screen.

| Message | When | What happens next |
|---|---|---|
| Drafter → Reviewer | The draft is written | The reviewer reads the draft, the check results and what the case did not give |
| Reviewer → Drafter | A section is wrong and the case details can settle it | The drafter revises the section, or answers why it should stand |
| Reviewer → Learner | The problem comes from the template, so it would return in every draft | The learner can record a caution in the memory |
| Reviewer and Drafter → You | It needs legal judgement, or the drafter answered the reviewer | You see both sides as notes next to the draft |

Code decides whose turn it is. This is the whole draft stage, from `legal_agent/stages/draft.py`:

```python
def draft(memory: Memory, case_details: str, team: Team, run: Run) -> Draft:
    learner, drafter, reviewer = team.learner, team.drafter, team.reviewer
    board = Board(run, REVIEW)
    run.note(DRAFT, YOU, "Described the case", f"{len(case_details.split())} words")
    kind = drafter.choose(memory, case_details, run)
    values = drafter.extract(kind.template(), case_details, run)
    document = start(kind, memory, case_details, values, run)
    results = drafter.write(document, run)

    with run.tolerate():
        drafter.hand_off(document, results, board)
        reviewer.review(document, results, board)
        drafter.revise(document, board)
        learner.remember(kind, board)
    hand_over(document, board)
    return document
```

**When they disagree.** The drafter does not have to obey the reviewer. It replies with a new section, or with a reason to keep the old one. Code then checks the result and throws away a revision that fails. There is one round only, and the lawyer sees both sides.

**When something fails.** An invalid reply is sent back once with the reason, then the step fails visibly. A failed review never loses the draft. A failed kind does not stop the other kinds. A verified template is never replaced by an unverified one.

## What goes in and what comes out

Every step is one request to one agent. Each structured reply is a Pydantic model, validated on arrival.

| Step | Agent | Input | Output |
|---|---|---|---|
| Sort | Learner | The uploaded files | One `classify_document` tool call per file: a kind, or "set aside" |
| Learn a kind | Learner | All past documents of one kind, and the field names of the kinds learned before | `Fields` (each marked personal or not), `Sections`, `Extras` (calculations and cautions), then every document's values. Together they make one `Template`. |
| Choose | Drafter | The case and the learned kinds | `Choice`: a kind, or none, with a reason |
| Extract | Drafter | The case and the template | One value per field, in a model generated from the template |
| Write | Drafter | The case, one section's guidance, one masked past document for tone | The text of that section, with `[MISSING: ...]` where the case gives nothing |
| Review | Reviewer | The draft, the case, the check results | `Review`: three lists of findings, for the drafter, the learner and you |
| Answer | Drafter | The reviewer's notes on one section | `Revision`: a new section or none, and a reply |
| Remember | Learner | The reviewer's notes about the template | `Cautions`, added to the memory |
| Reflect | Learner | Your edit to a draft | Lessons, recorded with the `record_lesson` tool |

## Where the model can go wrong, and what stops it

| Risk | What stops it |
|---|---|
| It rewords fixed legal language | Code fills the fixed sections word for word. The model never writes them. |
| It learns a pattern that is not there | Code fills the template with each past document's own values and compares line by line. A pattern needs two documents. |
| It invents an amount | An amount has to be a value from the case or a result of the `calculate` tool. Any other amount fails the draft. |
| It invents a fact | It is told to write `[MISSING: ...]` instead. Code flags every placeholder, and every date and citation it cannot find, for you. |
| It returns a malformed reply | The reply is validated, sent back once with the reason, then the step fails visibly. |
| It approves its own work | The reviewer has its own context and never sees the drafter's reasoning. |
| It carries one client's details into another's document | The template keeps no personal values, the past document shown for tone is masked, and a draft that repeats a past client's detail fails its check. |
| The reviewer is wrong | The drafter may disagree, code re-checks every revision, and you see both sides. |
| No learned kind fits the case | The drafter can answer "nothing fits" instead of picking the closest one. |

What still gets through is listed under "Limits".

## The code

One folder holds one thing.

| Folder | What lives there |
|---|---|
| `legal_agent/memory/` | `Memory`, `Kind`, `Template`: what the firm knows, on disk |
| `legal_agent/draft/` | `Draft`: one document being written for one case |
| `legal_agent/agents/` | `Learner`, `Drafter`, `Reviewer`, one file each, plus the `Board` and the `Team` |
| `legal_agent/prompts/` | Every prompt, with the typed reply it asks for |
| `legal_agent/checks/` | The rules code uses to judge a template and a draft |
| `legal_agent/runs/` | `Run` and `Step`: the event log of one piece of work |
| `legal_agent/stages/` | `learn`, `draft`, `approve`: short functions that decide whose turn it is |
| `legal_agent/api/` | The FastAPI app and its eleven routes |
| `web/` | The page: plain JavaScript, no build step |
| `tests/` | 84 tests against a scripted model |

On disk, the memory is a folder you can open:

```
memory/
  _inbox/                      uploads waiting to be sorted
  _set_aside/                  uploads that are not finished documents
  _shared/template.json        what every kind has in common
  dismissal_protection_suit/
    template.json              the pattern: no personal details
    records.json               each document's field values
    documents/                 the past documents, and the drafts you approved
runs/<id>.jsonl                one event per line
```

The routes:

| Route | What it does |
|---|---|
| `GET /api/memory` | The inbox and the kinds |
| `GET /api/memory/{kind}` | One kind's template |
| `POST /api/uploads`, `DELETE /api/uploads/{name}` | Add to or remove from the inbox |
| `POST /api/learn` | Start a learn run |
| `POST /api/draft` | Start a draft run for a case |
| `POST /api/memory/{kind}/approve` | Approve a draft; an edited one is learned from |
| `GET /api/runs`, `GET /api/runs/{id}/events` | Past runs; one run's events as a stream |
| `GET /api/config`, `GET /api/examples` | Model and prices; the example cases |

## Results

Three trials on `gpt-6-luna`, each from an empty memory. One document of each kind is held out; the other six are uploaded unsorted, with two case briefs as decoys. Raw numbers are in `results/evaluation.json`.

| Measure | Result |
|---|---|
| Documents sorted into the right kinds, decoys set aside | 3 of 3 trials |
| Both templates verified by code | 3 of 3 trials (one kind needed its single repair) |
| Fixed lines of the held-out documents reproduced | 75 of 75 |
| Personal values recorded, and how many were left in a template | 99, 87 and 131 recorded; 0 left |
| Field names the two kinds share | 17, 13 and 19 (8 to 11 when the kinds were learned in parallel) |
| Drafts passing every check first time | 6 of 6 |
| Drafts where the reviewer questioned a section and the drafter revised it | 5 of 6 |
| Drafts where the reviewer sent the learner a note about the template | 1 of 6 |

What this does not show: nobody with legal training rated the drafts, and I did not measure how many real defects the reviewer catches.

## Cost and speed

Read from the event log of one full run of the sample case, the one recorded in the video: eight documents learned, then one draft, approved with an edit.

| Phase | Who | Model calls | Time | Cost |
|---|---|---|---|---|
| Learn eight documents | learner | 16 | 127 s | $0.017 |
| Write a draft | drafter | 9 | 18 s | $0.0045 |
| Review it | reviewer | 1 | 13 s | $0.0015 |
| Answer the reviewer on two sections | drafter | 2 | 2 s | $0.0011 |
| Learn from an edit | learner | 2 | 3 s | $0.0003 |

- Learning is paid once per batch of uploads. A draft with its review costs under a cent.
- The review is one call, but takes close to half of a draft's time. It is one long reply, while the sections are written in parallel.
- Prices are assumptions set in `config.py`. Token counts are measured.
- Across the three evaluation trials, day zero took 106–152 s and a draft 21–44 s. Learning one kind after another takes about twice as long as learning them in parallel did (50–77 s).

## Observability

Everything that happens is one event in an append-only file, `runs/<id>.jsonl`.

- There are twelve event types: a run starting and ending, a step, a request to an agent, a model call, a tool call, and a message between agents.
- A model call records the agent's name, its step, its tokens and its seconds. That is where the table above comes from.
- The page draws its activity from that log alone, so what you see is what happened.

## Personal data

The sample documents contain names, home addresses and salaries. The rule is that a template is a pattern, and a pattern carries nothing of one client into another client's document.

**Built:**

- **The learner marks each field personal or not.** Code also marks any field whose example is an e-mail address or a telephone number.
- **Code strips personal values from the pattern.** A personal field keeps only the shape of its example (`Xxxxx Xxxxxxx`). A personal value found in guidance, a caution or a lesson is replaced by its label (`[Plaintiff Name]`). This runs on every save, and a template rule fails if a value is still there.
- **Values are kept apart.** `template.json` is the pattern. Each document's field values are in `records.json`, next to the documents, and are used only by code.
- **The drafter and the reviewer are not shown a past client's recorded details.** The one past document they are shown for tone has every personal value replaced by its label.
- **A draft is checked for leaks.** If a section repeats a past client's detail that the new case does not give, the check fails and the section is rewritten.
- Model calls are made with response storage turned off (`store=False`). The memory and the logs stay on the local disk, outside version control.

**Not built:**

- The learner has to read the real past documents, so they still go to the model provider. Pseudonymising them first is the next step.
- A name that appears only in running text, and is not a field, is not caught.
- Encrypting and expiring the logs, and separating firms.

## What failed on the way

| What failed | What I changed |
|---|---|
| Free-text notes as memory stated wrong counts | The memory became a typed template that code verifies |
| Four agents passing prose to each other were slow and hard to debug | Typed replies, fixed turns, and typed messages on a board |
| One agent making about fifty small tool calls took 90 s per kind and did not finish | A few typed steps per kind |
| Two kinds learned in parallel gave the same things different names | Kinds are learned one after another, and a later kind is given the earlier names |
| Field examples kept real names, addresses and salaries | The personal-data layer above |
| A template passed verification with lines missing | Verification now runs in both directions |
| A pattern from a single document could become a firm rule | A pattern needs at least two documents |

The full list is in `DESIGN.md`.

## Limits

- Tested on eight short, synthetic documents.
- The checks are structural and factual, not legal.
- A template has no repeating element, so a list such as witnesses becomes numbered fields or one field holding the whole list.
- A lawyer's edit becomes a lesson for the written sections, but does not change fixed text.
- The personal-data layer depends on the learner marking fields as personal, and the learner still reads the real past documents.
- Learning one kind after another is about twice as slow as learning them in parallel.
- No queue, retries with backoff, login, or separation between firms.

## Taking it to production

None of this is built. The code and the events stay the same; what changes is where they live and who may touch them.

| Part | In production |
|---|---|
| Memory | Templates in PostgreSQL, versioned. Documents and their values in encrypted storage, separate for each firm. |
| Event log | The same events, appended to a PostgreSQL table instead of JSONL files, so the log is durable and can be queried. |
| Runs | A job queue with workers, retries with backoff, and resuming a run from its last finished step. |
| Login and roles | Single sign-on, and roles for lawyers and admins, so every action in the log has a name on it. |
| Security | Encryption at rest and in transit, secrets in a vault, and a model provider contract and region that fit the firm. |
| Monitoring | Cost, latency and failures for each agent, read from the event table, with alerts. |

On the product side I would add, in this order: a lawyer's approval of every template, pseudonymisation before the model provider, PDF and Word input, and drafts rated by lawyers. The full list is in `DESIGN.md`.
