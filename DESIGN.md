# Design notes

The long version of `README.md`: how the code is built, every design decision with its cost, the full results, what failed on the way, and every known limit. Read the README first.

## How it is built

The backend revolves around seven things. Each has one home.

| Thing | What it is | Where |
|---|---|---|
| **Memory → Kind → Template** | The firm's folder. `Memory` holds the inbox and one `Kind` per kind of document. A `Kind` is its past documents plus one `Template`: fields, calculations, sections (fixed or written), cautions and lessons. Each document's field values are kept apart, in `records.json`. | `memory/` |
| **Draft** | One document being written for one case: the case details, the field values, and its parts. | `draft/` |
| **Team → Agent** | Three agents, one file each: `Learner`, `Drafter`, `Reviewer`. Each has its own instructions and its own steps as methods. They share one loop: `ask` returns a typed reply and sends an invalid one back once; `act` lets an agent use tools until it answers. | `agents/`, `prompts/` |
| **Board** | How the agents talk. An agent never calls another: it posts a typed `Message` (sender, recipient, section, text), and the recipient takes its messages when its turn comes. | `agents/board.py` |
| **Check** | A named rule in plain code. `verify` judges a template against its documents; `check` judges a draft against its case. | `checks/` |
| **Run → Step** | One piece of work as shown on screen. A `Step` says who acted (you, an agent, code) and how it ended; steps, model calls, tool calls and messages are all events in one append-only file. | `runs/` |
| **Stages** | `learn`, `draft` and `approve`: short functions that decide whose turn it is. | `stages/` |

A stage reads top to bottom, and says who does what:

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

Most steps an agent takes have the same three lines: open a step, ask for a typed reply, close the step with what it found.

```python
step = run.step(DRAFT, self.name, "Deciding which kind of document this case calls for")
choice = self.ask(step, prompts.choose(memory.learned(), case_details), Choice)
step.done(f"This calls for a {kind.label}", choice.reason, kind=kind.name)
```

And an agent reaches another one only through the board. The reviewer's typed reply is three lists, one per recipient, which become messages:

```python
addressed = {
    DRAFTER: fixable,
    LEARNER: found.for_learner,
    LAWYER: found.for_lawyer + unfixable + found.for_learner,
}
for to, findings in addressed.items():
    for finding in findings:
        board.post(self.name, to, f"{finding.issue} {finding.suggestion}", finding.section)
```

The drafter takes its messages and answers each one with a typed `Revision`: a new body, or none, and a reply. Code keeps a revision only if the draft still passes its checks, and tells the lawyer which of the three happened.

The folders, in the order they depend on each other. A folder's `__init__.py` lists its main names, so most imports read `from legal_agent.memory import Kind, Memory, Template`; a few helpers are imported from their module directly.

```
legal_agent/
  config.py              settings: folders, model, prices; reads .env
  text.py                reading plain document text: headings, labels, amounts, dates, citations
  parallel.py            running independent work at the same time
  memory/
    template.py          Template and its parts; filling placeholders
    formula.py           the arithmetic behind calculations
    kind.py              Kind: one kind of document, its template and past documents on disk
    memory.py            Memory: the inbox, the kinds and the shared layer
    shared.py            what every kind has in common, found by comparing templates
  draft/
    draft.py             Draft and its parts
    approval.py          the lawyer's approved version of a draft, and what they changed
  checks/
    findings.py          Check and Finding, and reporting them to a run
    template_rules.py    verify: eight rules for a template against its documents
    draft_rules.py       check: eight rules for a draft against its case
  runs/
    events.py            the event types, and usage and cost read from them
    run.py               Run and Step: the append-only log of one piece of work
    store.py             background runs, the run list, streaming a run's events
  prompts/               every prompt, in one place
    instructions.py      each agent's standing instructions
    learner.py           what the learner is asked, with the typed reply it must give
    drafter.py           the same for the drafter
    reviewer.py          the same for the reviewer
    format.py            how documents, fields and lessons are laid out inside a prompt
  agents/
    agent.py             what every agent shares: the loop, Tool, ask and act
    learner.py           Learner: sort, learn a kind, take the reviewer's notes, learn from edits
    drafter.py           Drafter: choose the kind, extract values, write, hand off, answer the reviewer
    reviewer.py          Reviewer: review a draft and address each finding
    team.py              Team: the three together
    board.py             Board and Message: how they talk to each other
    tools.py             the three tools: classify a document, calculate, record a lesson
    llm.py               the OpenAI call: streaming, structured output
  stages/
    learn.py             the learner's turn, then code finds the shared layer
    draft.py             drafter, reviewer, drafter again, learner, then you; a failed review never loses the draft
    approve.py           file the approved document; the learner learns from the edit
  api/
    routes.py            the eleven routes
    models.py            request and response bodies
    dependencies.py      what a route is handed: the memory, the run store, a new team
    app.py               the FastAPI app
  evaluate.py            the measurement used below
  cli.py                 serve, learn, draft, evaluate, reset
web/                     the page: plain JavaScript modules, no build step; components/team.js is the team panel
tests/                   84 tests, no API calls
```

