import { html, useEffect, useRef, useState } from "../vendor/preact.js";
import { clock, money, shorten, tokens } from "../format.js";
import { liveLine } from "../run.js";
import { Icon } from "./icons.js";

export const ACTORS = {
  you: { name: "You", icon: "user" },
  learner: { name: "Learner", icon: "book" },
  drafter: { name: "Drafter", icon: "edit" },
  reviewer: { name: "Reviewer", icon: "eye" },
  code: { name: "Code", icon: "code" },
};

export function Avatar({ actor, state = "" }) {
  return html`<span class=${`avatar avatar-${actor} ${state}`}><${Icon} name=${ACTORS[actor].icon} size=${15} /></span>`;
}

function Checks({ checks }) {
  return html`
    <ul class="checks">
      ${checks.map((check) => {
        const failed = check.findings.some((finding) => finding.severity === "error");
        return html`
          <li class=${failed ? "failed" : check.findings.length ? "noted" : "passed"}>
            <span class="check-mark"><${Icon} name=${failed ? "close" : "check"} size=${12} /></span>
            <span>${check.name}${check.findings.map((finding) => html`<span class="check-finding">${finding.message}</span>`)}</span>
          </li>
        `;
      })}
    </ul>
  `;
}

function Actions({ actions, tasks }) {
  const total = (key) => tasks.reduce((sum, task) => sum + task[key], 0);
  return html`
    <ul class="actions-taken">
      ${actions.map((action) => html`<li class=${action.status}>${action.text}</li>`)}
      <li class="actions-total">${tokens(total("tokens"))} tokens · ${money(total("cost"))}</li>
    </ul>
  `;
}

function Message({ step }) {
  return html`
    <li class="step message">
      <${Avatar} actor=${step.actor} />
      <div class="step-body">
        <div class="step-head">
          <span class="step-actor">${ACTORS[step.actor].name} <span class="step-to">→ ${ACTORS[step.to].name}</span></span>
        </div>
        <ul class="messages">
          ${step.messages.map((message) => html`<li>${message.section && html`<span class="message-section">${message.section.replace(/_/g, " ")}</span>`}${shorten(message.text, step.to === "you" ? 90 : 240)}</li>`)}
        </ul>
      </div>
    </li>
  `;
}

function Step({ step, elapsed }) {
  const running = step.status === "running";
  const checks = step.data.checks;
  const taken = step.tasks.flatMap((task) => task.actions);
  const actions = taken.length;
  const [open, setOpen] = useState(null);
  const expanded = open ?? (step.status === "failed" && Boolean(checks));
  const expandable = Boolean(checks) || actions > 0;
  const took = (running ? elapsed : step.end) - step.at;

  return html`
    <li class=${`step ${step.status}`}>
      <${Avatar} actor=${step.actor} state=${step.status} />
      <div class="step-body">
        <div class="step-head">
          <span class="step-actor">${ACTORS[step.actor].name}</span>
          ${took > 900 && html`<span class="step-time">${clock(took)}</span>`}
        </div>
        <p class=${`step-title ${running ? "shimmer" : ""}`}>${step.title}</p>
        ${running && html`<p class="step-live">${liveLine(step)}</p>`}
        ${!running && step.detail && html`<p class="step-detail">${step.detail}</p>`}
        ${expandable &&
        !running &&
        html`
          <button class="step-toggle" onClick=${() => setOpen(!expanded)} aria-expanded=${expanded}>
            <${Icon} name="down" size=${12} /> ${expanded ? "Hide" : "Show"} ${checks ? `the ${checks.length} checks` : actions === 1 ? "the one thing it did" : `the ${actions} things it did`}
          </button>
        `}
        ${expanded && !running && (checks ? html`<${Checks} checks=${checks} />` : html`<${Actions} actions=${taken} tasks=${step.tasks} />`)}
      </div>
    </li>
  `;
}

export function Activity({ steps, plan, elapsed }) {
  const list = useRef(null);
  const seen = new Set(steps.map((step) => step.actor));
  const upcoming = plan.filter((item) => !seen.has(item.actor));
  const progress = steps.map((step) => step.status).join();

  useEffect(() => {
    if (steps.some((step) => step.status === "running")) list.current.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
  }, [progress]);

  return html`
    <ol class="steps" ref=${list}>
      ${steps.map((step) => (step.messages ? html`<${Message} key=${step.id} step=${step} />` : html`<${Step} key=${step.id} step=${step} elapsed=${elapsed} />`))}
      ${upcoming.map(
        (item) => html`
          <li class="step upcoming">
            <${Avatar} actor=${item.actor} state="upcoming" />
            <div class="step-body">
              <div class="step-head"><span class="step-actor">${ACTORS[item.actor].name}</span></div>
              <p class="step-title">${item.title}</p>
            </div>
          </li>
        `
      )}
    </ol>
  `;
}
