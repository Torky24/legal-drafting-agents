import { html, useRef, useState } from "../vendor/preact.js";
import { bytes } from "../format.js";
import { Icon } from "./icons.js";

const TYPES = { md: "badge-blue", txt: "badge-teal" };
const extension = (name) => name.split(".").pop().toLowerCase();

function timeLeft(item) {
  if (!item.progress) return "Starting";
  const remaining = ((Date.now() - item.startedAt) / item.progress) * (1 - item.progress);
  return remaining < 1000 ? "Almost done" : `${Math.ceil(remaining / 1000)}s left`;
}

export function Dropzone({ accept = ["md", "txt"], maxSize = 1_000_000, onUpload, onChange }) {
  const [items, setItems] = useState([]);
  const [over, setOver] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const picker = useRef(null);
  const hint = `${accept.map((type) => `.${type}`).join(" or ")} files, up to ${bytes(maxSize)} each`;

  const patch = (id, changes) => setItems((current) => current.map((item) => (item.id === id ? { ...item, ...changes } : item)));

  const start = (item) => {
    patch(item.id, { status: "uploading", progress: 0, error: "", startedAt: Date.now() });
    onUpload(item.file, (progress) => patch(item.id, { progress }))
      .then(() => {
        patch(item.id, { status: "done", progress: 1 });
        setAnnouncement(`${item.name} uploaded`);
        onChange();
      })
      .catch((error) => {
        patch(item.id, { status: "failed", error: error.message });
        setAnnouncement(`${item.name} failed: ${error.message}`);
      });
  };

  const add = (files) => {
    const added = [...files].map((file) => {
      const item = { id: `${file.name}-${Date.now()}-${Math.random()}`, name: file.name, size: file.size, file, progress: 0, status: "uploading", startedAt: Date.now() };
      if (!accept.includes(extension(file.name))) return { ...item, status: "rejected", error: `Only ${hint.split(",")[0]} are accepted` };
      if (file.size > maxSize) return { ...item, status: "rejected", error: "Too large" };
      return item;
    });
    setItems((current) => [...current, ...added]);
    added.filter((item) => item.status === "uploading").forEach(start);
  };

  const onDrop = (event) => {
    event.preventDefault();
    setOver(false);
    add(event.dataTransfer.files);
  };

  return html`
    <div class="dropzone">
      <button
        class=${`drop-area ${over ? "drop-over" : ""}`}
        onClick=${() => picker.current.click()}
        onDragOver=${(event) => (event.preventDefault(), setOver(true))}
        onDragLeave=${() => setOver(false)}
        onDrop=${onDrop}
        aria-describedby="drop-hint"
      >
        <span class="fan" aria-hidden="true"><i></i><i></i><i></i></span>
        <span class="drop-title">${over ? "Drop to add them" : "Drop the firm's past documents here, or click to choose"}</span>
        <span class="quiet" id="drop-hint">${hint}</span>
      </button>
      <input ref=${picker} type="file" multiple hidden accept=${accept.map((type) => `.${type}`).join(",")} onChange=${(event) => (add(event.currentTarget.files), (event.currentTarget.value = ""))} />
      ${items.map(
        (item) => html`
          <div class=${`upload ${item.status}`} key=${item.id}>
            <span class=${`badge ${TYPES[extension(item.name)] || ""}`}>${extension(item.name).toUpperCase()}</span>
            <span class="upload-name" title=${item.name}>${item.name}</span>
            <span class="quiet">${bytes(item.size)}</span>
            <span class="upload-status">${item.status === "uploading" ? timeLeft(item) : item.status === "done" ? "Uploaded" : item.error}</span>
            ${item.status === "failed" && html`<button class="ghost" onClick=${() => start(item)} aria-label=${`Retry ${item.name}`}><${Icon} name="retry" size=${14} /> Retry</button>`}
            <button class="ghost" onClick=${() => setItems((current) => current.filter((other) => other.id !== item.id))} aria-label=${`Remove ${item.name} from this list`}><${Icon} name="close" size=${14} /></button>
            <span class="upload-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(item.progress * 100)}><i style=${`width:${item.progress * 100}%`}></i></span>
          </div>
        `
      )}
      <span class="visually-hidden" aria-live="polite">${announcement}</span>
    </div>
  `;
}
