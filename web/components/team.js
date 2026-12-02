import { html, useState } from "../vendor/preact.js";
import { money } from "../format.js";
import { ACTORS, Avatar } from "./activity.js";

const AGENTS = [
  {
    id: "learner",
    role: "Keeps the firm's memory",
    facts: { Reads: "Past documents, your edits, the reviewer's notes", Writes: "Templates, cautions and lessons", Tools: "classify_document, record_lesson", Replies: "Fields, Sections, Extras, Cautions" },
  },
  {
    id: "drafter",
    role: "Writes the new document",
    facts: { Reads: "The memory and the case", Writes: "The draft", Tools: "calculate", Replies: "Choice, the template's fields, Revision" },
  },
  {
    id: "reviewer",
    role: "Reads the draft before you do",
    facts: { Reads: "The draft, the case and the check results", Writes: "Messages on the board", Tools: "None", Replies: "Review" },
  },
];

const MEMORY = "One template per kind of document, kept on disk between runs. Only the learner writes to it.";
const BOARD = "Typed messages: sender, recipient, section, text. One board per draft. Code delivers them and logs each one.";

const sum = (items, key) => items.reduce((total, item) => total + item[key], 0);
const count = (number, noun) => `${number} ${noun}${number === 1 ? "" : "s"}`;

function routes(steps) {
  const found = [];
  for (const step of steps.filter((candidate) => candidate.messages)) {
    const route = found.find((candidate) => candidate.from === step.actor && candidate.to === step.to);
    if (route) route.count += step.messages.length;
    else found.push({ from: step.actor, to: step.to, count: step.messages.length });
  }
  return found;
}

function Agent({ agent, steps, live, open }) {
  const own = steps.filter((step) => step.actor === agent.id && !step.messages);
  const current = own.find((step) => step.status === "running") || own.at(-1);
  const tasks = own.flatMap((step) => step.tasks);
  const calls = sum(tasks, "calls");
  const state = current?.status || "idle";
  return html`
    <article class=${`agent agent-${agent.id} ${state}`}>
      <${Avatar} actor=${agent.id} state=${state === "idle" ? "upcoming" : state} />
      <div class="agent-body">
        <div class="agent-head">
          <span class="agent-name">${ACTORS[agent.id].name}</span>
          ${calls > 0 && html`<span class="agent-usage">${count(calls, "call")} · ${money(sum(tasks, "cost"))}</span>`}
        </div>
        <p class="agent-role">${agent.role}</p>
        <p class=${`agent-status ${state === "running" ? "shimmer" : ""}`}>${current ? current.title : live ? "Waiting for its turn" : "Idle"}</p>
        ${open &&
        html`
          <dl class="facts">
            ${Object.entries(agent.facts).map(([name, value]) => html`<dt>${name}</dt><dd>${value}</dd>`)}
          </dl>
        `}
      </div>
    </article>
  `;
}

function Shared({ steps, kinds, drafting, open, onToggle }) {
  const learned = kinds.filter((kind) => kind.learned);
  const documents = sum(kinds.map((kind) => ({ documents: kind.documents.length })), "documents");
  const sent = routes(steps);
  return html`
    <article class="shared">
      <div class="agent-head">
        <span class="eyebrow">Shared state</span>
        <button class="link shared-toggle" onClick=${onToggle} aria-expanded=${open}>${open ? "Hide the details" : "How they work together"}</button>
      </div>
      <div class="shared-row">
        <span class="shared-name">Memory</span>
        <span>${learned.length ? `${count(learned.length, "kind")} learned · ${count(documents, "document")}` : "Empty: nothing learned yet"}${open && html`<span class="shared-note">${MEMORY}</span>`}</span>
      </div>
      <div class="shared-row">
        <span class="shared-name">Board</span>
        <span>
          ${sent.length
            ? html`<span class="board-routes">${sent.map((route) => html`<span class=${`board-route agent-${route.from}`}>${ACTORS[route.from].name} → ${ACTORS[route.to].name} <b>${route.count}</b></span>`)}</span>`
            : html`<span class="quiet">${drafting ? "No messages yet" : "Opens when a draft is reviewed"}</span>`}
          ${open && html`<span class="shared-note">${BOARD}</span>`}
        </span>
      </div>
      ${open && html`<p class="shared-note">The agents never call each other. Code decides whose turn it is, and checks their work.</p>`}
    </article>
  `;
}

export function Team({ steps, kinds, live, drafting }) {
  const [open, setOpen] = useState(false);
  return html`
    <section class="team" aria-label="The team">
      ${AGENTS.map((agent) => html`<${Agent} key=${agent.id} agent=${agent} steps=${steps} live=${live} open=${open} />`)}
      <${Shared} steps=${steps} kinds=${kinds} drafting=${drafting} open=${open} onToggle=${() => setOpen(!open)} />
    </section>
  `;
}
