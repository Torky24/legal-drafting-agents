import { html, useState } from "../vendor/preact.js";
import { Avatar } from "./activity.js";
import { Icon } from "./icons.js";
import { Markdown } from "./markdown.js";

function Notes({ notes }) {
  return html`
    <section class="notes">
      <h3>${notes.length} ${notes.length === 1 ? "note" : "notes"} for you</h3>
      <ul>
        ${notes.map(
          (note) => html`
            <li class=${note.urgent ? "urgent" : ""}>
              <${Avatar} actor=${note.from} />
              <p>${note.text}${note.hint && html`<span class="note-hint">${note.hint}</span>`}</p>
            </li>
          `
        )}
      </ul>
    </section>
  `;
}

function Part({ part, draft }) {
  const writing = part.id in draft.streams;
  const body = writing ? draft.streams[part.id] : part.body;
  const waiting = part.type === "written" && !writing && part.body === null;
  return html`
    <section class=${`part ${part.type} ${writing ? "writing" : ""}`}>
      <span class="part-tag">${part.type === "fixed" ? "template" : "drafter"}</span>
      <${Markdown} text=${[part.heading, body].filter(Boolean).join("\n\n")} streaming=${writing} />
      ${waiting && html`<div class="part-waiting"><i></i><i></i><i></i></div>`}
    </section>
  `;
}

function Values({ draft, knowledge }) {
  const calculated = new Set((knowledge?.calculations || []).map((calculation) => calculation.name));
  const items = [...(knowledge?.fields || []), ...(knowledge?.calculations || [])];
  return html`
    <dl class="values">
      ${items.map(
        (item) => html`
          <div class=${draft.values[item.name] ? "" : "absent"}>
            <dt>${item.label}${calculated.has(item.name) && html` <span class="tag">calculated</span>`}</dt>
            <dd>${draft.values[item.name] || "Not in the case details"}</dd>
          </div>
        `
      )}
    </dl>
  `;
}

export function DocumentResult({ draft, knowledge, notes = [], edited, onEdited }) {
  const [view, setView] = useState("Document");
  if (!draft) {
    return html`<div class="empty"><${Icon} name="file" size=${26} /><p>The draft appears here: the fixed sections at once, then each written section as the drafter writes it.</p></div>`;
  }
  if (edited !== null) return html`<div class="document"><textarea class="editor editor-tall" value=${edited} onInput=${(event) => onEdited(event.currentTarget.value)} aria-label="Edit the draft"></textarea></div>`;
  const filled = Object.keys(draft.values).length;
  return html`
    <div class="document">
      <div class="pills" role="tablist">
        ${["Document", "Fields"].map((name) => html`<button role="tab" aria-selected=${name === view} class=${`pill ${name === view ? "on" : ""}`} onClick=${() => setView(name)}>${name}${name === "Fields" ? html` <span class="pill-count">${filled}</span>` : ""}</button>`)}
      </div>
      ${view === "Fields"
        ? html`<${Values} draft=${draft} knowledge=${knowledge} />`
        : html`
            ${notes.length > 0 && html`<${Notes} notes=${notes} />`}
            <div class="paper page">${draft.parts.map((part) => html`<${Part} key=${part.id} part=${part} draft=${draft} />`)}</div>
          `}
    </div>
  `;
}

export function download(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}
