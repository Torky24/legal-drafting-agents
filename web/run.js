import { costOf, shorten } from "./format.js";

const plain = (heading) => (heading || "").replace(/^#+\s*/, "");
const label = (kind) => (kind || "").replace(/_/g, " ");

const PHRASES = {
  classify_document: {
    doing: (request) => `Deciding what kind of document ${request.name} is`,
    did: (request) => (request.kind ? `Filed ${request.name} as a ${label(request.kind)}` : `Set ${request.name} aside: ${request.reason}`),
  },
  record_lesson: { doing: () => "Recording a lesson", did: (request) => `Recorded the lesson: ${shorten(request.instruction, 70)}` },
  calculate: { doing: (request) => `Calculating ${request.expression}`, did: (request, result) => `Calculated ${request.expression} = ${result.result}` },
};

function parse(text) {
  try {
    return JSON.parse(text);
  } catch {
    return {};
  }
}

function describe(action) {
  const phrase = PHRASES[action.name];
  if (!phrase) return action.name;
  if (action.status === "failed") return `${phrase.doing(action.request)}: sent back (${shorten(action.error, 90)})`;
  return action.status === "running" ? phrase.doing(action.request) : phrase.did(action.request, action.result);
}

export function derive(events, prices) {
  const startedAt = events.length ? Date.parse(events[0].at) : 0;
  const view = { run: null, model: "", steps: [], startedAt, duration: 0, cost: 0, tokens: 0, kind: null };
  const steps = new Map();
  const tasks = new Map();
  const actions = new Map();

  for (const event of events) {
    const at = Date.parse(event.at) - startedAt;
    const data = event.data;
    const task = tasks.get(data.task);
    view.duration = at;
    switch (event.type) {
      case "run_started":
        view.run = { name: data.name, status: "running" };
        break;
      case "run_finished":
        view.run.status = data.ok ? "done" : "failed";
        view.run.error = data.error;
        view.steps.filter((step) => step.status === "running").forEach((step) => Object.assign(step, { status: "failed", end: at }));
        break;
      case "step_updated": {
        const { id, stage, actor, status, title, detail, ...rest } = data;
        const step = steps.get(id) || { id, stage, actor, at, tasks: [] };
        Object.assign(step, { status, title, detail, data: rest, end: at });
        if (!steps.has(id)) view.steps.push(step);
        steps.set(id, step);
        if (rest.kind) view.kind = rest.kind;
        break;
      }
      case "message_posted": {
        const recent = view.steps.slice(view.steps.findLastIndex((step) => !step.messages) + 1);
        const row = recent.find((step) => step.actor === data.sender && step.to === data.to) || { id: `message-${event.seq}`, stage: data.stage, actor: data.sender, to: data.to, at, end: at, status: "done", title: "", detail: "", data: {}, tasks: [], messages: [] };
        if (!row.messages.length) view.steps.push(row);
        row.messages.push({ section: data.section, text: data.text });
        break;
      }
      case "task_started": {
        const started = { tag: data.tag, status: "running", actions: [], thinking: "", text: "", calls: 0, tokens: 0, cost: 0 };
        tasks.set(data.task, started);
        steps.get(data.step)?.tasks.push(started);
        break;
      }
      case "model_called":
        Object.assign(task, { text: "", thinking: "" });
        break;
      case "model_streamed":
        if (data.channel === "thinking") task.thinking += data.text;
        else task.text += data.text;
        break;
      case "model_responded": {
        const cost = costOf(data.model, data.input_tokens, data.output_tokens, prices);
        task.calls += 1;
        task.tokens += data.input_tokens + data.output_tokens;
        task.cost += cost;
        view.model = data.model;
        view.tokens += data.input_tokens + data.output_tokens;
        view.cost += cost;
        break;
      }
      case "tool_called": {
        const action = { name: data.name, request: parse(data.arguments), status: "running" };
        action.text = describe(action);
        actions.set(`${data.task}-${data.id}`, action);
        task.actions.push(action);
        break;
      }
      case "tool_returned": {
        const action = actions.get(`${data.task}-${data.id}`);
        if (!action) break;
        Object.assign(action, { status: data.ok ? "done" : "failed", result: data.result, error: data.ok ? "" : data.output });
        action.text = describe(action);
        break;
      }
      case "task_finished":
        task.status = "done";
        break;
      case "task_failed":
        Object.assign(task, { status: "failed", error: data.reason });
        break;
    }
  }
  return view;
}

export function liveLine(step) {
  const working = step.tasks.filter((task) => task.status === "running");
  if (step.tasks.length > 1) return `${step.tasks.length - working.length} of ${step.tasks.length} done`;
  const task = step.tasks.at(-1);
  if (!task) return "Getting started";
  const action = task.actions.findLast((candidate) => candidate.status === "running") || task.actions.at(-1);
  if (action) return action.text;
  const thought = task.thinking.trim().split("\n").filter(Boolean).at(-1);
  return thought ? shorten(thought, 110) : "Thinking";
}

export function draftOf(view, stage) {
  const step = view.steps.findLast((candidate) => candidate.data.parts && (stage !== "draft" || candidate.stage === "draft"));
  if (!step) return null;
  const writing = step.status === "running" ? step.tasks.filter((task) => task.status === "running") : [];
  return {
    parts: step.data.parts.filter((part) => !part.omitted),
    streams: Object.fromEntries(writing.map((task) => [task.tag, task.text])),
    values: view.steps.findLast((candidate) => candidate.data.values)?.data.values || {},
    text: view.steps.findLast((candidate) => candidate.data.document)?.data.document || "",
  };
}

export function notesFor(view) {
  const checks = view.steps.findLast((step) => step.data.checks && step.stage !== "learn")?.data.checks || [];
  const handed = view.steps.findLast((step) => step.data.notes);
  const heading = (id) => plain(handed.data.parts.find((part) => part.id === id)?.heading) || id;
  return [
    ...checks.flatMap((check) => check.findings.map((finding) => ({ from: "code", urgent: finding.severity === "error", text: finding.message }))),
    ...(handed?.data.notes || []).map((note) => ({ from: note.sender, urgent: false, text: `${heading(note.section)}: ${note.text}` })),
  ];
}
