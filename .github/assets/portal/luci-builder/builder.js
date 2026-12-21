"use strict";

const CATALOG_REPO = "Doanduy09/Duydoan-LuCI-Catalog";
const WORKFLOW_URL = `https://github.com/${CATALOG_REPO}/actions/workflows/jdc-imagebuilder.yml`;
const EXT_PAGE_SIZE = 40;

const state = {
  catalog: null,
  selected: new Set(),
  group: "all",
  query: "",
  tab: "curated",
  baseRun: null,
  extData: null,
  extLimit: EXT_PAGE_SIZE,
};

const el = (tag, attrs, children) => {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "text") node.textContent = v;
      else if (k === "class") node.className = v;
      else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, String(v));
    }
  }
  if (children) {
    for (const c of children) {
      if (c !== null && c !== undefined && c !== false) node.appendChild(c);
    }
  }
  return node;
};

const fmtSize = (kb) => (kb >= 1024 ? (kb / 1024).toFixed(1) + " MB" : kb + " KB");

function sanitizeIp(raw) {
  const v = (raw || "").trim();
  const parts = v.split(".");
  if (parts.length !== 4) return "192.168.1.1";
  const ok = parts.every((p) => /^\d{1,3}$/.test(p) && Number(p) >= 0 && Number(p) <= 255);
  return ok ? v : "192.168.1.1";
}

function sanitizeHostname(raw) {
  const cleaned = (raw || "").trim().replace(/[^a-zA-Z0-9-]/g, "");
  return cleaned.slice(0, 32) || "JDCloud-AX6600";
}

function renderUciPreview() {
  const ip = sanitizeIp(document.getElementById("lan-ip").value);
  const host = sanitizeHostname(document.getElementById("hostname").value);
  document.getElementById("uci-preview").textContent = [
    "#!/bin/sh",
    `uci set network.lan.ipaddr='${ip}'`,
    `uci set system.@system[0].hostname='${host}'`,
    "uci commit network",
    "uci commit system",
    "exit 0",
  ].join("\n");
}

function renderSummary() {
  const pkgs = (state.catalog && state.catalog.packages) || [];
  const chosen = pkgs.filter((p) => state.selected.has(p.name));
  const totalKb = chosen.reduce((sum, p) => sum + (Number(p.size_kb_est) || 0), 0);
  document.getElementById("sel-count").textContent = `${chosen.length} gói đã chọn`;
  document.getElementById("sel-size").textContent = `~${fmtSize(totalKb)} ước tính`;
  const pct = Math.min(100, Math.round((totalKb / 32768) * 100));
  document.getElementById("meter-fill").style.width = `${pct}%`;

  const tagsEl = document.getElementById("selection");
  tagsEl.replaceChildren();
  if (!chosen.length) {
    tagsEl.appendChild(el("span", { class: "muted", text: "Chọn ít nhất 1 gói LuCI ở danh sách bên trái." }));
  } else {
    chosen.forEach((p) => tagsEl.appendChild(el("span", { class: "sel-tag", text: p.name })));
  }

  const spec = chosen.map((p) => p.name).join(",");
  const cmdEl = document.getElementById("command");
  const reqEl = document.getElementById("request");
  const copyBtn = document.getElementById("copy");
  if (!chosen.length) {
    cmdEl.textContent = "";
    reqEl.classList.add("hidden");
    copyBtn.disabled = true;
    return;
  }

  copyBtn.disabled = false;
  const baseArg = state.baseRun ? ` -f base_run_id=${state.baseRun}` : "";
  cmdEl.textContent = `gh workflow run jdc-imagebuilder.yml --repo ${CATALOG_REPO} -f packages=${spec}${baseArg}`;
  if (state.baseRun) {
    const issue = new URL(`https://github.com/${CATALOG_REPO}/issues/new`);
    issue.searchParams.set("title", `JDC firmware ${spec} base ${state.baseRun}`);
    issue.searchParams.set("body", "Tạo ảnh thử JDCloud RE-CS-02 theo lựa chọn trên Firmware Finder.");
    reqEl.href = issue.toString();
    reqEl.classList.remove("hidden");
  } else {
    reqEl.removeAttribute("href");
    reqEl.classList.add("hidden");
  }
}

