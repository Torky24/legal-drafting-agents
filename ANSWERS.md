# Answers

The first section answers the core question of the brief, the agent architecture. The three after it answer the additional questions. Each says what the prototype does today and what I would add; where the two differ, I say so.

## Core question: the agent architecture

**Three agents, a learner, a drafter and a reviewer, that share the firm's memory and message each other over a board. Code decides whose turn it is and checks what each one produces.**

I got here in three steps. First four agents passing prose to each other: slow, expensive, and failing in places I could not see. Then one agent with typed steps: reliable, but it answered "agents working together" only on paper. The final design keeps what made the single agent reliable (typed replies, code that verifies, one bounded repair) and gives each responsibility its own agent with its own instructions and its own file.

### The agents and what each is responsible for

The brief names five specialisations. Three of them (document analysis, pattern detection, template generation) work on the same documents and produce one artefact, the template, so splitting them would mean passing half-finished patterns between agents. They are steps of one agent, the learner.

| Agent | Covers, from the brief | What it does | Reads | Writes |
|---|---|---|---|---|
| **Learner** | Document analysis, pattern detection, template generation, learning from feedback | Sorts uploads by kind; proposes fields (each marked personal or not), sections, calculations and cautions, one kind at a time; reads off every document's values; corrects the template once when verification fails; records the reviewer's notes as cautions and a lawyer's edits as lessons | Uploads, past documents, its messages | The firm's memory. It is the only agent whose steps write to it; code also writes (sorting, approvals, the shared layer) |
| **Drafter** | Document creation | Chooses the kind for a new case, extracts the field values, writes the sections the template leaves open, hands the draft to the reviewer, answers what the reviewer sends back, by revising the section or saying why it should stand | The memory, the case details, its messages | The draft |
| **Reviewer** | Quality assurance | Reads the draft with its own context and addresses every finding to whoever can act on it | The draft with each section's origin and guidance, the case details, the extracted values, the check results, cautions and lessons, one past document with its personal values replaced by labels, the drafter's message. It does not see the whole template or the other past documents | Messages on the board |
| *Code* (not an agent) | Quality assurance | Fills fixed sections word for word, runs calculations, verifies templates, checks drafts, delivers messages | Everything | Check results |

Each agent is a class in `legal_agent/agents/` whose methods are its steps. A step's input is a prompt built from typed data, and its output is typed: `Fields`, `Sections`, `Extras`, `Correction`, `CaseValues`, `Cautions` for the learner; `Choice`, `CaseValues`, section text and `Revision` for the drafter; `Review` for the reviewer.

