import { english } from "./english.js?v=20261224m";

const storageKey = "duydoan.portal.language";
const attributes = ["placeholder", "title", "aria-label"];
const original = new WeakMap();
const skip = "script,style,pre,code,textarea,.portal-language";
const css = document.createElement("link");
css.rel = "stylesheet";
css.href = new URL("./i18n.css?v=20261224g", import.meta.url);
document.head.append(css);

const picker = document.createElement("div");
picker.className = "portal-language";
picker.setAttribute("role", "group");
picker.setAttribute("aria-label", "Ngôn ngữ / Language");
for (const [lang, label] of [["vi", "Tiếng Việt"], ["en", "English"]]) {
  const button = document.createElement("button");
  button.type = "button";
  button.lang = lang;
  button.title = label;
  button.setAttribute("aria-label", label);
  button.textContent = lang.toUpperCase();
  button.addEventListener("click", () => {
    setLanguage(lang);
    try { localStorage.setItem(storageKey, lang); } catch { /* Private browsing */ }
  });
  picker.append(button);
}
(document.querySelector(".topbar-actions") || document.querySelector(".topbar-inner")).append(picker);

// Keep the latest source for each field. The portal can replace counts and status
// messages while English is active. Never write to form values, links or commands.
function translate(node, attr = "") {
  const value = attr ? node.getAttribute(attr) : node.data;
  if (!value) return;
  const fields = original.get(node);
  const saved = fields?.get(attr);
  let next;
  if (document.documentElement.lang === "en") {
    if (saved?.en === value) return;
    const key = value.trim();
    if (!key) return;
    const text = english(key);
    if (text === key) return;
    next = value.replace(key, () => text);
    if (!fields) original.set(node, new Map());
    original.get(node).set(attr, { vi: value, en: next });
  } else {
    if (saved?.en !== value) return;
    next = saved.vi;
    fields.delete(attr);
  }
  if (attr) node.setAttribute(attr, next);
  else node.data = next;
}

function visit(node) {
  if (node.nodeName === "TEXTAREA") {
    translate(node, "placeholder");
  } else if (node.nodeType === Node.TEXT_NODE) {
    translate(node);
  } else if (node.nodeType === Node.ELEMENT_NODE && !node.matches(skip)) {
    for (const attr of attributes) if (node.hasAttribute(attr)) translate(node, attr);
    for (const child of node.childNodes) visit(child);
  }
}

// The legacy generator still says this board has no PassWall release.
// Keep its installation instructions and correct only the obsolete availability claim.
function correctVap(root) {
  for (const lead of root.querySelectorAll(".critical-lead")) {
    const old = "Viettel vAP-120WD (NAND 128MB, RAM 128MB, MT7621) chỉ phát hành bản Thuần (No-PassWall) để bảo toàn RAM tránh OOM;";
    if (lead.textContent.startsWith(old)) {
      lead.textContent = lead.textContent.replace(old, "Viettel vAP-120WD (NAND 128MB, RAM 128MB, MT7621) nên dùng bản Thuần (No-PassWall) để giảm nguy cơ hết RAM;");
    }
  }
}
const deviceList = document.getElementById("device-list");
if (deviceList) {
  correctVap(deviceList);
  new MutationObserver(() => correctVap(deviceList)).observe(deviceList, { childList: true, subtree: true });
}

const observer = new MutationObserver(records => {
  observer.disconnect();
  try {
    for (const record of records) {
      const node = record.target;
      const element = node.parentElement && node.nodeType === Node.TEXT_NODE ? node.parentElement : node;
      if (!node.isConnected || element.closest(skip)) continue;
      if (record.type === "attributes") translate(node, record.attributeName);
      else if (record.type === "characterData") translate(node);
      else for (const child of record.addedNodes) if (child.isConnected) visit(child);
    }
  } finally {
    observeEnglish();
  }
});

function observeEnglish() {
  observer.observe(document.documentElement, {
    subtree: true, childList: true, characterData: true, attributeFilter: attributes,
  });
}

function setLanguage(lang) {
  observer.disconnect();
  const changed = document.documentElement.lang !== lang;
  document.documentElement.lang = lang;
  for (const button of picker.children) button.setAttribute("aria-pressed", String(button.lang === lang));
  if (changed || lang === "en") visit(document.documentElement);
  if (lang === "en") observeEnglish();
}

let initial = "vi";
try { if (localStorage.getItem(storageKey) === "en") initial = "en"; } catch { /* Use Vietnamese */ }
setLanguage(initial);
window.addEventListener("pageshow", event => {
  if (event.persisted) {
    try { setLanguage(localStorage.getItem(storageKey) === "en" ? "en" : "vi"); } catch { /* Keep selection */ }
  }
});