On disk the memory is readable by opening the folder:

```
memory/
  _inbox/                      uploads waiting to be sorted
  _set_aside/                  uploads the learner judged not to be finished documents
  _shared/template.json        what every kind has in common, and lessons for every kind
  dismissal_protection_suit/
    template.json              the pattern for this kind: no personal details
    records.json               each document's field values, used only by code
    documents/                 the past documents, and drafts a lawyer approved
runs/<id>.jsonl                one event per line
```

The routes:

| Route | What it does |
|---|---|
| `GET /api/memory` | The inbox and the kinds |
| `GET /api/memory/{kind}` | One kind's template (`_shared` for the shared layer) |
| `POST /api/uploads`, `DELETE /api/uploads/{name}` | Add to or remove from the inbox |
| `POST /api/learn` | Start a learn run |
| `POST /api/draft` | Start a draft run for a case description |
| `POST /api/memory/{kind}/approve` | Approve a draft; an edited one starts a run that learns from the edit |
| `GET /api/runs`, `GET /api/runs/{id}/events` | Past runs; one run's events as a stream |
| `GET /api/config`, `GET /api/examples` | Model and prices; the example cases |

## Key design decisions

**1. Three agents, fixed turns, typed messages.** A learner, a drafter and a reviewer, each with its own instructions and its own file. Every request to a model starts from a fresh context, so the reviewer never reads the drafter's reasoning. They never call each other: they share the firm's memory and post typed messages on a board, and the stage code decides whose turn it is. Every reply except the body of a written section and the two steps that use tools is a Pydantic model, validated on arrival, and an invalid reply is sent back once with the reason. The reviewer's reply is three lists, one per recipient; the drafter's answer to the reviewer is a typed revision with a reply. I got here in three steps: four agents passing prose to each other, which was slow and failed in ways that were hard to see; then a single agent with typed steps, which was reliable but answered the brief's question about agents working together only on paper; then this, which keeps the typed steps and gives each responsibility its own agent. *Cost:* the agents do not choose their own sequence, every exchange between them is limited to one round, and all three run the same model in the same loop. They differ in instructions, tools and what they are shown. The drafter's hand-off message is assembled by code from its results; the reviewer's messages and the drafter's answers are written by the model.

**2. The memory is a template, not notes.** Each kind of document has one `template.json` with fields, calculations, sections, cautions and lessons, and a `records.json` with every document's field values. A section is either *fixed* (always the same apart from field values) or *written* (composed for each case from the firm's guidance). This is the brief's "fixed legal language and variable elements", made explicit in the data.

**3. Code does everything code can.** Fixed sections are filled by code, so the model cannot reword them. Amounts that a learned formula covers are computed by code; any other amount has to come from the case details or the calculator tool, which only combines amounts from the case. The template is verified in both directions. Forwards: fill each fixed line with every past document's recorded values and look for it in that document, and run each formula against the amounts written. A line or a formula counts only if it holds in at least two documents and at least half of them, so a pattern from a single document cannot become a rule, and a kind with one document is not learned. Backwards: every heading and every labelled line (such as `Case No.:`) that all the documents share has to be in the template. A memory only counts as learned once this passes, and only uploaded documents count as evidence, not drafts the system wrote itself. What this does not prove: that everything constant was captured as fixed text. In the learned templates, fixed text covers roughly a fifth to a third of a document; the rest is written by the drafter from guidance.