An agent is four things: standing instructions, a context, tools and a typed reply. It takes its steps one at a time, and fans out only when it repeats the same request over separate items (each document's values, each open section), where code checks every result. No agent keeps a conversation: every request starts from its instructions plus what code puts in front of it, so each request's context is its own, and what one agent knows of another's work reaches it only through the memory or the board.

### How they communicate and share state

They never call each other. There are two shared stores:

- **The memory**, which lasts: one `template.json` per kind of document and a shared layer for what every kind has in common. The learner writes it; the drafter and the reviewer read it. Its cautions and lessons are how the learner speaks to the other two across runs. A template holds no client's personal details: the learner marks each field personal or not, code strips personal values from the pattern on every save and checks that none is left, and each document's values are kept apart in `records.json`, which no agent drafting a new case is shown.
- **The board**, which lasts for one run: typed messages with a sender, a recipient, a section and a text. An agent posts; the recipient takes its messages when its turn comes; code delivers them.

The messages that exist today:

| From → to | Says | What happens next |
|---|---|---|
| Drafter → Reviewer | The draft is ready, what the checks said, which fields the case did not give, which sections it left out. Code assembles this message from the drafter's results | The reviewer reads it together with the draft |
| Reviewer → Drafter | This written section has a problem the case details are enough to settle | The drafter decides: it revises the section, or leaves it and says why. Code discards a revision that fails the checks |
| Drafter → Lawyer | What it changed, or why the section stands, next to what the reviewer had written | Shown as a note next to the draft |
| Reviewer → Learner | This problem comes from the template or the past documents, so it will return in every draft of this kind | The learner decides whether it is a concrete mistake a drafter could repeat and, if so, records a caution for later drafts and reviews. The lawyer is sent the same note |
| Reviewer → Lawyer | This needs legal judgement or information nobody supplied | Shown as a note next to the draft |

The reviewer's reply is typed as three lists, one per recipient, so it has to decide who can act on each problem; the drafter's answer is typed as a revised body (or none) and a reply. A typed message can be validated, stored and shown; a free conversation between agents cannot. The board is deliberately small: a list of typed messages for one run, delivered by code, with every message logged. It is the audit trail of the handoffs, and it is what the lawyer's notes are built from.

### What happens when agents disagree

Evidence decides, not a negotiation, in this order: code, then one repair, then the lawyer.

- **Pattern detection against quality assurance.** The learner's proposed template has to reproduce the documents it came from: code fills each fixed line with every document's own values and looks for it in that document, and runs each formula against the amounts written. A line or formula has to hold in at least two documents and at least half of them. A calculation that does not is discarded by code. Remaining failures go back to the learner once, with the exact lines. A template that still fails is not offered for drafting.
- **Drafter against reviewer.** The drafter does not have to obey. It reads the reviewer's note against the case details and either revises the section or leaves it and says why. Code then checks the draft: a revision that fails a check is discarded and the earlier version stands. Either way the lawyer is shown both sides, the reviewer's note and the drafter's answer. There is one round; the reviewer does not read the revision. If the reviewer addresses a fix to a section the drafter did not write, code reroutes it to the lawyer.
- **Reviewer against learner.** The learner does not rewrite a verified template on the reviewer's word. It may record a caution, which the drafter and the reviewer see from then on, and the lawyer is shown the note. What is missing: the caution cannot change fixed text, and the lawyer has no way yet to accept the note as an edit to the template.
- **Agents against the lawyer.** The lawyer's version is what is filed and stored, and a general edit to a written section becomes a lesson. The drafter is told to treat a lesson seen once as a suggestion and one seen twice as a rule; code does not enforce that. An edit to fixed text does not change the template yet.

Every exchange is limited to one round. That keeps cost and latency bounded and makes a persistent problem visible instead of hiding it in a loop.

### Failures and resilience

| Failure | What happens |
|---|---|
| A reply does not match its schema | Sent back once in the same conversation with the validation error; a second failure is logged against the task and fails the step |
| A tool call is invalid or the tool raises | The error is returned to the agent as the tool's result, so it can correct the call |
| An agent keeps calling tools | A limit of twelve turns ends the task |
| One kind of document cannot be learned | It is marked unverified and shown as failed; the kinds are learned one after another, and the next one is still learned |
| No learned kind fits a new case | The drafter stops with the reason, rather than using the closest template |
| The reviewer sends the drafter a fix for a section the drafter did not write | Code reroutes it to the lawyer |
| The review, the drafter's answer or the learner's note fails | That step is marked failed and the draft still reaches the lawyer, unreviewed if need be |
| An update to a learned kind fails, or does not verify | The earlier verified template stays in place and the new document stays unlearned |
| The model cannot be reached, or anything else raises | The run is recorded as failed with the reason and shown on the page; a run cut off mid-way is listed as interrupted |
| Learning is run again | Only kinds that have documents without a verified record are picked up, so a retry skips the kinds that are finished |

Only a verified template is offered for drafting, and a verified template is never replaced by an unverified one. Templates are written whole and under a lock, so a crash cannot leave half a file. Cautions, lessons and approved documents are written without verification.

Not built: retries with backoff beyond the client library's defaults, a fallback model, and resuming a run from its last finished step. The event log already holds what a resume would need.

### Orchestration, from upload to final document

Short functions in `legal_agent/stages/` decide whose turn it is. The messages decide part of *what* an agent does on its turn (which sections the drafter reconsiders, whether the learner has a note to act on); code decides *when*. It is a pipeline with typed handoffs, not a negotiation. The order is known in advance, so an orchestrating agent would add cost and a new way to fail.

1. **Learn.** The learner sorts the uploads → for each kind in turn, given the field names of the kinds before it: fields → sections → calculations and cautions → every document's values (the one step that fans out) → code strips personal values from the pattern and verifies → at most one correction → code works out what every kind shares.
2. **Draft.** The drafter chooses the kind → extracts the values → code fills the fixed sections and calculations → the drafter writes the open sections in parallel → code checks, including that no past client's detail is in the draft → sections that fail are rewritten once → the hand-off message is posted.
3. **Review.** The reviewer reads the draft and posts its messages → the drafter takes its messages and answers each: revise or stand → code checks and discards a failing revision → the learner takes its messages and may record cautions → the lawyer is handed the draft with every note addressed to them.
4. **Approve.** The approved document joins the memory, and the learner turns the lawyer's edits into lessons.

### Monitoring and debugging

Steps, requests to an agent, model calls, tool calls and messages between agents are all events in one append-only file per run. A request carries the agent's name; a model call records its tokens, cached and reasoning tokens, and seconds; a tool call records its arguments, result and whether it succeeded; a message records sender, recipient, section and text.

- The activity on the page is drawn from that log alone, so what a lawyer sees is what happened, including who told whom what. The memory view reads the templates.
- A team panel at the top of the page shows each agent's state, its model calls and cost in the current run, and how many messages went from whom to whom on the board. It opens to show what each agent reads, writes, which tools it has and which typed replies it gives.
- The run list shows status, model calls, tokens and cost per run.
- `python -m legal_agent evaluate` re-measures sorting, verification, a held-out document, drafting and the messages exchanged, from an empty memory.
- 84 tests run the agents against a scripted model, without the API, including each message path, a failed review and a failed update.

For production I would move the event log from files to a PostgreSQL table with the same events, put a login in front so every event carries a user, and add an export to a tracing system, a prompt version on every event, and a regression run on every prompt change.

### Scalability

The brief names scalability as one of the firm's problems, so here is what grows with what, and where the prototype stops.

| What grows | What happens today | Where it breaks | What I would do |
|---|---|---|---|
| **Drafts per day** | A draft costs about the same whatever the size of the memory: one template, one example document, the lessons and cautions. Each draft is its own run with its own board. The only thing a draft writes to the shared memory is a caution, when the reviewer sent the learner a note | Runs are threads in one server process, with no queue and no rate limiting. Many drafts at once would hit the model provider's rate limit, and nothing retries with backoff | A job queue with workers, a per-firm concurrency limit, and retries with backoff |
| **Documents per kind** | Kinds are learned one after another; each document's values are read in parallel, eight at a time | Every learning step puts all documents of the kind in the prompt, including approved drafts as they accumulate. That works for ten two-page documents and not for hundreds, or for a few twenty-page ones | Propose the template from a sample, then verify it against all documents. Verification is code, so it stays cheap at any size, and only the documents that fail go back to the learner. Learn long documents section by section (see question 1) |
| **Kinds of document** | Each kind has its own folder and template, and one failing does not affect another. The shared layer is found by code | The drafter is shown every kind when choosing, which is fine for tens of kinds, not thousands | An index of kinds to search before choosing |
| **Lessons and cautions** | Every lesson and caution of a kind goes into every draft and review of that kind | Nothing retires them. Over months the prompts grow and old lessons can contradict new ones | Merge repeats, let a lawyer retire a lesson, and give the drafter only the lessons relevant to the section it is writing |
| **Concurrent writers** | The memory is JSON files. An update reads a template, changes it and writes it back | Updates within one server are locked and written whole, and learning merges into the stored template instead of overwriting it. Nothing stops two servers, or a learn and a draft of the same kind, working from different versions | A database with versioned templates, and one run per kind at a time |
| **Firms** | One memory folder | No separation between firms | A memory root, a run store and a key per firm |
| **Run history** | One file per run; the run list reads every file to add up tokens and cost | Slows down as runs accumulate | Store the totals when a run finishes |

What already scales in the design, as opposed to the prototype: the agents share nothing but the memory and a per-run board, so they can run as separate workers; every step is one bounded request with a typed result, so work can be queued, retried and resumed step by step; and the expensive checks are code, not model calls.

### What is limited today

- In the evaluation (six drafts) the reviewer questioned a section in five drafts and the drafter revised it each time; it sent the learner a note in one draft, which the learner did not record as a caution. The drafter never disagreed, so that path has only run in tests. Most findings still go to the lawyer, and nobody with legal training has judged whether the revisions improve the drafts; they pass the code checks.
- The reviewer's usefulness is not measured: the evaluation does not plant defects to see how many it catches.
- All three agents use the same model and the same loop. They differ in instructions, tools and what they read. The split makes it possible to give them different models (a cheap sorter, a stronger writer) or different permissions (only the reviewer may call a legal research tool); the prototype does neither.
- The board lives for one run. Across runs the agents communicate only through the memory.
- The agents do not choose their own sequence. That is deliberate, but it means the system cannot, for example, have the drafter ask the learner a question in the middle of writing.

# Additional questions

## Question 1: Pattern detection architecture

**The principle: structure by code, meaning by the model, and every model output is a typed object that code then verifies.**

**What the prototype does.** Learning a kind of document is four typed steps by the learner, not one open-ended loop:

1. *Fields*: the model lists what changes from case to case (name, label, type, description, example, and whether it is personal). A kind learned after another is given the earlier field names, so one thing has one name in every kind.
2. *Sections*: the model lists the sections in order. Each is either **fixed** (the same text in every document apart from field values, given with `{field}` placeholders) or **written** (composed per case, described by guidance that quotes the firm's reused wording).
3. *Calculations and cautions*: formulas over fields, and mistakes in the source documents. When a formula needs a value the documents only state in a sentence (a monthly salary behind a severance figure), this step defines it as a field.
4. *Records*: the same typed extraction used for new cases reads off every past document's values.

Structural patterns that code can find, code finds. The headings and labelled lines (`Case No.:`, `Court:`) that every document shares are computed by comparing the documents and handed to the model as a fact rather than left for it to notice. The same idea works across kinds: after learning, code compares the verified templates, and the same fixed line under the same heading in every kind is treated as the same field and given one name.

**Storage.** One `template.json` per kind of document: fields, calculations, sections, cautions and lessons, with no client's personal values in it. Next to it, `records.json` holds one record of field values per document, used only by code. A shared file of the same shape holds what every kind has in common (headings, fixed lines, fields) and the lessons that apply to all of them. It is plain typed data (`legal_agent/memory/template.py`), so it can be queried, diffed, versioned and shown to a lawyer.

**Validation.** This is the part I would not give up. After learning, code fills every fixed line with each past document's own recorded values and looks for it in that document; it runs each formula on each document's values and looks for the result among the amounts written there. A line or a formula counts only if it holds in at least two documents and at least half of them, so a pattern from one document is not a rule, and a kind with a single document is not learned. Only uploaded documents count as evidence, not drafts the system wrote. It also checks the other direction: every heading and labelled line that all the documents share has to be in the template. I added that after a run in which a template silently lost its case-number lines and still passed. A template only counts as learned when all of this passes. If it fails, the specific failures go back to the learner once. What this proves is that the fixed text is real; it does not prove that everything constant was captured. In the learned templates fixed text covers roughly a fifth to a third of a document, and wording the firm always uses can still end up as a quotation inside the guidance for a written section. Finding the lines identical in every document by code, as is already done for headings and labels, is the next step.

**What I would add for 2 to 20+ page documents.**

- *Segment first.* Split each document by its heading tree and learn per section, so a 20-page document becomes twenty small problems and no call carries the whole document. The prototype puts whole documents in the prompt, which only works because the samples are two pages.
- *Align before asking.* Classic techniques do the cheap, deterministic work: heading-tree alignment across documents, and line-level diffing within an aligned section. Lines identical across documents are fixed text; lines that differ only in a span are a field. The model is then asked only to name fields and write guidance for sections that do not align.
- *Embeddings for the semantic layer.* Cluster paragraphs across documents to find recurring argument types and clause variants (for example the three wordings of "the dismissal lacks operational necessity"), then have the model label each cluster. Store variants with their frequency and the condition under which each appears.
- *Free-form documents.* Where nothing aligns, the system should say so: mark the section as written, keep the examples for retrieval, and not pretend a template exists.

**When a document does not fit.** Sorting is the first gate: a document that is not a finished legal document is set aside and never learned from. A document that fits a kind only partly lowers the count of documents each fixed line holds in. That count is computed during verification but only used as a pass mark; it is not yet stored per document, so one outlier among several is absorbed without being flagged.

## Question 2: Template flexibility vs. legal accuracy

**Represent the difference in the data, and let code own everything that must not change.**

Every part of a document is one of four kinds, and each kind has a different owner:

| Kind | Example | Who produces it |
|---|---|---|
| Fixed text | Headings, party blocks, the signature block | Code, word for word |
| Field | Plaintiff name, court, dismissal date | The model extracts it into a typed model with one property per field; a value the case does not give becomes `[MISSING: …]`, and a value the case details do not state as written is flagged for the lawyer |
| Calculation | Severance = 6 × monthly salary | Code |
| Written section | Facts, legal grounds, relief | The model, from the firm's guidance |

**Safeguards against the model changing critical language.** The model never sees fixed text as something to write. Code assembles the document, so a fixed section cannot be reworded, however the prompt is phrased. In written sections, an amount that is not among the numbers in the case details or the extracted values, and is not a result of the calculator tool, is an error and the section is sent back once; the calculator itself only combines amounts from the case. Dates are compared with the dates in the case details and citations with those in the firm's past documents; both are flagged for the lawyer, not blocked. These checks are narrow: amounts are recognised with a euro sign or "EUR", dates and citations in a few formats, and a number is accepted whatever its role. They catch an invented figure, not a wrong one. One more check guards against carrying a past client into a new document: a written section that contains a personal value from a past document, which the new case does not give, fails and is rewritten.

**Conditional logic.** The prototype handles the simple case: a section that appears only in some documents is a written section whose guidance states when it applies, and the drafter replies `OMIT` when it does not (the expert-witness section that only the executive dismissal suit has is the example). A heading that every past document has cannot be omitted; beyond that, nothing in code decides whether a section is optional. For production I would make conditions data, not prose: each section or clause variant carries a typed condition over fields (`jurisdiction == "CA" and matter_type == "employment"`), evaluated by code. The model's job shrinks to setting the fields the conditions read. Jurisdiction-specific clauses become variants of one clause with different conditions.

**Validating legal validity.** There are three layers, and only the first two are automated:

1. Deterministic checks (structure, amounts, dates, citations, unfilled placeholders, a past client's details).
2. A review by a separate reviewer agent with its own context, which sends what can be fixed to the drafter and what needs judgement to the lawyer.
3. The lawyer. The system cannot certify legal validity and should not claim to. Its checks are evidence for the lawyer, shown next to the draft.

The sample data shows why layer 3 matters. All five dismissal suits were filed more than three weeks after the dismissal notice, outside the statutory deadline as I read it, and two cite statutory notice periods that do not match the employee's length of service. A template learned faithfully from them reproduces those problems unless someone who knows the law corrects it. The prototype records such things as *cautions* so they are not copied silently.

**The lawyer's role.** Lawyers approve templates, not just drafts. The memory is readable (fixed text with highlighted fields, guidance for written sections), and a production version needs an approval step before a learned template is used, plus versioning so a draft can always be traced to the template version that produced it. In the prototype the lawyer can read the memory and approves drafts; approving templates explicitly is not built.

## Question 3: Handling edge cases and ambiguity

**Prefer a visible "I can't" to a plausible wrong answer, and make uncertainty a count of things rather than a single score.**

**80% similar documents.** Sorting into a kind is the learner's judgement on the start of each document. After that, similarity can be measured: what fraction of the fixed lines does the template reproduce for this document? The executive dismissal suit in the samples is the real example. It fits the structure but uses an annual salary, a three-year severance and "Expert Witnesses" instead of "Witness List". The system keeps it in the same kind with an optional section. In earlier runs it also kept a second severance formula (three times the annual salary) that only this document supports; a formula now needs two documents, so that one is discarded. The reproduction rate itself is computed in the evaluation for a held-out document, not yet shown per document in the interface. Below a threshold I would route the document to a lawyer with a choice: outlier, variant of this kind, or a new kind.

**Errors in source documents.** Two mechanisms, of different strength:

- The learner is asked, in one typed step, for mistakes and inconsistencies in the documents: a statute named differently in different documents, a date that cannot be right given the others. What it finds is stored as cautions with the document they came from. This depends on one model call and varies between runs: in the latest three trials it recorded one caution for the damages claims each time and two or three for the dismissal suits, and in an earlier run it missed a claim dated a week before the delivery it describes.
- Code runs each formula against the stated amounts. A formula that does not hold in enough documents is discarded; the documents it failed on are not yet recorded as cautions.

Cautions are given to the drafter and the reviewer. The system flags; it does not decide which version is right. I would add code checks for the cheap cases (a filing date before a date in the body, a document that departs from a kept formula) so they do not depend on the model noticing.

**Knowing when research is needed.** Three signals, all cheap:

- The kind choice can return "nothing fits" with a reason, and drafting stops there instead of forcing the nearest template. This is built and tested.
- A citation that appears in none of the firm's documents is flagged for the lawyer, when it is written in the form the check recognises (`§ 622 BGB`).
- Facts in the case that no field or guidance covers. This is not built: I would have extraction also return the facts it could not place, and treat a non-empty list as "this case goes beyond the template".

**Confidence and uncertainty.** I deliberately avoid a model-reported confidence number; it is not calibrated. What the system reports is countable:

- fields filled out of fields required, and which are missing;
- checks passed out of checks run;
- the reviewer's notes, by who they were sent to, and the drafter's answer to each one it received.

Not reported yet: how many past documents each fixed line and calculation was verified against. Verification computes that count but only keeps pass or fail.

A lesson from a lawyer's edit carries its own evidence count, and the drafter is told to treat one seen once as a suggestion and one seen twice as a rule. It also carries a scope: this kind of document, or every kind.

**Graceful degradation.** In order of severity: a missing detail becomes a `[MISSING: …]` marker in an otherwise complete draft; a section that keeps failing its check is delivered with the failure attached; a template that fails verification is not offered for drafting at all; a case no kind fits ends with the reason.

**Human in the loop.** Four points, of which the prototype has the last two:

1. Confirm the sorting when a new kind of document appears.
2. Approve a learned template before first use.
3. Read every draft with its notes, and edit or approve it.
4. Edits and approvals feed back: an approved draft joins the memory as a document, and an edit becomes a lesson.

The one I would add first is (2), because a wrong template multiplies into every draft made from it.
