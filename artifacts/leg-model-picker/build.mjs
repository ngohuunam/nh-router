import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const src = (name) => readFileSync(join(root, "src", name), "utf8");
const shell = src("shell.html");
const baseCss = src("base.css");
const baseJs = src("base.js");

const directions = [
  {
    file: "huong-a-combobox.html",
    title: "A · Combobox tại header",
    badge: "Hướng A · Combobox tại header",
    picker: "dir-a.html",
    css: "dir-a.css",
    js: "dir-a.js"
  },
  {
    file: "huong-b-modal.html",
    title: "B · Hộp thoại danh mục",
    badge: "Hướng B · Hộp thoại danh mục",
    picker: "dir-b.html",
    dialog: "dir-b.dialog.html",
    css: "dir-b.css",
    js: "dir-b.js"
  },
  {
    file: "huong-c-gan-day.html",
    title: "C · Gần đây + danh sách đầy đủ",
    badge: "Hướng C · Gần đây + danh sách đầy đủ",
    picker: "dir-c.html",
    css: "dir-c.css",
    js: "dir-c.js"
  }
];

for (const direction of directions) {
  const css = [baseCss, src(direction.css)].join("\n\n");
  const js = [baseJs, src(direction.js)].join("\n\n");
  const html = shell
    .split("{{TITLE}}").join(direction.title)
    .split("{{DIRECTION}}").join(direction.badge)
    .split("{{CSS}}").join(css)
    .split("{{PICKER}}").join(src(direction.picker))
    .split("{{DIALOG}}").join(direction.dialog ? src(direction.dialog) : "")
    .split("{{JS}}").join(js);
  writeFileSync(join(root, direction.file), html, "utf8");
  process.stdout.write(`built ${direction.file} (${html.length.toLocaleString("vi-VN")} chars)\n`);
}
