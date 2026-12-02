import { html, useEffect, useRef, useState } from "../vendor/preact.js";
import { Icon } from "./icons.js";

export function Menu({ label, items, align = "left", empty = "Nothing here yet" }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);

  useEffect(() => {
    const close = (event) => !root.current?.contains(event.target) && setOpen(false);
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, []);

  const pick = (item) => () => {
    setOpen(false);
    item.onPick();
  };

  return html`
    <div class="menu-root" ref=${root} onKeyDown=${(event) => event.key === "Escape" && setOpen(false)}>
      <button class="menu-button" aria-haspopup="menu" aria-expanded=${open} onClick=${() => setOpen(!open)}>${label} <${Icon} name="down" size=${13} /></button>
      ${open &&
      html`
        <div class=${`menu menu-${align}`} role="menu">
          ${items.map(
            (item) => html`
              <button role="menuitem" class=${`menu-item ${item.selected ? "selected" : ""}`} onClick=${pick(item)}>
                ${item.icon && html`<${Icon} name=${item.icon} size=${14} />`}
                <span class="menu-label">${item.label}</span>
                ${item.detail && html`<span class="menu-detail">${item.detail}</span>`}
                ${item.selected && html`<${Icon} name="check" size=${14} />`}
              </button>
            `
          )}
          ${!items.length && html`<p class="menu-empty">${empty}</p>`}
        </div>
      `}
    </div>
  `;
}
