import { html } from "../vendor/preact.js";
import { Icon } from "./icons.js";
import { render } from "./markdown.js";

const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const plain = (heading) => heading.replace(/^#+\s*/, "");

function withFields(content, labels) {
  return render(content).replace(/\{([a-z][a-z0-9_]*)\}/g, (match, name) => `<span class="field-chip">${escape(labels[name] || name)}</span>`);
}

const OWNERS = { fixed: "Always the same · filled in by code", written: "Written for each case · by the drafter" };

function Template({ knowledge, labels, common }) {
  return html`
    <ol class="template">
      ${knowledge.sections.map(
        (section) => html`
          <li key=${section.id} class=${`template-section ${section.type}`}>
            <header>
              <h3>${plain(section.heading)}</h3>
              <span class="tag">${common ? "In every kind of document" : OWNERS[section.type]}</span>
            </header>
            ${section.type === "fixed"
              ? section.content.trim() && html`<div class="md template-fixed" dangerouslySetInnerHTML=${{ __html: withFields(section.content, labels) }} />`
              : html`<p class="template-guidance">${section.content}</p>`}
          </li>
        `
      )}
    </ol>
  `;
}

function Fields({ knowledge, shared }) {
  const everywhere = new Set((shared?.fields || []).map((field) => field.name));
  return html`
    <div class="field-list">
      ${knowledge.fields.map(
        (field) => html`
          <div key=${field.name} class="field-row" title=${field.description}>
            <span class="field-chip">${field.label}</span>
            <span class="field-kind">${field.type}${everywhere.has(field.name) ? " · every kind" : ""}${field.personal ? " · personal, example masked" : ""}</span>
            <span class="field-example">${field.example}</span>
          </div>
        `
      )}
      ${knowledge.calculations.map(
        (calculation) => html`
          <div key=${calculation.name} class="field-row">
            <span class="field-chip calculated">${calculation.label}</span>
            <span class="field-kind">calculated</span>
            <span class="field-example"><code>${calculation.formula}</code></span>
          </div>
        `
      )}
    </div>
  `;
}

function Documents({ knowledge, labels }) {
  return html`
    <div class="records">
      ${knowledge.records.map(
        (record) => html`
          <details key=${record.name} class="record">
            <summary>
              <${Icon} name="file" size=${15} />
              <span class="record-name">${record.name}</span>
              <span class=${`tag ${record.origin}`}>${record.origin === "approved" ? "Approved draft" : "Uploaded"}</span>
              <span class="quiet">${Object.keys(record.values).length} values</span>
            </summary>
            <dl>
              ${Object.entries(record.values).map(([name, value]) => html`<div><dt>${labels[name] || name}</dt><dd>${value}</dd></div>`)}
            </dl>
          </details>
        `
      )}
    </div>
  `;
}

function Lessons({ knowledge, shared }) {
  const lessons = [...knowledge.lessons, ...(shared?.lessons || []).map((lesson) => ({ ...lesson, everywhere: true }))];
  return html`
    <div class="lessons">
      ${lessons.length === 0 && html`<p class="quiet">No lessons yet. When you edit a draft before approving it, what your changes teach is recorded here.</p>`}
      ${lessons.map(
        (lesson) => html`
          <div class="lesson">
            <span class=${`tag ${lesson.seen > 1 ? "approved" : ""}`}>${lesson.seen > 1 ? `Rule · seen ${lesson.seen}×` : "Suggestion · seen once"}${lesson.everywhere ? " · every kind" : ""}</span>
            <p>${lesson.instruction}<span class="note-hint">${lesson.evidence}</span></p>
          </div>
        `
      )}
      ${knowledge.cautions.length > 0 && html`<h3>Mistakes in past documents that are not copied</h3>`}
      ${knowledge.cautions.map((caution) => html`<div class="lesson"><span class="tag">${caution.source}</span><p>${caution.text}</p></div>`)}
    </div>
  `;
}

export function MemoryResult({ knowledge, shared, common, tab, onTab }) {
  if (!knowledge || !(knowledge.fields.length || knowledge.sections.length || knowledge.lessons.length)) {
    return html`<div class="empty"><${Icon} name="spark" size=${26} /><p>The firm's memory appears here, piece by piece, as the learner builds it.</p></div>`;
  }
  const labels = Object.fromEntries([...knowledge.fields, ...knowledge.calculations].map((item) => [item.name, item.label]));
  const tabs = [
    { id: "Template", count: knowledge.sections.length },
    { id: "Fields", count: knowledge.fields.length + knowledge.calculations.length },
    !common && { id: "Documents", count: knowledge.records.length },
    { id: "Lessons", label: "Lessons and cautions", count: knowledge.lessons.length + knowledge.cautions.length + (shared?.lessons.length || 0) },
  ].filter(Boolean);
  const current = (tabs.find((candidate) => candidate.id === tab && candidate.count) || tabs.find((candidate) => candidate.count)).id;
  return html`
    <div class="memory">
      <div class="pills" role="tablist">
        ${tabs.map((candidate) => html`<button role="tab" aria-selected=${candidate.id === current} class=${`pill ${candidate.id === current ? "on" : ""}`} onClick=${() => onTab(candidate.id)}>${candidate.label || candidate.id} <span class="pill-count">${candidate.count}</span></button>`)}
      </div>
      ${current === "Template" && html`<${Template} knowledge=${knowledge} labels=${labels} common=${common} />`}
      ${current === "Fields" && html`<${Fields} knowledge=${knowledge} shared=${shared} />`}
      ${current === "Documents" && html`<${Documents} knowledge=${knowledge} labels=${labels} />`}
      ${current === "Lessons" && html`<${Lessons} knowledge=${knowledge} shared=${shared} />`}
    </div>
  `;
}