**4. Nobody picks a document type.** Uploads go to an inbox. The learner files each one with a typed `classify_document` tool, creating a kind the first time it meets one and setting aside anything that is not a finished document. When drafting, the drafter chooses the kind from the case description and can answer "nothing fits".

**5. One memory per kind, and a shared layer found by code.** Kinds are learned one after another, and a later kind is given the field names the earlier ones chose, so one thing has one name everywhere; a kind that fails does not stop the next. (Kinds were first learned in parallel, which was about twice as fast, but the two templates named the same things differently.) Afterwards code compares the verified templates (`memory/shared.py`): the same fixed line under the same heading in every kind is the same piece of information, so its field gets one name in all of them, and those headings, lines and fields are written to `memory/_shared/template.json`. No model call is involved, and a kind is re-verified after a rename. The shared layer is shown in the interface, is given to the learner together with the other kinds' field names when it learns a further kind, and holds the lessons that apply to every kind. *Cost:* each kind still stores its complete template, so the shared layer is derived from the kinds, not a base they inherit from.

**6. Continual learning has four inputs.** New uploads update a kind's template; an approved draft joins the memory as a document with its field values; an edit before approval is turned into a lesson; and a problem the reviewer traces to the template is sent to the learner, who may record it as a caution for later drafts and reviews. A caution is written before you approve the draft and there is no way yet to retire one. The learner files each lesson either under the kind it came from or, when it is about how the firm writes in general, under the shared layer, where every kind's drafts follow it. A lesson carries a count of how often it was seen, and the drafter is told to treat one seen once as a suggestion and one seen twice as a rule; code does not enforce the difference. Lessons reach only the written sections: an edit to fixed text does not change the template, which is the first thing I would add.

**7. The event log is the observability layer.** Steps, model calls, tool calls and messages are events in `runs/<id>.jsonl`; model and tool calls are tied to their step and carry the agent's name. There are twelve event types: run, step, task (one request to an agent, with the agent's name), model and tool calls, and the messages agents post to each other. The activity on the page is drawn only from that stream (the memory view reads the templates), so what the agents did and told each other can be queried from the file. A team panel on the page shows each agent's state, its model calls and cost, and how many messages went from whom to whom. An approval without edits is the one write that leaves no event.

**8. An agent takes its steps one at a time, and fans out only over separate items.** The learner's reasoning steps (fields, sections, calculations and cautions) run in order, one kind after another. Two things run in parallel, because each is the same request repeated over independent items and code checks every result: reading each document's values, and writing each open section of a draft.

**9. A template carries nothing personal.** The learner marks each field personal or not, and code marks e-mail addresses and telephone numbers itself. On every save code keeps only the shape of a personal example, replaces any personal value in guidance, cautions and lessons with its label, and a template rule fails if one is still there. Field values live in `records.json`, apart from the pattern. The past document shown to the drafter and the reviewer for tone is masked the same way, and a draft that repeats a past client's detail which the new case does not give fails a check. *Cost:* it depends on the learner's marking, a name that is only in running text is not caught, and the learner still reads the real documents, so they reach the model provider.

## Results

Measured with `python -m legal_agent evaluate --trials 3` on `gpt-6-luna`, on the final code: three agents, kinds learned one after another, and the personal-data layer. Raw numbers are in `results/evaluation.json`. Each trial starts from an empty memory. One document of each kind is held out; the other six, plus the two case briefs from `examples/` as decoys, are uploaded unsorted.