function renderCurated() {
  const grid = document.getElementById("panel-curated");
  grid.replaceChildren();
  if (!state.catalog) return;
  const q = state.query.toLowerCase();
  const list = state.catalog.packages.filter((p) => {
    if (state.group !== "all" && p.group !== state.group) return false;
    if (!q) return true;
    return `${p.name} ${p.label} ${p.desc} ${p.source}`.toLowerCase().includes(q);
  });
  document.getElementById("count-curated").textContent = String(state.catalog.packages.length);
  if (!list.length) {
    grid.appendChild(el("p", { class: "muted", text: "Không tìm thấy gói phù hợp. Thử chuyển sang tab Kho mở rộng kiddin9/op-packages." }));
    return;
  }
  for (const p of list) {
    const checked = state.selected.has(p.name);
    const cb = el("input", {
      type: "checkbox",
      checked: checked ? "checked" : null,
      onchange: (e) => {
        if (e.target.checked) state.selected.add(p.name);
        else state.selected.delete(p.name);
        card.classList.toggle("checked", e.target.checked);
        renderSummary();
      },
    });
    const isK9 = p.source === "kiddin9/op-packages";
    const card = el("label", { class: "pkg-card" + (checked ? " checked" : "") }, [
      cb,
      el("div", { class: "pkg-meta" }, [
        el("span", { class: "pkg-title", text: p.label }),
        el("span", { class: "pkg-name", text: p.name }),
        el("p", { class: "pkg-desc", text: p.desc }),
        el("div", { class: "pkg-pills" }, [
          el("span", { class: "pill " + (isK9 ? "pill-k9" : "pill-ok"), text: isK9 ? "kiddin9/op-packages" : "immortalwrt/luci" }),
          el("span", { class: "pill", text: fmtSize(p.size_kb_est || 0) }),
          p.needs_compat ? el("span", { class: "pill pill-warn", text: "cần luci-compat" }) : null,
          p.heavy ? el("span", { class: "pill pill-warn", text: "Dung lượng lớn" }) : null,
        ]),
      ]),
    ]);
    grid.appendChild(card);
  }
}

async function ensureKiddin9Loaded() {
  if (state.extData) return;
  const listEl = document.getElementById("kiddin9-list");
  listEl.replaceChildren(el("p", { class: "muted", text: "Đang tải danh mục 498 gói từ kiddin9/op-packages..." }));
  try {
    const resp = await fetch("kiddin9-all.json", { cache: "no-cache" });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    state.extData = await resp.json();
    document.getElementById("count-kiddin9").textContent = String(state.extData.count || state.extData.items.length);
  } catch {
    listEl.replaceChildren(el("p", { class: "muted", text: "Không tải được kiddin9-all.json." }));
  }
}

function renderKiddin9() {
  if (!state.extData) return;
  const listEl = document.getElementById("kiddin9-list");
  const moreBtn = document.getElementById("btn-more-kiddin9");
  listEl.replaceChildren();
  const q = state.query.toLowerCase();
  const curatedSet = new Set(((state.catalog && state.catalog.packages) || []).map((p) => p.name));
  const filtered = state.extData.items.filter((item) => !q || item.n.toLowerCase().includes(q));
  const slice = filtered.slice(0, state.extLimit);
  for (const item of slice) {
    const dir = item.p.replace(/\/Makefile$/, "");
    const treeUrl = `https://github.com/${state.extData.repo}/tree/${state.extData.commit || state.extData.ref}/${dir}`;
    const reqUrl = new URL(`https://github.com/${CATALOG_REPO}/issues/new`);
    reqUrl.searchParams.set("title", `Đề xuất thêm gói ${item.n} cho JDC AX6600`);
    reqUrl.searchParams.set("body", `Nguồn: ${state.extData.repo} (${item.p})\nYêu cầu kiểm tra phụ thuộc & vermagic trước khi thêm vào whitelist ImageBuilder.`);
    listEl.appendChild(
      el("div", { class: "ext-row" }, [
        el("div", null, [
          el("code", { text: item.n }),
          curatedSet.has(item.n) ? el("span", { class: "pill pill-ok", text: " Đã có ở tab 1" }) : null,
          item.i ? el("span", { class: "pill", text: " có trong immortalwrt/luci" }) : null,
        ]),
        el("div", { class: "ext-links" }, [
          el("a", { href: treeUrl, target: "_blank", rel: "noopener noreferrer", text: "Xem nguồn ↗" }),
          curatedSet.has(item.n) ? null : el("a", { href: reqUrl.toString(), target: "_blank", rel: "noopener noreferrer", text: "Đề xuất thêm" }),
        ]),
      ])
    );
  }
  if (filtered.length > state.extLimit) {
    moreBtn.textContent = `Hiển thị thêm (${filtered.length - state.extLimit} gói còn lại)`;
    moreBtn.classList.remove("hidden");
  } else {
    moreBtn.classList.add("hidden");
  }
}

