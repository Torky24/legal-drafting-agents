import { html } from "../vendor/preact.js";
import { Icon } from "./icons.js";

export function StageBar({ stages, current, onPick }) {
  return html`
    <nav class="stagebar" aria-label="Stages">
      ${stages.map(
        (stage, index) => html`
          ${index > 0 && html`<span class=${`stage-link ${stages[index - 1].state === "done" ? "filled" : ""}`}></span>`}
          <button class=${`stage ${stage.state} ${stage.id === current ? "current" : ""}`} disabled=${stage.locked} onClick=${() => onPick(stage.id)} aria-current=${stage.id === current ? "step" : undefined}>
            <span class="stage-dot">${stage.state === "done" ? html`<${Icon} name="check" size=${16} />` : index + 1}</span>
            <span class="stage-text">
              <span class="stage-title">${stage.title}</span>
              <span class="stage-caption">${stage.caption}</span>
            </span>
          </button>
        `
      )}
    </nav>
  `;
}
