import { html } from "../vendor/preact.js";
import { api } from "../api.js";
import { Dropzone } from "./dropzone.js";
import { Icon } from "./icons.js";

export function UploadsResult({ uploads, onChanged }) {
  return html`
    <div class="sources">
      <${Dropzone} onUpload=${api.upload} onChange=${onChanged} />
      <p class="quiet">Drop any mix of the firm's past documents. You do not sort or label them: the learner reads each one, decides what kind of document it is, and builds a memory for each kind.</p>
      ${uploads.length > 0 &&
      html`
        <ul class="source-list">
          ${uploads.map(
            (name) => html`
              <li>
                <${Icon} name="file" size=${15} /><span>${name}</span>
                <em class="tag">Waiting to be sorted</em>
                <button class="icon-button" onClick=${() => api.removeUpload(name).then(onChanged)} aria-label=${`Remove ${name}`}><${Icon} name="close" size=${14} /></button>
              </li>
            `
          )}
        </ul>
      `}
    </div>
  `;
}