async function switchTab(tab) {
  state.tab = tab;
  const isCur = tab === "curated";
  document.getElementById("tab-curated").classList.toggle("active", isCur);
  document.getElementById("tab-curated").setAttribute("aria-selected", String(isCur));
  document.getElementById("tab-kiddin9").classList.toggle("active", !isCur);
  document.getElementById("tab-kiddin9").setAttribute("aria-selected", String(!isCur));
  document.getElementById("panel-curated").classList.toggle("hidden", !isCur);
  document.getElementById("panel-kiddin9").classList.toggle("hidden", isCur);
  document.getElementById("group-chips").classList.toggle("hidden", !isCur);
  if (!isCur) {
    await ensureKiddin9Loaded();
    renderKiddin9();
  }
}

async function copyFrom(elementId, statusId, msgOk) {
  const txt = document.getElementById(elementId).textContent;
  const st = document.getElementById(statusId);
  if (!txt) return;
  try {
    await navigator.clipboard.writeText(txt);
    st.textContent = msgOk;
  } catch {
    document.getElementById(elementId).focus();
    st.textContent = "Hãy sao chép trực tiếp nội dung phía trên.";
  }
}

async function init() {
  document.getElementById("tab-curated").addEventListener("click", () => switchTab("curated"));
  document.getElementById("tab-kiddin9").addEventListener("click", () => switchTab("kiddin9"));
  document.getElementById("search-input").addEventListener("input", (e) => {
    state.query = e.target.value.trim();
    state.extLimit = EXT_PAGE_SIZE;
    if (state.tab === "curated") renderCurated();
    else renderKiddin9();
  });
  document.getElementById("group-chips").addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    state.group = btn.dataset.group;
    document.querySelectorAll("#group-chips .chip").forEach((c) => c.classList.toggle("active", c === btn));
    renderCurated();
  });
  document.getElementById("btn-more-kiddin9").addEventListener("click", () => {
    state.extLimit += EXT_PAGE_SIZE;
    renderKiddin9();
  });
  document.getElementById("lan-ip").addEventListener("input", renderUciPreview);
  document.getElementById("hostname").addEventListener("input", renderUciPreview);
  document.getElementById("copy").addEventListener("click", () => copyFrom("command", "copy-status", "Đã sao chép lệnh build."));
  document.getElementById("copy-uci").addEventListener("click", () => copyFrom("uci-preview", "copy-uci-status", "Đã sao chép script uci-defaults."));

  renderUciPreview();

  const [catRes, stRes] = await Promise.allSettled([
    fetch("catalog.json", { cache: "no-cache" }),
    fetch("status.json", { cache: "no-cache" }),
  ]);

  if (catRes.status === "fulfilled" && catRes.value.ok) {
    state.catalog = await catRes.value.json();
    (state.catalog.default_packages || []).forEach((n) => state.selected.add(n));
    renderCurated();
  }

  const statusText = document.getElementById("status");
  const runLink = document.getElementById("run-link");
  if (stRes.status === "fulfilled" && stRes.value.ok) {
    try {
      const s = await stRes.value.json();
      if (s.profile === "jdcloud_re-cs-02") {
        if (/^[0-9]{1,20}$/.test(s.latest_run_id)) {
          runLink.href = WORKFLOW_URL.replace("workflows/jdc-imagebuilder.yml", "runs/" + s.latest_run_id);
        }
        if (s.state === "verified" && /^[0-9]{1,20}$/.test(s.base_run_id)) {
          state.baseRun = s.base_run_id;
          statusText.textContent = "Bản nền ImageBuilder đã qua kiểm tra. Chủ kho có thể chạy đóng gói ngay.";
        } else if (s.state === "failed") {
          statusText.textContent = "Lượt build thử trước chưa qua kiểm tra. Đang chờ chạy lại bản nền kèm gói kiddin9.";
        } else {
          statusText.textContent = "Đang ở chế độ thử nghiệm: dùng lệnh gh workflow run bên dưới để chạy build nền kèm các gói kiddin9 đã chọn.";
        }
      }
    } catch {
      statusText.textContent = "Chưa đọc được status.json. Xem tiến độ trực tiếp trên GitHub Actions.";
    }
  } else {
    statusText.textContent = "Chưa đọc được trạng thái build. Xem chi tiết trên GitHub Actions.";
  }
  renderSummary();
}

init();
