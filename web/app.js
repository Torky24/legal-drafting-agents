import { html, render, useCallback, useEffect, useMemo, useState } from "./vendor/preact.js";
import { api, follow } from "./api.js";
import { Activity } from "./components/activity.js";
import { Composer } from "./components/composer.js";
import { DocumentResult, download } from "./components/document.js";
import { Icon } from "./components/icons.js";
import { MemoryResult } from "./components/memory.js";
import { Menu } from "./components/menu.js";
import { UploadsResult } from "./components/sources.js";
import { StageBar } from "./components/stagebar.js";
import { Team } from "./components/team.js";
import { clock, money, title, when } from "./format.js";
import { derive, draftOf, notesFor } from "./run.js";

const CLOCK_INTERVAL = 250;
const HISTORY = { learn: "Built the memory", draft: "Drafted a document", approve: "Learned from your edits" };

const STAGES = [
  {
    id: "learn",
    title: "Learn",
    caption: "how the firm writes",
    blurb: "Drop in the firm's past documents. The learner sorts them by kind, then builds a template for each: what is always the same, what changes with the case, and what has to be written. Code verifies it against the documents.",
    plan: [
      { actor: "you", title: "Add the firm's past documents" },
      { actor: "learner", title: "Sorts them by kind and builds the memory" },
      { actor: "code", title: "Verifies the memory against the documents" },
    ],
  },
  {
    id: "draft",
    title: "Draft",
    caption: "a new case",
    blurb: "Describe a new case. The drafter decides which kind of document it needs and fills in the fields, code fills the fixed sections word for word, and the drafter writes the rest.",
    plan: [
      { actor: "you", title: "Describe the new case" },
      { actor: "drafter", title: "Picks the kind of document, fills the fields, writes the sections" },
      { actor: "code", title: "Fills the fixed sections and checks the draft" },
    ],
  },
  {
    id: "review",
    title: "Review",
    caption: "before it is signed",
    blurb: "The reviewer reads the draft and messages the others: fixes go to the drafter, notes about the memory go to the learner, and the rest comes to you. What you approve joins the firm's memory, and your edits become lessons.",
    plan: [
      { actor: "reviewer", title: "Reviews the draft and messages the other agents" },
      { actor: "you", title: "Read, edit or approve" },
    ],
  },
];

function useRun(runId, prices, onEnd) {
  const [events, setEvents] = useState([]);
  const [streaming, setStreaming] = useState(false);

  useEffect(() => {
    setEvents([]);
    if (!runId) return setStreaming(false);
    setStreaming(true);
    return follow(
      runId,
      (batch) => setEvents((current) => current.concat(batch)),
      () => {
        setStreaming(false);
        onEnd();
      }
    );
  }, [runId]);

  const view = useMemo(() => derive(events, prices), [events, prices]);
  const live = streaming && view.run?.status === "running";
  return { view, live, elapsed: live ? Date.now() - view.startedAt : view.duration };
}

const SHARED = "_shared";

function useKnowledge(kind, version) {
  const [knowledge, setKnowledge] = useState(null);
  useEffect(() => {
    if (!kind) return setKnowledge(null);
    let current = true;
    api.memory(kind).then((loaded) => current && setKnowledge(loaded), () => current && setKnowledge(null));
    return () => (current = false);
  }, [kind, version]);
  return knowledge;
}

function checksChip(steps, passed, failed) {
  const checks = steps.findLast((step) => step.data.checks);
  if (!checks) return null;
  return checks.status === "failed" ? { tone: "attention", text: failed } : { tone: "good", text: passed };
}

