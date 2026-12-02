import { html } from "../vendor/preact.js";

const PATHS = {
  user: "M10 10.5a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5zM4 16.5c.6-2.6 3-4 6-4s5.4 1.4 6 4",
  spark: "M10 3l1.7 5.3L17 10l-5.3 1.7L10 17l-1.7-5.3L3 10l5.3-1.7z",
  code: "M7.5 6.5 4 10l3.5 3.5M12.5 6.5 16 10l-3.5 3.5",
  book: "M10 6.2C8.6 5 6.6 4.5 4 4.5v10c2.6 0 4.6.5 6 1.7 1.4-1.2 3.4-1.7 6-1.7v-10c-2.6 0-4.6.5-6 1.7zM10 6.2v10",
  eye: "M2.8 10s2.6-4.8 7.2-4.8 7.2 4.8 7.2 4.8-2.6 4.8-7.2 4.8S2.8 10 2.8 10zM10 7.9a2.1 2.1 0 1 0 0 4.2 2.1 2.1 0 0 0 0-4.2z",
  check: "M4.5 10.5 8 14l7.5-8",
  close: "M5.5 5.5l9 9M14.5 5.5l-9 9",
  down: "M5.5 8 10 12.5 14.5 8",
  right: "M4.5 10h11M11 5.5l4.5 4.5-4.5 4.5",
  plus: "M10 4.5v11M4.5 10h11",
  copy: "M7 7V4.5h8.5V13H13M4.5 7H13v8.5H4.5z",
  download: "M10 4v8.5M6 9l4 4 4-4M4.5 15.5h11",
  edit: "M4.5 15.5l1-3.5 8-8 2.5 2.5-8 8zM12 5.5 14.5 8",
  retry: "M15.5 10a5.5 5.5 0 1 1-1.7-4M15.5 4v3h-3",
  file: "M6 3.5h5.5L15 7v9.5H6zM11.5 3.5V7H15",
  clock: "M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM10 6.8V10l2.2 1.6",
  sun: "M10 6.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10 2.5v1.5M10 16v1.5M2.5 10H4M16 10h1.5M4.7 4.7l1 1M14.3 14.3l1 1M4.7 15.3l1-1M14.3 5.7l1-1",
  moon: "M15.5 11.5A6 6 0 0 1 8.5 4.5a6 6 0 1 0 7 7z",
  warning: "M10 4l7 12H3zM10 9v3.5M10 14.2v.3",
};

export function Icon({ name, size = 16 }) {
  return html`
    <svg class="icon" width=${size} height=${size} viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d=${PATHS[name]} />
    </svg>
  `;
}