| Measure | Trial 1 | Trial 2 | Trial 3 |
|---|---|---|---|
| Documents sorted into the right two kinds | yes | yes | yes |
| Case briefs set aside, not learned from | 2 of 2 | 2 of 2 | 2 of 2 |
| Both memories verified by code in the end | yes | yes | yes |
| Repairs needed | 1 | 0 | 0 |
| Day zero, upload to verified memory | 152 s | 106 s | 106 s |
| Model calls / cost for day zero | 19 / $0.021 | 14 / $0.014 | 14 / $0.014 |
| Held-out document: fixed lines reproduced from its extracted values | 24 of 24 | 24 of 24 | 27 of 27 |
| Calculations kept, dismissal / damages | 1 / 0 | 1 / 0 | 1 / 0 |
| Fields, dismissal / damages | 24 / 26 | 21 / 21 | 25 / 27 |
| Fields marked personal, dismissal / damages | 17 / 16 | 15 / 14 | 23 / 20 |
| Personal values recorded / left in a template | 99 / 0 | 87 / 0 | 131 / 0 |
| Field names the two kinds share | 17 | 13 | 19 |
| Shared layer: fields / fixed lines found in both kinds | 7 / 7 | 7 / 7 | 7 / 7 |
| Drafts with every check passing first time | 2 of 2 | 2 of 2 | 2 of 2 |
| Reviewer's notes to the drafter / learner / lawyer | 3 / 0 / 7 | 2 / 1 / 7 | 2 / 0 / 7 |
| Sections the drafter revised, of those the reviewer questioned | 3 of 3 | 2 of 2 | 2 of 2 |
| Cautions the learner recorded from the reviewer's notes | 0 | 0 | 0 |
| Time per draft, including review | 44 s, 41 s | 21 s, 37 s | 34 s, 32 s |
| Cost per draft | $0.009, $0.008 | $0.006, $0.007 | $0.007, $0.006 |

What these do and do not show:

- **Held-out reproduction** is the closest thing here to a quality measure: the template was never shown that document, yet filling its fixed sections with values extracted from it reproduced all 75 lines. It only counts the lines the template classed as fixed, which is a minority of each document, so it says the fixed text is right, not that the template is complete.
- **No personal value was left in a template.** Each run recorded between 87 and 131 personal values from the past documents; code looked for every one of them in the saved `template.json` and found none. This is as good as the learner's marking: between 14 and 23 fields per kind were marked personal, and a field it does not mark is not protected.
- **Learning in sequence costs time and buys consistency.** Day zero takes 106 to 152 seconds, about twice as long as when the kinds were learned in parallel (50 to 77 seconds). In return the two kinds share 13 to 19 field names. In four earlier runs with parallel learning they shared 8 to 11 (those runs used all eight documents, so the comparison is indicative).
- **The agents do talk to each other.** In five of six drafts the reviewer questioned a section and the drafter revised it; every revision passed the code checks. In one of six it sent the learner a note about the template, and the learner decided it was not a caution worth recording. Most findings (three or four per draft) still go to the lawyer, because they need legal judgement. In these six drafts the drafter never disagreed with the reviewer; that path is covered by a test only.
- **A pattern needs two documents, and it shows.** For damages claims no calculation was kept in any trial: only two damages documents are learned from, and their lists of damage items differ in length. A template with a repeating element would fix this properly (see "Limits").
- **The one repair is doing real work.** In one of three trials a kind failed verification at the first attempt, was sent back to the learner once with the failed checks, and then passed.
- **The template is still not identical between runs.** Field counts range from 21 to 25 for dismissal suits and 21 to 27 for damages claims.
- **Draft quality is not measured.** The checks confirm structure, amounts, dates, citations and that no past client's detail is in the draft. Nobody with legal training rated the drafts, so I cannot say the revisions the reviewer triggers make a draft better, only that they pass the checks.
- **Costs use assumed prices** (see below); the token counts behind them are measured.

## What failed and what I changed