function App() {
  const [config, setConfig] = useState(null);
  const [examples, setExamples] = useState([]);
  const [overview, setOverview] = useState({ uploads: [], kinds: [] });
  const [runs, setRuns] = useState([]);
  const [learnRunId, setLearnRunId] = useState(null);
  const [draftRunId, setDraftRunId] = useState(null);
  const [picked, setPicked] = useState(null);
  const [adding, setAdding] = useState(false);
  const [pickedKind, setPickedKind] = useState(null);
  const [memoryTab, setMemoryTab] = useState("Template");
  const [edited, setEdited] = useState(null);
  const [approved, setApproved] = useState([]);
  const [theme, setTheme] = useState(localStorage.getItem("theme") || "light");
  const [error, setError] = useState("");
  const [, setTick] = useState(0);

  const refresh = useCallback(async () => {
    const [loadedOverview, loadedRuns] = await Promise.all([api.overview(), api.runs()]);
    setOverview(loadedOverview);
    setRuns(loadedRuns);
    return loadedRuns;
  }, []);

  const learning = useRun(learnRunId, config?.prices, refresh);
  const drafting = useRun(draftRunId, config?.prices, refresh);
  const busy = learning.live || drafting.live;

  const kinds = overview.kinds;
  const built = kinds.filter((kind) => kind.learned || kind.documents.length);
  const progress = learning.view.steps.filter((step) => step.status !== "running").length;
  const memoryVersion = `${progress}-${learning.live}-${approved.length}`;
  const sharedKnowledge = useKnowledge(SHARED, memoryVersion);
  const hasShared = Boolean(sharedKnowledge && (sharedKnowledge.sections.length || sharedKnowledge.lessons.length));
  const builtKind = built.some((kind) => kind.name === pickedKind) ? pickedKind : built.find((kind) => kind.name === learning.view.kind)?.name || built[0]?.name;
  const memoryKind = pickedKind === SHARED && hasShared ? SHARED : builtKind;
  const kindKnowledge = useKnowledge(builtKind, memoryVersion);
  const memoryKnowledge = memoryKind === SHARED ? sharedKnowledge : kindKnowledge;
  const draftKnowledge = useKnowledge(drafting.view.kind, 0);

  useEffect(() => {
    Promise.all([api.config(), api.examples(), refresh()]).then(([loadedConfig, loadedExamples, loadedRuns]) => {
      setConfig(loadedConfig);
      setExamples(loadedExamples);
      setLearnRunId(loadedRuns.find((run) => run.name !== "draft")?.id || null);
      setDraftRunId(loadedRuns.find((run) => run.name === "draft")?.id || null);
    });
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);

  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => setTick((tick) => tick + 1), CLOCK_INTERVAL);
    return () => clearInterval(timer);
  }, [busy]);

  useEffect(() => {
    if (learning.live) refresh();
  }, [progress]);

  if (!config) return html`<div class="loading">Loading</div>`;

  const learned = kinds.some((kind) => kind.learned);
  const waiting = overview.uploads.length + kinds.reduce((sum, kind) => sum + kind.unlearned.length, 0);
  const draftStage = drafting.view.steps.at(-1)?.stage;
  const stage = picked || (learned ? draftStage || "draft" : "learn");
  const meta = STAGES.find((candidate) => candidate.id === stage);
  const run = stage === "learn" ? learning : drafting;
  const steps = stage === "learn" ? learning.view.steps : drafting.view.steps.filter((step) => step.stage === stage);
  const draft = draftOf(drafting.view, stage);
  const finished = Boolean(drafting.view.run) && !drafting.live;
  const ready = finished && drafting.view.run.status === "done";
  const notes = notesFor(drafting.view);
  const wasApproved = approved.includes(draftRunId);
  const showUploads = !learning.live && (adding || !learned || overview.uploads.length > 0);

  const states = {
    learn: learning.live ? "running" : learned ? "done" : "todo",
    draft: !draftStage ? "todo" : drafting.live && draftStage === "draft" ? "running" : drafting.view.run.status === "failed" && draftStage === "draft" ? "attention" : "done",
    review: draftStage !== "review" ? "todo" : drafting.live ? "running" : drafting.view.steps.at(-1).status === "failed" ? "attention" : "done",
  };
  const locked = { learn: false, draft: !learned, review: !learned || draftStage !== "review" };

  const begin = async (request, started) => {
    try {
      setError("");
      const { run_id } = await request;
      await refresh();
      started(run_id);
    } catch (failure) {
      setError(failure.message);
    }
  };
  const startLearning = () => begin(api.learn(), (id) => (setLearnRunId(id), setPicked("learn"), setAdding(false), setMemoryTab("Template")));
  const startDraft = (text) => begin(api.draft(text), (id) => (setDraftRunId(id), setPicked(null), setEdited(null)));
  const newCase = () => (setDraftRunId(null), setPicked("draft"), setEdited(null));
  const approve = () => {
    const kind = drafting.view.kind;
    const document = edited ?? draft.text;
    begin(api.approve(kind, { name: `${kind}_${draftRunId}`, document, values: draft.values, original: draft.text }), (id) => {
      setApproved((current) => [...current, draftRunId]);
      setEdited(null);
      download(`${kind}.md`, document);
      if (!id) return;
      setLearnRunId(id);
      setPicked("learn");
      setPickedKind(kind);
      setMemoryTab("Lessons");
    });
  };

  const result = {
    learn: showUploads
      ? { title: "Documents to learn from", chip: waiting ? { tone: "live", text: `${waiting} waiting` } : null, body: html`<${UploadsResult} uploads=${overview.uploads} onChanged=${refresh} />` }
      : {
          title: memoryKind === SHARED ? "Memory · Shared by every kind" : memoryKind ? `Memory · ${title(memoryKind)}` : "The firm's memory",
          chip: learning.live ? { tone: "live", text: "Being built" } : memoryKind === SHARED ? { tone: "good", text: "Found by code, not by an agent" } : checksChip(learning.view.steps, "Verified against the documents", "Needs correcting"),
          body: html`
            ${(built.length > 1 || hasShared) &&
            html`<div class="kinds">
              ${built.map((kind) => html`<button class=${`kind ${kind.name === memoryKind ? "on" : ""}`} onClick=${() => setPickedKind(kind.name)}>${title(kind.name)} <span class="pill-count">${kind.documents.length}</span></button>`)}
              ${hasShared && html`<button class=${`kind shared ${memoryKind === SHARED ? "on" : ""}`} onClick=${() => setPickedKind(SHARED)}>Shared by every kind <span class="pill-count">${sharedKnowledge.fields.length}</span></button>`}
            </div>`}
            <${MemoryResult} knowledge=${memoryKnowledge} shared=${memoryKind === SHARED ? null : sharedKnowledge} common=${memoryKind === SHARED} tab=${memoryTab} onTab=${setMemoryTab} />
          `,
        },
    draft: {
      title: drafting.view.kind ? title(drafting.view.kind) : "Draft",
      chip: drafting.live && stage === draftStage ? { tone: "live", text: "Being written" } : checksChip(drafting.view.steps.filter((step) => step.stage === "draft"), "Passed every check", "Checks failing"),
      body: html`<${DocumentResult} draft=${draft} knowledge=${draftKnowledge} edited=${null} />`,
    },
    review: {
      title: edited !== null ? "Your edits" : drafting.view.kind ? title(drafting.view.kind) : "Draft",
      chip: drafting.live ? { tone: "live", text: "Being reviewed" } : wasApproved ? { tone: "good", text: "Approved and added to the memory" } : notes.length ? { tone: "attention", text: `${notes.length} ${notes.length === 1 ? "note" : "notes"} for you` } : { tone: "good", text: "Nothing to flag" },
      body: html`<${DocumentResult} draft=${draft} knowledge=${draftKnowledge} notes=${finished ? notes : []} edited=${edited} onEdited=${setEdited} />`,
    },
  }[stage];

  const actions = {
    learn: () => {
      if (learning.live) return null;
      if (showUploads)
        return html`
          <button class="button primary" disabled=${!waiting} onClick=${startLearning}><${Icon} name="spark" size=${15} /> ${learned ? "Learn from the new documents" : "Build the memory"}</button>
          ${learned && html`<button class="link" onClick=${() => setAdding(false)}>Back to the memory</button>`}
          ${!waiting && html`<span class="quiet">Add a few past documents first.</span>`}
        `;
      return html`
        ${waiting > 0
          ? html`<button class="button primary" onClick=${startLearning}><${Icon} name="spark" size=${15} /> Learn from the ${waiting} waiting documents</button>`
          : html`<button class="button primary" onClick=${() => setPicked("draft")}>Continue to Draft <${Icon} name="right" size=${15} /></button>`}
        <button class="button" onClick=${() => setAdding(true)}><${Icon} name="plus" size=${15} /> Add more documents</button>
      `;
    },
    draft: () => {
      if (drafting.live) return null;
      if (!drafting.view.run) return html`<${Composer} examples=${examples} onSend=${startDraft} />`;
      return html`
        ${ready && html`<button class="button primary" onClick=${() => setPicked("review")}>Continue to Review <${Icon} name="right" size=${15} /></button>`}
        <button class=${ready ? "link" : "button primary"} onClick=${newCase}>Start a new case</button>
      `;
    },
    review: () => {
      if (drafting.live || !draft) return null;
      if (edited !== null)
        return html`
          <button class="button primary" disabled=${edited === draft.text} onClick=${approve}>Approve my version and teach the learner</button>
          <button class="button" onClick=${() => setEdited(null)}>Cancel</button>
        `;
      return html`
        <button class="button primary" disabled=${wasApproved} onClick=${approve}><${Icon} name=${wasApproved ? "check" : "download"} size=${15} /> ${wasApproved ? "Approved" : "Approve and download"}</button>
        <button class="button" disabled=${wasApproved} onClick=${() => setEdited(draft.text)}><${Icon} name="edit" size=${15} /> Edit first</button>
        <button class="link" onClick=${newCase}>Start a new case</button>
      `;
    },
  }[stage]();

  const history = runs.map((candidate) => ({
    label: HISTORY[candidate.name],
    detail: when(candidate.started),
    selected: candidate.id === (candidate.name === "draft" ? draftRunId : learnRunId),
    onPick: () => (candidate.name === "draft" ? (setDraftRunId(candidate.id), setPicked(null), setEdited(null)) : (setLearnRunId(candidate.id), setPicked("learn"), setAdding(false))),
  }));

  return html`
    <div class="app">
      <header class="topbar">
        <span class="brand">§</span>
        <strong class="product">Legal drafting agents</strong>
        <span class="quiet">${kinds.length ? `${kinds.reduce((sum, kind) => sum + kind.documents.length, 0)} documents in memory · ${kinds.length} ${kinds.length === 1 ? "kind" : "kinds"}` : "Day zero: nothing learned yet"}</span>
        <span class="space"></span>
        <${Menu} label=${html`<${Icon} name="clock" size=${15} /> History`} items=${history} align="right" empty="No runs yet" />
        <button class="icon-button" onClick=${() => setTheme(theme === "dark" ? "light" : "dark")} aria-label="Switch theme"><${Icon} name=${theme === "dark" ? "sun" : "moon"} size=${17} /></button>
      </header>

      <${StageBar} stages=${STAGES.map((candidate) => ({ ...candidate, state: states[candidate.id], locked: locked[candidate.id] }))} current=${stage} onPick=${setPicked} />

      <${Team} steps=${run.view.steps} kinds=${kinds} live=${run.live} drafting=${stage !== "learn"} />

      <main class="workspace">
        <section class="activity" key=${stage}>
          <h1>${meta.title}</h1>
          <p class="blurb">${meta.blurb}</p>
          <${Activity} steps=${steps} plan=${meta.plan} elapsed=${run.elapsed} />
          ${run.view.run?.status === "failed" && html`<p class="failure"><${Icon} name="warning" size=${15} /> ${run.view.run.error}</p>`}
          ${steps.length > 0 && html`<p class="run-meta">${clock(run.elapsed)} · ${money(run.view.cost)} · ${run.view.model}</p>`}
          ${actions && html`<div class="actions">${actions}</div>`}
          ${error && html`<p class="failure"><${Icon} name="warning" size=${15} /> ${error}</p>`}
        </section>

        <section class="result">
          <header class="result-head">
            <span class="eyebrow">Result</span>
            <h2>${result.title}</h2>
            ${result.chip && html`<span class=${`chip ${result.chip.tone}`}>${result.chip.text}</span>`}
          </header>
          <div class="result-body">${result.body}</div>
        </section>
      </main>
    </div>
  `;
}

render(html`<${App} />`, document.getElementById("app"));
