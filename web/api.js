const json = async (response) => {
  if (!response.ok) throw new Error((await response.text()) || response.statusText);
  return response.json();
};

const post = (url, body) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(json);

export const api = {
  config: () => fetch("/api/config").then(json),
  examples: () => fetch("/api/examples").then(json),
  overview: () => fetch("/api/memory").then(json),
  memory: (kind) => fetch(`/api/memory/${kind}`).then(json),
  runs: () => fetch("/api/runs").then(json),
  removeUpload: (name) => fetch(`/api/uploads/${encodeURIComponent(name)}`, { method: "DELETE" }).then(json),
  learn: () => post("/api/learn", {}),
  draft: (caseDetails) => post("/api/draft", { case_details: caseDetails }),
  approve: (kind, approval) => post(`/api/memory/${kind}/approve`, approval),
  upload,
};

function upload(file, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const form = new FormData();
    form.append("files", file);
    request.open("POST", "/api/uploads");
    request.upload.onprogress = (event) => event.lengthComputable && onProgress(event.loaded / event.total);
    request.onload = () => (request.status < 300 ? resolve() : reject(new Error("Upload failed")));
    request.onerror = () => reject(new Error("Upload failed: connection lost"));
    request.send(form);
  });
}

export function follow(runId, onEvents, onEnd) {
  const source = new EventSource(`/api/runs/${runId}/events`);
  let pending = [];
  let frame = 0;
  const flush = () => {
    frame = 0;
    if (pending.length) onEvents(pending);
    pending = [];
  };
  const close = () => {
    source.close();
    cancelAnimationFrame(frame);
  };
  source.onmessage = (message) => {
    pending.push(JSON.parse(message.data));
    frame ||= requestAnimationFrame(flush);
  };
  source.addEventListener("end", () => {
    close();
    flush();
    onEnd();
  });
  source.onerror = () => {
    close();
    flush();
    onEnd();
  };
  return close;
}