| What failed | How I saw it | What I changed |
|---|---|---|
| Prose notes as memory: the agent stated wrong counts ("in 2 of 5" when it was 3) | Reading its output against the sources | Counts had to come from a search tool; later replaced by the typed template and round-trip verification |
| Four agents passing prose to each other, and a ten-panel interface | Too hard to follow or explain | One agent, three stages, one screen; later three agents with typed messages (last row) |
| Building the memory through ~50 small tool calls | 90 s for one kind, 300,000 input tokens for 10,000 tokens of documents; the second kind hit a 40-turn cap and died | Four typed steps per kind with the documents in the prompt; kinds in parallel at first, later one after another (see below) |
| A half-built memory was offered for drafting | Seen in the interface after the run above | A memory is learned only when verification passes |
| A formula that was not arithmetic crashed learning; a second run failed validation twice and sank the whole kind | Evaluation trials | Code now filters proposed calculations: not arithmetic, undefined operands, or not reproducing the documents' amounts means discarded. One kind failing no longer stops the others |
| The agent folded a shared heading into its parent section and failed verification twice | Browser run | Code now finds the shared headings and gives them to the agent; a heading may live inside its parent section; drafts are checked for them |
| No severance formula was ever learned, although the documents state "6 months' salary" | Reading the run logs: the agent proposed no calculations for that kind in any trial | My own prompt said facts in running prose are not fields, so the salary was never a field and there was nothing to build a formula from. The calculation step can now define the values its formulas need, and code drops them again if the formula does not hold |
| A template lost the `Case No.`, `Court` and `Date Filed` lines and still passed verification | Inspecting a learned template while building the shared layer | Verification only checked that the template's lines appear in the documents, not the reverse. Code now finds the labelled lines every document shares, gives them to the agent, and fails a template that lacks one |
| Field lists grew to one field per damage item per document (47 to 56 fields for a damages claim) | Counting fields across runs | The field prompt now says a field has to make sense for any case of the kind. That helped: the latest three trials gave 21 to 27 fields |
| The backend worked but was hard to follow: one idea under three names (`Memory`, `Knowledge`, `Library`), "run" meaning two different things, prompts, typed replies and steps for one stage in three files, and five arguments passed through every function | Four independent reviews of the code, each from a different side, agreed on the same problems | Rebuilt around a few nouns, then grouped into one folder per noun (see "How it is built"). Behaviour and prompts were kept; the tests were ported and the evaluation re-run after the rebuild |
| Four independent reviews of the three-agent version, each attacking one side of the brief, found: a pattern from one document could be verified as a rule; a failed review lost a finished draft; the drafter had to obey the reviewer and nobody saw what changed; the reviewer was asked to judge things it was never shown; re-learning a kind wiped the reviewer's cautions and could take a working template offline; `.gitignore` excluded two source folders | Reading their reports and reproducing each finding | Fixed, each with a test: a pattern needs two documents; a failed review or note fails its step, not the draft; the drafter answers the reviewer with a typed revision or a reason, and code discards a revision that fails the checks; the reviewer sees guidance, values and a past document; re-learning keeps reviewer cautions and never replaces a verified template with an unverified one. What they found that is not fixed is under "Limits" |
| Two kinds learned in parallel named the same things differently (`attorney_title` in one, `attorney_professional_title` in the other); they shared 8 to 11 field names | Comparing the two templates after a run | Kinds are learned one after another and a later kind is given the earlier names. They now share 13 to 19, and day zero takes about twice as long |
| Field examples in a template held real names, addresses and salaries from past documents, and a whole past document was shown to the drafter for tone | Opening a learned `template.json` | The personal-data layer (decision 9): personal fields are marked, code strips their values from the pattern and masks the tone example, records are stored apart, and a draft is checked for a past client's details |
| A kind could not be learned: a field the learner had not marked personal had an example naming a past witness, the personal-data rule failed, and the one repair could not fix it | An end-to-end run from the command line, after the evaluation had passed three times | Code now treats a field as personal when its example contains a known personal value, and strips personal values from every example and heading, so the rule holds by construction. The evaluation numbers were measured before this fix |
| The single agent was reliable but did not show what the brief asks for: specialised agents working together | Re-reading the brief against the system | Split into a learner, a drafter and a reviewer with their own instructions and files, talking over a board of typed messages. The typed steps, the code checks and the one-repair limit were kept, and the evaluation re-run |

## Observability, PII, cost and latency

