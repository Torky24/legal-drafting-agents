import { html, useState } from "../vendor/preact.js";
import { title } from "../format.js";
import { Icon } from "./icons.js";

export function Composer({ examples, onSend }) {
  const [text, setText] = useState("");
  const send = () => text.trim() && onSend(text.trim());
  const onKeyDown = (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) send();
  };

  return html`
    <div class="composer">
      <textarea rows="5" placeholder="Who are the parties, what happened and when, and what should the document ask for?" value=${text} onInput=${(event) => setText(event.currentTarget.value)} onKeyDown=${onKeyDown} aria-label="Case details"></textarea>
      <div class="row">
        ${examples.length > 0 && html`<span class="quiet">Try:</span>`}
        ${examples.map((example) => html`<button class="link" onClick=${() => setText(example.text)}>${title(example.name)}</button>`)}
        <span class="space"></span>
        <button class="button primary" disabled=${!text.trim()} onClick=${send}>Write the draft <${Icon} name="right" size=${15} /></button>
      </div>
    </div>
  `;
}
