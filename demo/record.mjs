import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const [, , browser, base, out, ...files] = process.argv;
const project = new URL("..", import.meta.url).pathname;
const slides = new URL("./slides.html", import.meta.url).href;
const FRAME_INTERVAL = 110;
const narration = JSON.parse(readFileSync(new URL("./narration.json", import.meta.url)));
const length = Object.fromEntries(narration.map((segment) => [segment.id, segment.seconds * 1000]));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, Math.max(0, ms)));

rmSync(`${out}/frames`, { recursive: true, force: true });
mkdirSync(`${out}/frames`, { recursive: true });
const chrome = spawn(browser, ["--headless", "--no-sandbox", "--remote-debugging-port=9340", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
await sleep(2000);
const targets = await (await fetch("http://127.0.0.1:9340/json")).json();
const socket = new WebSocket(targets.find((target) => target.type === "page").webSocketDebuggerUrl);
await new Promise((resolve) => (socket.onopen = resolve));
let id = 0;
const pending = new Map();
socket.onmessage = (message) => {
  const data = JSON.parse(message.data);
  if (data.id) pending.get(data.id)?.(data), pending.delete(data.id);
};
const send = (method, params = {}) => new Promise((resolve) => (pending.set(++id, resolve), socket.send(JSON.stringify({ id, method, params }))));
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.result?.value;
const find = (selector, text) => `[...document.querySelectorAll(${JSON.stringify(selector)})].find((node) => node.textContent.includes(${JSON.stringify(text)}) && !node.disabled)`;
const has = (text) => evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`);

const click = async (selector, text = "") => {
  const found = await evaluate(`(() => { const el = ${find(selector, text)}; if (!el) return false; el.scrollIntoView({ block: "nearest" }); el.style.boxShadow = "0 0 0 4px rgba(31, 92, 74, 0.35)"; return true; })()`);
  if (!found) return console.log("MISSING", selector, text);
  await sleep(550);
  await evaluate(`(() => { const el = ${find(selector, text)}; el.style.boxShadow = ""; el.click(); })()`);
};
const waitFor = async (text, seconds) => {
  for (let i = 0; i < seconds * 4; i++) {
    if (await has(text)) return true;
    await sleep(250);
  }
  console.log("TIMEOUT", text);
  return false;
};
const scroll = (selector, top) => evaluate(`document.querySelector(${JSON.stringify(selector)})?.scrollTo({ top: ${top}, behavior: "smooth" })`);

await send("Page.enable");
await send("Runtime.enable");
await send("DOM.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
const stage = (name) => readFileSync(`${project}legal_agent/stages/${name}.py`, "utf8");
const between = (text, from, to) => text.slice(text.indexOf(from), text.indexOf(to)).trim();
const trials = JSON.parse(readFileSync(`${project}results/evaluation.json`, "utf8"));
const each = (cell) => trials.map(cell);
const kinds = (trial) => Object.values(trial.kinds);
const sum = (items, key) => items.reduce((total, item) => total + item[key], 0);
const content = {
  source: `${between(stage("learn"), "def learn(", "def share(")}\n\n\n${between(stage("draft"), "def draft(", "def start(")}`,
  size: "Eight small folders, about 3,200 lines of Python. 84 tests, none of which call the API.",
  rows: [
    ["Documents sorted into the right kinds", ...each((trial) => (trial.sorted_correctly ? "yes" : "no"))],
    ["Case briefs set aside, not learned from", ...each((trial) => `${trial.briefs_set_aside} of 2`)],
    ["Both memories verified by code", ...each((trial) => (kinds(trial).every((kind) => kind.verified) ? "yes" : "no"))],
    ["Day zero, upload to verified memory", ...each((trial) => `${Math.round(trial.learn.seconds)} s · $${trial.learn.usd.toFixed(3)}`)],
    ["Held-out document: fixed lines reproduced", ...each((trial) => `${sum(Object.values(trial.held_out), "reproduced")} of ${sum(Object.values(trial.held_out), "fixed_lines")}`)],
    ["Field names the two kinds share", ...each((trial) => `${trial.shared.names_in_every_kind}`)],
    ["Personal values recorded / left in a template", ...each((trial) => `${sum(kinds(trial), "personal_values_recorded")} / ${sum(kinds(trial), "personal_values_in_template")}`)],
    ["Drafts passing every check first time", ...each((trial) => `${Object.values(trial.drafts).filter((draft) => draft.checks_passed_first_time).length} of 2`)],
    ["Reviewer's notes to the drafter / learner / lawyer", ...each((trial) => ["reviewer_to_drafter", "reviewer_to_learner", "reviewer_to_lawyer"].map((key) => sum(Object.values(trial.drafts), key)).join(" / "))],
    ["Time and cost per draft, with review", ...each((trial) => Object.values(trial.drafts).map((draft) => `${Math.round(draft.seconds)} s`).join(", ") + ` · $${(sum(Object.values(trial.drafts), "usd") / 2).toFixed(3)}`)],
  ],
};
const open = async (url) => {
  await send("Page.navigate", { url });
  await sleep(1500);
};
await open(slides);
await evaluate(`window.fill(${JSON.stringify(content)})`);

const started = Date.now();
const frames = [];
const marks = {};
let recording = true;
const capture = (async () => {
  while (recording) {
    const began = Date.now();
    const shot = await send("Page.captureScreenshot", { format: "jpeg", quality: 88 });
    if (!shot.result?.data) {
      await sleep(40);
      continue;
    }
    const name = `${String(frames.length).padStart(5, "0")}.jpg`;
    writeFileSync(`${out}/frames/${name}`, Buffer.from(shot.result.data, "base64"));
    frames.push({ name, at: began - started });
    await sleep(FRAME_INTERVAL - (Date.now() - began));
  }
})();
const now = () => Date.now() - started;
let free = 0;
const mark = (segment) => {
  marks[segment] = Math.max(now(), free);
  free = marks[segment] + length[segment] + 500;
  console.log("mark", segment, (marks[segment] / 1000).toFixed(1));
};
const until = (time) => sleep(time - now());

const present = async (segment) => {
  mark(segment);
  await evaluate(`window.show(${JSON.stringify(narration.find((entry) => entry.id === segment).slide)}, ${length[segment] / 1000})`);
  await until(free);
};
for (const segment of ["title", "approach", "anatomy", "agents", "exchange", "nouns", "structure", "template", "typed", "how_learn", "how_draft", "routes", "code"]) await present(segment);

await open(base);
await sleep(1000);
mark("intro");
await until(free);

mark("upload");
const root = (await send("DOM.getDocument")).result.root.nodeId;
const input = (await send("DOM.querySelector", { nodeId: root, selector: "input[type=file]" })).result.nodeId;
await send("DOM.setFileInputFiles", { nodeId: input, files });
await sleep(9000);
await click(".button.primary", "Build the memory");
await until(free);

mark("learn");
await until(free);

await waitFor("Checked the memory against the documents (claim for damages)", 300);
mark("second");
await until(free);

mark("verify");
await waitFor("Checked the memory against the documents (dismissal protection suit)", 300);
for (let i = 0; i < 480 && (await evaluate(`document.querySelectorAll(".avatar.running").length`)) > 0; i++) await sleep(250);
await sleep(1200);
await click(".step-toggle", "checks");
await until(free);

mark("memory");
await sleep(3500);
await scroll(".result-body", 420);
await sleep(5000);
await click(".pill", "Fields");
await sleep(6500);
await click(".pill", "Documents");
await sleep(2500);
await click(".record summary", "");
await sleep(4000);
await click(".kind", "Shared by every kind");
await sleep(9000);
await click(".kind", "");
await sleep(600);
await click(".pill", "Template");
await until(free);

mark("draft");
await click(".stage", "Draft");
await sleep(1200);
await click(".link", "New dismissal case");
await sleep(1800);
await click(".button.primary", "Write the draft");
await waitFor("Approve and download", 240);
await until(free);

mark("review");
await sleep(4000);
await scroll(".result-body", 520);
await sleep(7000);
await click(".button", "Edit first");
await sleep(1500);
await evaluate(`(() => { const area = document.querySelector(".editor"); const swap = [["Respectfully submitted,", "Respectfully submitted on behalf of the Plaintiff,"], ["**Attorney for Plaintiff**", "**Counsel for the Plaintiff**"]].find(([from]) => area.value.includes(from)); area.value = swap ? area.value.replace(swap[0], swap[1]) : area.value.trimEnd() + "\\n\\nFiled on behalf of the Plaintiff.\\n"; area.dispatchEvent(new Event("input", { bubbles: true })); area.scrollTop = area.scrollHeight; })()`);
await sleep(2500);
await click(".button.primary", "Approve my version");
await waitFor("Updated the lessons", 120);
await until(free);

mark("log");
await sleep(1500);
await click(".shared-toggle", "");
await sleep(11000);
await click(".pill", "Documents");
await sleep(5000);
await click(".icon-button[aria-label='Switch theme']");
await until(free);
await sleep(600);

await open(slides);
await evaluate(`window.fill(${JSON.stringify(content)})`);
for (const segment of ["results", "running", "limits", "production", "end"]) await present(segment);
await sleep(1200);

recording = false;
await capture;
const concat = frames.map((frame, index) => `file 'frames/${frame.name}'\nduration ${(((frames[index + 1]?.at ?? now()) - frame.at) / 1000).toFixed(3)}`).join("\n");
writeFileSync(`${out}/frames.txt`, `${concat}\nfile 'frames/${frames.at(-1).name}'\n`);
writeFileSync(`${out}/marks.json`, JSON.stringify(marks));
console.log("frames", frames.length, "seconds", (now() / 1000).toFixed(1));
socket.close();
chrome.kill();
