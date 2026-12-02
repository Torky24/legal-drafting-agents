import { html } from "../vendor/preact.js";

const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function inline(text) {
  return escape(text)
    .replace(/\[MISSING:\s*([^\]]+)\]/g, '<mark class="md-missing">Missing: $1</mark>')
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

function block(line) {
  const heading = line.match(/^(#{1,6})\s+(.*)$/);
  if (heading) return `<div class="md-h md-h${heading[1].length}">${inline(heading[2])}</div>`;
  if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) return '<hr class="md-rule" />';
  const item = line.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
  if (item) {
    const depth = Math.floor(item[1].length / 2);
    const bullet = /\d/.test(item[2]) ? item[2] : "•";
    return `<div class="md-item" style="--depth:${depth}"><span class="md-bullet">${bullet}</span><span>${inline(item[3])}</span></div>`;
  }
  if (!line.trim()) return '<div class="md-gap"></div>';
  return `<div class="md-line">${inline(line.trim())}</div>`;
}

export function render(text) {
  return (text || "").split("\n").map(block).join("");
}

export function Markdown({ text, streaming = false }) {
  const caret = streaming ? '<span class="caret"></span>' : "";
  return html`<div class="md" aria-busy=${streaming} dangerouslySetInnerHTML=${{ __html: render(text) + caret }} />`;
}
