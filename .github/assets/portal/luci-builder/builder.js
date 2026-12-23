"use strict";

const CATALOG_REPO = "Doanduy09/Duydoan-LuCI-Catalog";
const WORKFLOW_URL = `https://github.com/${CATALOG_REPO}/actions/workflows/jdc-imagebuilder.yml`;
const CUSTOM_WORKFLOW_URL = `https://github.com/${CATALOG_REPO}/actions/workflows/custom-imagebuilder.yml`;
const ALLOWED_IB_TAGS = {
  "ib-Duydoan-6.12-Filogic-MT7981-HNAT-WED": "mediatek/filogic",
  "ib-Duydoan-6.12-Filogic-MT7986-HNAT-WED": "mediatek/filogic",
  "ib-Duydoan-6.12-FullNSS-IPQ60xx": "qualcommax/ipq60xx",
  "ib-Duydoan-6.12-FullNSS-IPQ807x": "qualcommax/ipq807x",
  "ib-Duydoan-Master-MediaTek-Filogic-All": "mediatek/filogic",
  "ib-Duydoan-Master-MediaTek-MT7622": "mediatek/mt7622",
  "ib-Duydoan-Master-Qualcommax-IPQ50xx": "qualcommax/ipq50xx",
  "ib-Duydoan-Master-Ramips-MT7621": "ramips/mt7621",
  "ib-Duydoan-Master-IPQ40xx": "ipq40xx/generic",
  "ib-Duydoan-Master-x86-64": "x86/64",
  "ib-Duydoan-Master-Rockchip-ARMv8-All": "rockchip/armv8",
  "ib-Duydoan-WiFi7-QualcommBE-IPQ95xx": "qualcommbe/ipq95xx",
  "ib-Duydoan-WiFi7-QualcommBE-IPQ53xx": "qualcommbe/ipq53xx",
};
const IB_BATCH1_MAP = {
  "Duydoan-6.12-Filogic-MT7981-HNAT-WED": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7981-HNAT-WED" },
  "Duydoan-6.12-Filogic-MT7986-HNAT-WED": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7986-HNAT-WED" },
  "Duydoan-6.12-FullNSS-IPQ60xx": { prio: 1, target: "qualcommax/ipq60xx", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ60xx" },
  "Duydoan-6.12-FullNSS-IPQ807x": { prio: 1, target: "qualcommax/ipq807x", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ807x" },
  "Duydoan-Master-MediaTek-Filogic-All": { prio: 2, target: "mediatek/filogic", ibTag: "ib-Duydoan-Master-MediaTek-Filogic-All" },
  "Duydoan-Master-MediaTek-MT7622": { prio: 2, target: "mediatek/mt7622", ibTag: "ib-Duydoan-Master-MediaTek-MT7622" },
  "Duydoan-Master-Qualcommax-IPQ50xx": { prio: 2, target: "qualcommax/ipq50xx", ibTag: "ib-Duydoan-Master-Qualcommax-IPQ50xx" },
  "Duydoan-Master-Ramips-MT7621": { prio: 2, target: "ramips/mt7621", ibTag: "ib-Duydoan-Master-Ramips-MT7621" },
  "Duydoan-Master-IPQ40xx": { prio: 2, target: "ipq40xx/generic", ibTag: "ib-Duydoan-Master-IPQ40xx" },
  "Duydoan-Master-x86-64": { prio: 2, target: "x86/64", ibTag: "ib-Duydoan-Master-x86-64" },
  "Duydoan-Master-Rockchip-ARMv8-All": { prio: 2, target: "rockchip/armv8", ibTag: "ib-Duydoan-Master-Rockchip-ARMv8-All" },
  "Duydoan-WiFi7-QualcommBE-IPQ95xx": { prio: 3, target: "qualcommbe/ipq95xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ95xx" },
  "Duydoan-WiFi7-QualcommBE-IPQ53xx": { prio: 3, target: "qualcommbe/ipq53xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ53xx" },
};
const PRESETS = {
  lite: ["luci-app-statistics", "luci-app-nlbwmon"],
  mesh: ["luci-app-statistics", "luci-app-nlbwmon", "luci-app-iperf3-server", "luci-app-wolplus", "luci-app-sqm"],
  full: [
    "luci-app-statistics", "luci-app-nlbwmon", "luci-app-vnstat2",
    "luci-app-iperf3-server", "luci-app-wolplus", "luci-app-sqm",
    "luci-app-upnp", "luci-app-ddns", "luci-theme-design",
  ],
  clear: [],
};
const PROXY_MANAGERS = new Set([
  "luci-app-passwall", "luci-app-homeproxy", "luci-app-openclash",
  "luci-app-nikki", "luci-app-momo", "luci-app-meow", "luci-app-clashoo",
  "luci-app-xray", "luci-app-open-box", "luci-app-v2raya-nextgen", "luci-app-hijpass",
  "luci-app-ssr-plus", "luci-app-fchomo",
]);
const TOP_SUGGESTIONS = [
  { name: "luci-app-passwall2", label: "PassWall 2", desc: "Sing-Box + Nftables + Tiếng Việt — đã có sẵn ROM Nightly riêng.", src: "immortalwrt/luci", readyPw: true, heavy: true },
  { name: "luci-app-passwall", label: "PassWall 1", desc: "Bản PassWall cổ điển, phổ biến rộng rãi ở VN/Châu Á.", src: "immortalwrt/luci", enabled: true, heavy: true },
  { name: "luci-app-adguardhome", label: "AdGuard Home (ADG)", desc: "Chặn quảng cáo & lọc DNS toàn mạng với dashboard trực quan.", src: "immortalwrt/luci", enabled: true, heavy: true },
  { name: "luci-app-homeproxy", label: "HomeProxy", desc: "Proxy hiện đại nền sing-box từ ImmortalWrt (nhẹ, gọn).", src: "immortalwrt/luci", enabled: true, heavy: true },
  { name: "luci-app-openclash", label: "OpenClash", desc: "Giao diện Clash/Mihomo nhiều quy tắc định tuyến.", src: "immortalwrt/luci", enabled: true, heavy: true },
  { name: "luci-app-adblock", label: "Adblock", desc: "Chặn quảng cáo nhẹ ngay trên dnsmasq (hợp router Flash nhỏ).", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-banip", label: "banIP", desc: "Chặn IP tấn công brute-force & botnet từ WAN.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-mwan3", label: "MWAN3", desc: "Cân bằng tải / failover nhiều đường WAN (cáp quang + 4G/5G).", src: "immortalwrt/luci", enabled: true },
  { name: "luci-proto-wireguard", label: "WireGuard VPN", desc: "VPN tốc độ cao, nhẹ CPU, tích hợp sẵn giao thức LuCI.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-nikki", label: "Nikki (Mihomo)", desc: "Bản Mihomo/Clash thế hệ mới tối ưu tproxy/nftables.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-momo", label: "Momo", desc: "Proxy hiện đại nhẹ trên nền sing-box/mihomo.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-meow", label: "Meow", desc: "Proxy gọn nhẹ từ kho kiddin9/op-packages.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-clashoo", label: "Clashoo", desc: "Biến thể Clash gọn trong kho kiddin9/op-packages.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-xray", label: "luci-xray", desc: "Giao diện cấu hình Xray trực tiếp trong LuCI.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-open-box", label: "Open-Box", desc: "Proxy hỗ trợ x86_64/aarch64 từ kho kiddin9/op-packages.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-v2raya-nextgen", label: "v2rayA", desc: "Giao diện quản lý proxy trực quan nền web riêng.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-hijpass", label: "HiJpass", desc: "Proxy nhẹ nền firewall4 từ kho kiddin9/op-packages.", src: "kiddin9/op-packages", enabled: true },
  { name: "luci-app-ksmbd", label: "ksmbd (SMB/NAS)", desc: "Chia sẻ file qua mạng LAN tốc độ cao cho router có USB.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-diskman", label: "DiskMan", desc: "Quản lý ổ cứng / phân vùng USB trực tiếp trong LuCI.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-tailscale-community", label: "Tailscale VPN", desc: "Mesh VPN xuyên NAT cực dễ dùng (bản cộng đồng).", src: "immortalwrt/luci", enabled: true, heavy: true },
  { name: "luci-app-smartdns", label: "SmartDNS", desc: "DNS nội bộ nhanh nhất, chống DNS leak & lọc quảng cáo.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-mosdns", label: "MosDNS", desc: "Định tuyến DNS thông minh phân luồng nội địa/quốc tế.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-adblock-fast", label: "Adblock-Fast", desc: "Chặn quảng cáo DNS thế hệ mới, nhẹ & nhanh hơn Adblock.", src: "immortalwrt/luci", enabled: true },
  { name: "luci-app-lucky", label: "Lucky (Proxy/SSL)", desc: "Reverse Proxy, DDNS, SSL tự động, STUN, Port Forward.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-filetransfer", label: "FileTransfer", desc: "Upload/cài nhanh .apk/.ipk & tải file trực tiếp qua LuCI.", src: "kiddin9/op-packages", enabled: true },
  { name: "luci-app-ssr-plus", label: "SSR-Plus", desc: "Bộ proxy đa giao thức phổ biến từ kho kiddin9/op-packages.", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-fchomo", label: "FullCombo Shark!", desc: "Quản lý trực quan mihomo / FullCone NAT (luci-app-fchomo).", src: "kiddin9/op-packages", enabled: true, heavy: true },
  { name: "luci-app-dae", label: "Dae / Honk", desc: "Cần kernel bật eBPF/BTF (tránh đổi vermagic kernel).", src: "immortalwrt/luci", heavy: true, note: "Cần kernel BTF" },
];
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
  releaseAssets: [],
  evidenceMap: {},
  devices: [],
  deviceQuery: "",
  deviceName: "",
  hasCriticalFlash: false,
  profile: "",
  target: "",
  ibTag: null,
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
  return cleaned.slice(0, 32) || "OpenWrt-Doanduy";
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
  const storageEl = document.getElementById("storage-note");
  if (storageEl) {
    const proxyCount = chosen.filter((p) => PROXY_MANAGERS.has(p.name)).length;
    const overSmall = state.hasCriticalFlash && totalKb > 1200;
    storageEl.classList.toggle("is-flash-warn", overSmall || proxyCount > 1);
    if (proxyCount > 1) {
      storageEl.textContent = `⚠️ Đang chọn ${proxyCount} trình quản lý proxy cùng lúc — chỉ nên chọn 1 để tránh xung đột DNS/tproxy/firewall.`;
    } else if (overSmall) {
      storageEl.textContent = `⚠️ Đã chọn ~${fmtSize(totalKb)} trên router có cảnh báo Flash Guard — nên giảm gói hoặc dùng bộ Cơ bản nhẹ.`;
    } else if (state.profile) {
      storageEl.textContent = state.profile === "jdcloud_re-cs-02"
        ? "JDCloud RE-CS-02 dùng eMMC lớn (~2 GB overlay trống)."
        : state.hasCriticalFlash
          ? "⚠️ Thiết bị có cảnh báo Flash Guard — nên chọn ít gói nhẹ."
          : `Đã chọn: ${state.deviceName || state.profile}. Kiểm tra dung lượng Flash trước khi chọn nhiều gói nặng.`;
    }
  }

  const tagsEl = document.getElementById("selection");
  tagsEl.replaceChildren();
  if (!chosen.length) {
    tagsEl.appendChild(el("span", { class: "muted", text: "Chọn ít nhất 1 gói LuCI ở danh sách bên trái." }));
  } else {
    chosen.forEach((p) => tagsEl.appendChild(el("span", { class: "sel-tag", text: p.name })));
  }
  renderTopSuggestions();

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

  if (!state.profile) {
    cmdEl.textContent = "";
    reqEl.classList.add("hidden");
    copyBtn.disabled = true;
    return;
  }
  copyBtn.disabled = false;
  if (state.ibTag) {
    cmdEl.textContent = `gh workflow run custom-imagebuilder.yml --repo ${CATALOG_REPO} -f ib_tag=${state.ibTag} -f target=${state.target} -f profile=${state.profile} -f packages=${spec}`;
    reqEl.removeAttribute("href");
    reqEl.classList.add("hidden");
    return;
  }
  const baseArg = state.baseRun ? ` -f base_run_id=${state.baseRun}` : "";
  cmdEl.textContent = `gh workflow run jdc-imagebuilder.yml --repo ${CATALOG_REPO} -f packages=${spec}${baseArg}`;
  if (state.baseRun) {
    const issue = new URL(`https://github.com/${CATALOG_REPO}/issues/new`);
    issue.searchParams.set("title", `Custom firmware ${state.profile} ${spec} base ${state.baseRun}`);
    issue.searchParams.set("body", `Tạo ảnh thử ${state.profile} theo lựa chọn trên Firmware Finder.`);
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
          p.popular ? el("span", { class: "pill pill-pop", text: "⭐ Phổ biến nhất" }) : null,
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
    reqUrl.searchParams.set("title", `Đề xuất thêm gói ${item.n} cho ${state.profile || "25.12"}`);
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
  const topBox = document.getElementById("top-suggest-box");
  if (topBox) topBox.classList.toggle("hidden", !isCur);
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

function applySelectedDevice(dev, updateUrl = true) {
  state.profile = dev.pid;
  state.target = dev.target;
  state.ibTag = dev.ibTag;
  state.deviceName = dev.name;
  state.hasCriticalFlash = Boolean(dev.hasCriticalFlash);

  const label = dev.name && dev.name !== dev.pid ? `${dev.name} (${dev.pid})` : dev.pid;
  const h1 = document.getElementById("page-title");
  const sub = document.getElementById("page-subtitle");
  const sel = document.getElementById("device-select");
  if (sel && sel.value !== dev.pid) sel.value = dev.pid;
  const back = document.querySelector(".back-link");
  const host = document.getElementById("hostname");
  const storage = document.getElementById("storage-note");
  const flashNote = document.getElementById("device-flash-note");
  const runLink = document.getElementById("run-link");
  const statusText = document.getElementById("status");

  document.title = `Duydoan LuCI Customizer · ${dev.name || dev.pid}`;
  if (h1) h1.textContent = `Tùy chọn LuCI · ${dev.name || dev.pid}`;
  if (sub) sub.textContent = `${dev.pid} · ${dev.target} · ${dev.ibTag}`;
  if (back) back.href = `../?q=${encodeURIComponent(dev.pid)}`;
  if (host) host.value = dev.pid.replace(/[^a-zA-Z0-9-]/g, "-").slice(0, 32) || "OpenWrt-Doanduy";
  if (storage) {
    storage.textContent = dev.pid === "jdcloud_re-cs-02"
      ? "JDCloud RE-CS-02 dùng eMMC lớn (~2 GB overlay trống)."
      : state.hasCriticalFlash
        ? "⚠️ Thiết bị có cảnh báo Flash Guard — nên chọn ít gói nhẹ."
        : `Đã chọn: ${label}. Kiểm tra dung lượng Flash trước khi chọn nhiều gói nặng.`;
  }
  if (flashNote) {
    flashNote.textContent = state.hasCriticalFlash
      ? `⚠️ ${label} có lưu ý Flash Guard trên Firmware Finder — hạn chế thêm gói nặng.`
      : `Đang chọn ${label} · ImageBuilder tag: ${dev.ibTag}`;
  }
  if (runLink) runLink.href = CUSTOM_WORKFLOW_URL;
  renderTopSuggestions();
  renderDirectDownloads();
  if (statusText) {
    const branchLabel = dev.ibTag.includes("-6.12-")
      ? "25.12 K6.12"
      : dev.ibTag.includes("-WiFi7-")
        ? "qualcommbe-wifi7 K6.18"
        : "master K6.18";
    statusText.textContent = `Đóng gói nhanh cho ${dev.pid} từ prerelease ${dev.ibTag} (~45–75s lần đầu, ~9s khi trúng cache). Release ib-* được xuất tự động sau lượt build Nightly (${branchLabel}).`;
  }
  if (updateUrl) {
    try {
      const u = new URL(window.location.href);
      u.searchParams.set("profile", dev.pid);
      u.searchParams.set("target", dev.target);
      u.searchParams.set("ib_tag", dev.ibTag);
      window.history.replaceState(null, "", u.toString());
    } catch (_) {}
  }
  renderUciPreview();
  renderSummary();
}

function renderDeviceSelect() {
  const sel = document.getElementById("device-select");
  const countEl = document.getElementById("count-devices");
  if (!sel) return;
  const q = state.deviceQuery.toLowerCase();
  const list = state.devices.filter((d) => !q || `${d.name} ${d.pid} ${d.vendor} ${d.target} ${d.ibTag}`.toLowerCase().includes(q));
  if (countEl) countEl.textContent = `${state.devices.length} thiết bị`;
  sel.replaceChildren();
  if (!list.length) {
    sel.appendChild(el("option", { value: "", text: "Không tìm thấy thiết bị phù hợp" }));
    return;
  }
  for (const d of list) {
    const opt = el("option", {
      value: d.pid,
      text: `${d.name} — ${d.pid} (${d.target.split("/")[1]})`,
    });
    if (d.pid === state.profile) opt.selected = true;
    sel.appendChild(opt);
  }
}

function buildStem(name) {
  let s = String(name || "");
  for (const suf of [
    "-squashfs-sysupgrade.bin", "-squashfs-sysupgrade.itb", "-squashfs-sysupgrade.img.gz",
    "-sysupgrade.bin", "-sysupgrade.itb", "-sysupgrade.img.gz",
    "-squashfs-combined-efi.img.gz", "-squashfs-combined.img.gz",
    "-combined-efi.img.gz", "-combined.img.gz",
    "-squashfs-factory.bin", "-squashfs-factory.ubi", "-factory.bin", "-factory.ubi",
    "-initramfs-kernel.bin", "-initramfs.itb", "-initramfs.bin",
    ".evidence.json", ".manifest", ".sha256sums", ".bin", ".itb", ".ubi", ".img.gz",
  ]) {
    if (s.toLowerCase().endsWith(suf)) {
      s = s.slice(0, -suf.length);
      break;
    }
  }
  return s.replace(/-(?:squashfs-)?(?:sysupgrade|combined-efi|combined|factory|initramfs(?:-kernel)?)$/i, "");
}

function fileBadge(name) {
  const n = name.toLowerCase();
  if (n.endsWith(".manifest")) return "📋 packages.manifest";
  if (n.endsWith(".sha256sums")) return "🔐 SHA256SUMS";
  if (n.endsWith(".evidence.json")) return "🧾 evidence.json";
  if (n.includes("sysupgrade")) return "⬇️ Sysupgrade (Nâng cấp)";
  if (n.includes("combined-efi")) return "⬇️ Combined EFI (x86-64)";
  if (n.includes("combined")) return "⬇️ Combined BIOS (x86-64)";
  if (n.includes("factory")) return "⬇️ Factory (Cài lần đầu)";
  if (n.includes("initramfs")) return "⬇️ Initramfs (RAM)";
  return `⬇️ ${name}`;
}

function fmtDateVi(iso) {
  if (!iso) return "";
  try {
    return new Intl.DateTimeFormat("vi-VN", {
      timeZone: "Asia/Ho_Chi_Minh",
      day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(new Date(iso));
  } catch {
    return "";
  }
}

function renderDirectDownloads() {
  const box = document.getElementById("direct-downloads");
  if (!box) return;
  box.replaceChildren();
  const assets = state.releaseAssets || [];
  const pid = (state.profile || "").toLowerCase();
  const matchesProfile = (name) => {
    const n = name.toLowerCase();
    return n.startsWith(`doanduy-custom-${pid}-`) || n.startsWith(`doanduy-${pid}-`) || (pid === "wirelesstag_zx7981pd" && n.startsWith("doanduy-zx7981pd-custom-"));
  };
  const grouped = new Map();
  for (const a of assets) {
    if (!matchesProfile(a.name)) continue;
    const stem = buildStem(a.name);
    if (!grouped.has(stem)) grouped.set(stem, { stem, updatedAt: "", fw: [], meta: [] });
    const g = grouped.get(stem);
    if (a.updated_at && a.updated_at > g.updatedAt) g.updatedAt = a.updated_at;
    const n = a.name.toLowerCase();
    if (n.endsWith(".bin") || n.endsWith(".itb") || n.endsWith(".ubi") || n.endsWith(".img.gz")) g.fw.push(a);
    else if (n.endsWith(".manifest") || n.endsWith(".sha256sums") || n.endsWith(".evidence.json")) g.meta.push(a);
  }
  const builds = [...grouped.values()].filter((g) => g.fw.length > 0).sort((a, b) => (b.updatedAt || "").localeCompare(a.updatedAt || ""));
  if (!builds.length) {
    const msg = state.releaseError
      ? state.releaseError
      : `Chưa có bản build sẵn cho ${state.profile || "thiết bị này"}. Chạy lệnh build bên dưới (~1–1.5 phút) — toàn bộ file sẽ tự hiện ở đây.`;
    box.appendChild(el("small", { class: "muted", text: msg }));
    return;
  }
  for (const b of builds) {
    const ev = state.evidenceMap[b.stem] || null;
    const pkgMatch = b.stem.match(/-(\d+pkgs)-/);
    let slugPkgs = [];
    if (!(ev && ev.requested) && !pkgMatch) {
      const low = b.stem.toLowerCase();
      const rest = low.startsWith(`doanduy-custom-${pid}-`)
        ? b.stem.slice(`doanduy-custom-${pid}-`.length)
        : (low.startsWith(`doanduy-${pid}-`) ? b.stem.slice(`doanduy-${pid}-`.length) : "");
      if (rest && !rest.startsWith("custom-")) {
        slugPkgs = rest.replace(/-(sysupgrade|combined-efi|combined|factory)$/i, "").split("-").filter(Boolean);
      }
    }
    const pkgList = (ev && ev.requested) ? ev.requested : slugPkgs;
    const title = pkgList.length ? `${pkgList.length} gói LuCI` : (pkgMatch ? pkgMatch[1].replace("pkgs", " gói LuCI") : "Bản tùy biến");
    const metaParts = [];
    if (b.updatedAt) metaParts.push(fmtDateVi(b.updatedAt));
    if (ev && ev.timings && ev.timings.total_s) metaParts.push(`build ${ev.timings.total_s}s`);
    const fileRows = [];
    b.fw.sort((x, y) => Number(y.name.includes("sysupgrade")) - Number(x.name.includes("sysupgrade")));
    for (const a of b.fw) {
      const mb = (Number(a.size || 0) / (1024 * 1024)).toFixed(2);
      fileRows.push(el("a", {
        class: "dl-row",
        href: a.browser_download_url,
        target: "_blank",
        rel: "noopener noreferrer",
        title: a.name,
      }, [
        el("span", { class: "dl-row-label", text: fileBadge(a.name) }),
        el("span", { class: "dl-row-size", text: `${mb} MB` }),
      ]));
    }
    const metaRowNodes = b.meta.map((a) => el("a", {
      class: "dl-row is-meta",
      href: a.browser_download_url,
      target: "_blank",
      rel: "noopener noreferrer",
      title: a.name,
    }, [
      el("span", { class: "dl-row-label", text: fileBadge(a.name) }),
      el("span", { class: "dl-row-size", text: `${Math.max(1, Math.round(Number(a.size || 0) / 1024))} KB` }),
    ]));
    box.appendChild(el("div", { class: "build-card" }, [
      el("div", { class: "build-card-top" }, [
        el("strong", { text: `✅ ${title}` }),
        el("span", { class: "build-card-meta", text: metaParts.join(" · ") }),
      ]),
      pkgList.length ? el("div", { class: "build-pkg-tags" }, pkgList.map((p) => el("span", { class: "build-pkg-tag", text: p.replace(/^luci-(app|theme)-/, "") }))) : null,
      el("div", { class: "build-card-files" }, [...fileRows, ...metaRowNodes]),
      ev && ev.image_sha256 ? el("small", { class: "build-card-meta", text: `SHA-256: ${String(ev.image_sha256).slice(0, 16)}…` }) : null,
    ]));
  }
}

async function loadDirectReleases() {
  const CACHE_KEY = `custom_roms_assets_v1:${CATALOG_REPO}`;
  const TTL_MS = 5 * 60 * 1000;
  state.releaseError = "";
  try {
    const idxResp = await fetch("../data/custom-roms-index.json", { cache: "no-cache" });
    if (idxResp.ok) {
      const idx = await idxResp.json();
      if (Array.isArray(idx.assets)) {
        state.releaseAssets = idx.assets.filter((a) => a.browser_download_url && String(a.browser_download_url).startsWith(`https://github.com/${CATALOG_REPO}/releases/download/`));
        state.evidenceMap = (idx.evidence && typeof idx.evidence === "object") ? idx.evidence : {};
        renderDirectDownloads();
        return;
      }
    }
  } catch (_) {}
  try {
    const cached = JSON.parse(sessionStorage.getItem(CACHE_KEY) || "null");
    if (cached && Array.isArray(cached.assets) && (Date.now() - cached.ts) < TTL_MS) {
      state.releaseAssets = cached.assets;
      renderDirectDownloads();
      return;
    }
  } catch (_) {}
  try {
    const resp = await fetch(`https://api.github.com/repos/${CATALOG_REPO}/releases/tags/custom-roms`, { cache: "no-cache" });
    if (resp.status === 403 || resp.status === 429) {
      state.releaseError = "Tạm chạm giới hạn GitHub API (60 req/giờ/IP). Bấm 'Tất cả bản build ↗' phía trên để tải trực tiếp.";
    } else if (resp.ok) {
      const data = await resp.json();
      const assets = (data.assets || []).filter((a) => a.browser_download_url && String(a.browser_download_url).startsWith(`https://github.com/${CATALOG_REPO}/releases/download/`));
      state.releaseAssets = assets;
      try { sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), assets })); } catch (_) {}
    }
  } catch (_) {}
  renderDirectDownloads();
}

function renderTopSuggestions() {
  const grid = document.getElementById("top-suggest-grid");
  if (!grid) return;
  grid.replaceChildren();
  for (const s of TOP_SUGGESTIONS) {
    const isK9 = s.src === "kiddin9/op-packages";
    const isPicked = Boolean(s.enabled && state.selected.has(s.name));
    const action = s.readyPw
      ? el("a", {
          class: "suggest-link",
          href: `../?q=${encodeURIComponent(state.profile || "")}`,
          text: "Mở bản PassWall2 sẵn có →",
        })
      : s.enabled
        ? el("button", {
            type: "button",
            class: "suggest-link",
            text: isPicked ? "✓ Đã chọn (bấm để bỏ)" : "+ Tích chọn gói này",
            onclick: () => {
              if (state.selected.has(s.name)) state.selected.delete(s.name);
              else state.selected.add(s.name);
              renderCurated();
              renderSummary();
            },
          })
        : el("span", { class: "muted", text: s.note || "Đang chờ bổ sung core" });
    grid.appendChild(el("div", { class: "suggest-card" }, [
      el("strong", { text: s.label }),
      el("p", { text: s.desc }),
      el("div", { class: "pkg-pills" }, [
        el("span", { class: "pill " + (s.readyPw || s.enabled ? "pill-ok" : isK9 ? "pill-k9" : "pill"), text: s.readyPw ? "Có sẵn Nightly" : s.enabled ? "Có sẵn =m" : (s.note || "Chờ bật =m") }),
        el("span", { class: "pill", text: s.src }),
        s.heavy ? el("span", { class: "pill pill-warn", text: "Flash ≥128MB" }) : null,
      ]),
      el("div", { class: "suggest-card-actions" }, [action]),
    ]));
  }
}

async function init() {
  document.getElementById("device-search").addEventListener("input", (e) => {
    state.deviceQuery = e.target.value.trim();
    renderDeviceSelect();
    const sel = document.getElementById("device-select");
    if (sel && sel.value && sel.value !== state.profile) {
      const match = state.devices.find((d) => d.pid === sel.value);
      if (match) applySelectedDevice(match, true);
    }
  });
  document.getElementById("device-select").addEventListener("change", (e) => {
    const match = state.devices.find((d) => d.pid === e.target.value);
    if (match) applySelectedDevice(match, true);
  });
  document.getElementById("tab-curated").addEventListener("click", () => switchTab("curated"));
  document.getElementById("tab-kiddin9").addEventListener("click", () => switchTab("kiddin9"));
  document.getElementById("search-input").addEventListener("input", (e) => {
    state.query = e.target.value.trim();
    state.extLimit = EXT_PAGE_SIZE;
    if (state.tab === "curated") renderCurated();
    else renderKiddin9();
  });
  document.getElementById("preset-bar").addEventListener("click", (e) => {
    const btn = e.target.closest(".preset-btn");
    if (!btn) return;
    const presetKey = btn.dataset.preset;
    const list = PRESETS[presetKey];
    if (!list) return;
    const allowedSet = new Set(((state.catalog && state.catalog.packages) || []).map((p) => p.name));
    state.selected = new Set(list.filter((n) => allowedSet.has(n)));
    renderCurated();
    renderSummary();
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

  const params = new URLSearchParams(window.location.search);
  const qProfile = (params.get("profile") || "").trim();
  const qTarget = (params.get("target") || "").trim();
  const qIbTag = (params.get("ib_tag") || "").trim();

  renderUciPreview();

  const [catRes, devRes] = await Promise.allSettled([
    fetch("catalog.json", { cache: "no-cache" }),
    fetch("../data/devices.json", { cache: "no-cache" }),
  ]);

  if (devRes.status === "fulfilled" && devRes.value.ok) {
    try {
      const data = await devRes.value.json();
      const groups = data.groups || [];
      const seen = new Set();
      const items = [];
      for (const dev of data.devices || []) {
        if (!dev || !dev.pid || seen.has(dev.pid)) continue;
        let ibInfo = null;
        for (const b of dev.builds || []) {
          const g = groups[b.g];
          if (!g || !g.key) continue;
          const baseKey = String(g.key).replace(/-Passwall$/, "").replace(/^Duydoan-Master-Passwall-/, "Duydoan-Master-");
          const cand = IB_BATCH1_MAP[baseKey];
          if (cand && (!ibInfo || cand.prio < ibInfo.prio)) {
            ibInfo = cand;
          }
        }
        if (!ibInfo) continue;
        seen.add(dev.pid);
        items.push({
          pid: dev.pid,
          name: dev.name || dev.pid,
          vendor: dev.vendor || "",
          target: ibInfo.target,
          ibTag: ibInfo.ibTag,
          hasCriticalFlash: Boolean(dev.flash && dev.flash.c),
        });
      }
      items.sort((a, b) => a.name.localeCompare(b.name, "vi", { numeric: true }));
      state.devices = items;
    } catch (_) {}
  }

  let initial = null;
  if (qProfile && state.devices.length) {
    initial = state.devices.find((d) => d.pid === qProfile) || null;
  }
  if (!initial && /^[a-zA-Z0-9._-]+$/.test(qProfile) && ALLOWED_IB_TAGS[qIbTag] && ALLOWED_IB_TAGS[qIbTag] === qTarget) {
    initial = { pid: qProfile, name: qProfile, vendor: "", target: qTarget, ibTag: qIbTag, hasCriticalFlash: false };
    if (!state.devices.some((d) => d.pid === initial.pid)) state.devices.unshift(initial);
  }
  if (!initial && state.devices.length) {
    initial = state.devices[0];
  }
  if (!initial) {
    initial = {
      pid: "jdcloud_re-cs-02",
      name: "JDCloud RE-CS-02",
      vendor: "JDCloud",
      target: "qualcommax/ipq60xx",
      ibTag: "ib-Duydoan-6.12-FullNSS-IPQ60xx",
      hasCriticalFlash: false,
    };
    state.devices = [initial];
  }

  if (catRes.status === "fulfilled" && catRes.value.ok) {
    state.catalog = await catRes.value.json();
    state.catalog.packages = (state.catalog.packages || []).filter((p) => !p.hidden);
    (state.catalog.default_packages || []).forEach((n) => state.selected.add(n));
    renderCurated();
  }

  renderDeviceSelect();
  applySelectedDevice(initial, false);
  loadDirectReleases();
}

init();