- **Observability.** One JSONL event log per run; each model call carries tokens, cached tokens, reasoning tokens and seconds, and is tied to the step that made it. `evaluate.py`, the run list and the command line read usage from the same events with one function.
- **PII.** The sample documents contain names, home addresses, salaries, age and family status. A template keeps none of them (decision 9). The learner still reads the real documents, so they are sent to the OpenAI API, with response storage turned off (`store=False`), and full prompts and outputs are kept in the local event log, which is excluded from version control. That is not enough for production: see below.
- **Cost.** Prices are assumptions set in `config.py`, taken from third-party listings, not from OpenAI's own page. Token counts are measured.
- **Latency.** Dominated by output tokens. Learning runs one kind after another; reading each document's values and writing a draft's sections run in parallel. The serial chain in drafting is choose, extract, write, review, then the drafter's answer and the learner's note when the reviewer sent them something.

Cost and time by phase are in the README, measured on the run recorded in the video.

## What I would change for production

- **Approval of templates.** A lawyer should approve a learned template before first use, with versioning so each draft traces to a template version.
- **PII.** Pseudonymise parties before the documents reach the model provider, encrypt and expire the event log, use a provider region and contract that fit the firm's obligations, and separate tenants.
- **Real documents.** PDF and Word ingestion, German-language documents, and per-section learning for long documents (see `ANSWERS.md`, question 1).
- **Conditions as data.** Typed conditions on sections and clause variants instead of prose guidance.
- **Persistence.** Templates in PostgreSQL, versioned; documents and their values in encrypted storage, separate for each firm. The event log becomes a PostgreSQL table with the same events, so it is durable and can be queried.
- **Jobs.** A job queue with workers instead of threads; cancellation, retries with backoff, and resuming a run from its last finished step.
- **Login and security.** Single sign-on with roles for lawyers and admins, so every action in the log has a name on it; encryption at rest and in transit; secrets in a vault instead of `.env`.
- **Monitoring.** Cost, latency and failures for each agent from the event table, with alerts.
- **Evaluation.** A larger held-out set, lawyer-rated drafts, and regression runs on every prompt change.

## Limits of this prototype

- The three agents use the same model and the same loop; they differ in instructions, tools and what they read. Their board lives for one run, so across runs they communicate only through the memory.
- **Grounding is partial.** The amount check accepts any number that appears in the case details or the extracted values, whatever its role, and sees amounts only when written with a euro sign or "EUR". Dates and citations are recognised in a few formats and are flagged, not blocked. An extracted field value that the case details do not state is flagged for the lawyer, not rejected. A past client's detail in a draft is caught only when it is the value of a field the learner marked personal; a name that appears only in running text is not, and the reviewer is asked to look.
- **Lists are not modelled.** A template has no repeating element, so witnesses, exhibits and damage items become numbered fields (`witness_1` to `witness_3`) or one field that holds the whole list. With numbered fields, a case with more loses the extra ones without a warning and a case with fewer gets `[MISSING]` lines.
- **Sections are either always present or left to the drafter.** There is no typed condition and no "one of these two" group. A heading every past document has cannot be dropped, but nothing else stops the drafter leaving a section out.
- **The reviewer is not measured.** The evaluation counts its messages. It does not plant defects and measure how many the reviewer catches, and it does not compare drafts with and without the review.
- **The one repair rewrites the whole template**, so it can change parts that had passed.
- **The personal-data layer depends on the learner's marking.** In the recorded run it marked names, addresses, contact details and reference numbers as personal, but not dates, amounts, positions or departments. The past documents themselves are still sent to the model provider when they are learned.
- **Learning is sequential**, so day zero grows with the number of kinds.
- Verified on eight short, synthetic documents from eight different firms, so "the firm's style" here is really the style of the sample set.
- Legal correctness is not validated; the checks are structural and factual.
- Field values are stored as text; dates and amounts are not yet typed beyond validation of formulas.
- The memory can be read in the interface but not edited there.
- Updating an existing template from later uploads is implemented but was not measured; the evaluation covers day zero only.
- The shared layer is conservative: a line counts as shared only when the same wording sits under the same heading in every kind, so a signature block the learner described as guidance in one kind and as fixed text in another is not found. Its use when a third kind is learned is covered by a test with a fake model only, because the samples have two kinds.
- The labelled-line check assumes lines of the form `Label: value`; documents laid out differently would need another detector.
