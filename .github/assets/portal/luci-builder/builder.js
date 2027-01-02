"use strict";

const CATALOG_REPO = "Doanduy09/Duydoan-LuCI-Catalog";
const BUILD_RELAY_URL = "https://debian.tail4005ab.ts.net:10000";
const CUSTOM_WORKFLOW_URL = `https://github.com/${CATALOG_REPO}/actions/workflows/custom-imagebuilder.yml`;
const ALLOWED_IB_TAGS = {
  "ib-Duydoan-6.12-Filogic-MT7981-HNAT-WED": "mediatek/filogic",
  "ib-Duydoan-6.12-Filogic-MT7986-HNAT-WED": "mediatek/filogic",
  "ib-Duydoan-6.12-Filogic-MT7987-HNAT": "mediatek/filogic",
  "ib-Duydoan-6.12-FullNSS-IPQ50xx": "qualcommax/ipq50xx",
  "ib-Duydoan-6.12-FullNSS-IPQ60xx": "qualcommax/ipq60xx",
  "ib-Duydoan-6.12-FullNSS-IPQ807x": "qualcommax/ipq807x",
  "ib-Duydoan-Master-MediaTek-Filogic-All": "mediatek/filogic",
  "ib-Duydoan-Master-MediaTek-MT7622": "mediatek/mt7622",
  "ib-Duydoan-Master-Qualcommax-IPQ50xx": "qualcommax/ipq50xx",
  "ib-Duydoan-Master-Ramips-MT7621": "ramips/mt7621",
  "ib-Duydoan-Master-IPQ40xx": "ipq40xx/generic",
  "ib-Duydoan-Master-x86-64": "x86/64",
  "ib-Duydoan-Master-Airoha-EN7523": "airoha/en7523",
  "ib-Duydoan-Master-Rockchip-ARMv8-All": "rockchip/armv8",
  "ib-Duydoan-ZWRT-ZTE-ZX279133": "zte/zx279133",
  "ib-Duydoan-ZWRT-ZTE-ZX279132": "zte/zx279132",
  "ib-Duydoan-WiFi7-QualcommBE-IPQ95xx": "qualcommbe/ipq95xx",
  "ib-Duydoan-WiFi7-QualcommBE-IPQ53xx": "qualcommbe/ipq53xx",
};
const IB_BATCH1_MAP = {
  "Duydoan-6.12-Filogic-MT7981-HNAT-WED": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7981-HNAT-WED" },
  "Duydoan-6.12-Filogic-MT7986-HNAT-WED": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7986-HNAT-WED" },
  "Duydoan-6.12-Filogic-MT7987-HNAT": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7987-HNAT" },
  "Duydoan-6.12-FullNSS-IPQ50xx": { prio: 1, target: "qualcommax/ipq50xx", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ50xx" },
  "Duydoan-6.12-FullNSS-IPQ60xx": { prio: 1, target: "qualcommax/ipq60xx", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ60xx" },
  "Duydoan-6.12-FullNSS-IPQ807x": { prio: 1, target: "qualcommax/ipq807x", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ807x" },
  "Duydoan-Master-MediaTek-Filogic-All": { prio: 2, target: "mediatek/filogic", ibTag: "ib-Duydoan-Master-MediaTek-Filogic-All" },
  "Duydoan-Master-MediaTek-MT7622": { prio: 2, target: "mediatek/mt7622", ibTag: "ib-Duydoan-Master-MediaTek-MT7622" },
  "Duydoan-Master-Qualcommax-IPQ50xx": { prio: 2, target: "qualcommax/ipq50xx", ibTag: "ib-Duydoan-Master-Qualcommax-IPQ50xx" },
  "Duydoan-Master-Ramips-MT7621": { prio: 2, target: "ramips/mt7621", ibTag: "ib-Duydoan-Master-Ramips-MT7621" },
  "Duydoan-Master-IPQ40xx": { prio: 2, target: "ipq40xx/generic", ibTag: "ib-Duydoan-Master-IPQ40xx" },
  "Duydoan-Master-x86-64": { prio: 2, target: "x86/64", ibTag: "ib-Duydoan-Master-x86-64" },
  "Duydoan-Master-Airoha-EN7523": { prio: 2, target: "airoha/en7523", ibTag: "ib-Duydoan-Master-Airoha-EN7523" },
  "Duydoan-Master-Rockchip-ARMv8-All": { prio: 2, target: "rockchip/armv8", ibTag: "ib-Duydoan-Master-Rockchip-ARMv8-All" },
  "Duydoan-ZWRT-ZTE-ZX279133": { prio: 3, target: "zte/zx279133", ibTag: "ib-Duydoan-ZWRT-ZTE-ZX279133" },
  "Duydoan-ZWRT-ZTE-ZX279132": { prio: 3, target: "zte/zx279132", ibTag: "ib-Duydoan-ZWRT-ZTE-ZX279132" },
  "Duydoan-WiFi7-QualcommBE-IPQ95xx": { prio: 3, target: "qualcommbe/ipq95xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ95xx" },
  "Duydoan-WiFi7-QualcommBE-IPQ53xx": { prio: 3, target: "qualcommbe/ipq53xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ53xx" },
};
const PRESETS = {
  lite: ["luci-app-wolplus", "luci-app-upnp"],
  mesh: [],
  full: [
    "luci-app-statistics", "luci-app-nlbwmon", "luci-app-vnstat2",
    "luci-app-iperf3-server", "luci-app-wolplus",
    "luci-app-upnp", "luci-app-ddns", "luci-theme-design",
  ],
  clear: [],
};
const PROXY_ORDER = [
  "luci-app-passwall", "luci-app-homeproxy", "luci-app-ssr-plus", "luci-app-openclash",
  "luci-app-nikki", "luci-app-momo", "luci-app-meow", "luci-app-fchomo", "luci-app-clashoo",
  "luci-app-xray", "luci-app-open-box", "luci-app-v2raya-nextgen", "luci-app-hijpass",
];
const PROXY_MANAGERS = new Set(PROXY_ORDER);
const DNS_ORDER = [
  "luci-app-adguardhome", "luci-app-smartdns", "luci-app-mosdns",
  "luci-app-adblock-fast", "luci-app-adblock", "luci-app-banip",
];
const SHORT_LABEL = {
  "luci-app-passwall": "PassWall",
  "luci-app-homeproxy": "HomeProxy",
  "luci-app-ssr-plus": "SSR-Plus",
  "luci-app-openclash": "OpenClash",
  "luci-app-nikki": "Nikki",
  "luci-app-momo": "Momo",
  "luci-app-meow": "Meow",
  "luci-app-fchomo": "FullCombo Shark!",
  "luci-app-clashoo": "Clashoo",
  "luci-app-xray": "luci-xray",
  "luci-app-open-box": "Open-Box",
  "luci-app-v2raya-nextgen": "v2rayA",
  "luci-app-hijpass": "HiJpass",
  "luci-app-adguardhome": "AdGuard Home",
  "luci-app-smartdns": "SmartDNS",
  "luci-app-mosdns": "MosDNS",
  "luci-app-adblock-fast": "Adblock-Fast",
  "luci-app-adblock": "Adblock",
  "luci-app-banip": "banIP",
  "luci-theme-design": "Design",
  "luci-theme-alpha": "Alpha",
  "luci-theme-kucat": "KuCat",
  "luci-theme-material": "Material",
  "luci-app-tailscale-community": "Tailscale",
  "luci-proto-wireguard": "WireGuard",
  "luci-app-iperf3-server": "iPerf3",
  "luci-app-wolplus": "WOL Plus",
  "luci-app-timewol": "TimeWOL",
  "luci-app-ksmbd": "ksmbd",
  "luci-app-samba4": "Samba4",
  "luci-app-diskman": "DiskMan",
  "luci-app-filetransfer": "FileTransfer",
  "luci-app-fileassistant": "FileAssistant",
  "luci-app-filebrowser": "FileBrowser",
  "luci-app-openlist": "OpenList",
  "luci-app-hd-idle": "HD-Idle",
  "luci-app-statistics": "Statistics",
  "luci-app-nlbwmon": "Bandwidth",
  "luci-app-vnstat2": "vnStat2",
  "luci-app-netdata": "Netdata",
  "luci-app-ttyd": "TTYD",
  "luci-app-sqm": "SQM QoS",
  "luci-app-mwan3": "MWAN3",
  "luci-app-upnp": "UPnP",
  "luci-app-ddns": "DDNS",
  "luci-app-wol": "WOL",
  "luci-app-zerotier": "ZeroTier",
  "luci-app-frpc": "frpc",
  "luci-app-frps": "frps",
  "luci-app-cloudflared": "Cloudflared",
  "luci-app-socat": "Socat",
  "luci-app-lucky": "Lucky",
  "luci-app-eqos": "EQoS",
  "luci-app-watchcat": "Watchcat",
  "luci-app-usteer": "uSteer",
  "luci-app-dawn": "DAWN",
  "luci-app-aria2": "Aria2",
  "luci-app-transmission": "Transmission",
  "luci-app-arpbind": "ARP Bind",
  "luci-app-autoreboot": "AutoReboot",
  "luci-app-ramfree": "RAM Free",
};
const KNOWN_SLUGS = [
  "ssr-plus", "adblock-fast", "tailscale-community", "iperf3-server",
  "open-box", "v2raya-nextgen", "hd-idle", "theme-alpha", "theme-kucat",
  "theme-design", "theme-material", "alpha-config",
];
const EXT_PAGE_SIZE = 40;

const state = {
  catalog: null,
  selected: new Set(),
  query: "",
  tab: "curated",
  baseRun: null,
  extData: null,
  extLimit: EXT_PAGE_SIZE,
  releaseAssets: [],
  evidenceMap: {},
  releaseError: "",
  devices: [],
  rawDevices: [],
  rawGroups: [],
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
const fmtBytesMb = (b) => `${(Number(b || 0) / (1024 * 1024)).toFixed(2)} MB`;

function pkgShortLabel(p) {
  return SHORT_LABEL[p.name] || p.label.replace(/\s*\(.*\)\s*$/, "") || p.name.replace(/^luci-(app|theme|proto)-/, "");
}

function readNetwork() {
  const ip = document.getElementById("lan-ip").value.trim();
  const host = document.getElementById("hostname").value.trim();
  const wifiSsidEl = document.getElementById("wifi-ssid");
  const wifiKeyEl = document.getElementById("wifi-key");
  const wifiSsid = wifiSsidEl ? wifiSsidEl.value.trim() : "";
  const wifiKey = wifiKeyEl ? wifiKeyEl.value : "";
  const parts = ip.split(".");
  const malformed = !!ip && (parts.length !== 4 ||
    parts.some(p => !/^(0|[1-9]\d{0,2})$/.test(p) || Number(p) > 255));
  const first = Number(parts[0]);
  const reserved = !!ip && !malformed && (first === 0 || first === 127 || first >= 224);
  const badIp = malformed || reserved;
  const badHost = !!host && !/^[a-zA-Z0-9-]{1,32}$/.test(host);
  const ssidBytes = wifiSsid ? new TextEncoder().encode(wifiSsid).length : 0;
  const badWifiSsid = !!wifiSsid && (ssidBytes < 1 || ssidBytes > 32 || /[\x00\r\n]/.test(wifiSsid));
  const missingWifiKey = Boolean(wifiSsid && !wifiKey);
  const badWifiKey = missingWifiKey || (!!wifiKey && (wifiKey.length < 8 || wifiKey.length > 63 || /[^\x20-\x7e]/.test(wifiKey)));
  const privateWifi = Boolean(wifiSsid || wifiKey);
  const defaults = state.profile?.replace(/[^a-zA-Z0-9-]/g, "-").slice(0, 32);
  const net = {};
  if (ip && !badIp && ip !== "192.168.1.1") net.lan_ip = ip;
  if (host && !badHost && host !== "OpenWrt-Doanduy" && host !== defaults) net.hostname = host;
  if (wifiSsid && !badWifiSsid) net.wifi_ssid = wifiSsid;
  if (wifiKey && !badWifiKey) net.wifi_key = wifiKey;
  return {
    ip: ip || "192.168.1.1", host: host || "OpenWrt-Doanduy",
    badIp, badHost, badWifiSsid, badWifiKey, reserved, privateWifi, wifiSsid, wifiKey, net,
  };
}

function renderUciPreview() {
  const { ip, host, badIp, badHost, badWifiSsid, badWifiKey, reserved, privateWifi, wifiSsid, wifiKey, net } = readNetwork();
  const error = document.getElementById("network-error");
  const privNote = document.getElementById("wifi-privacy-note");
  if (privNote) privNote.classList.toggle("hidden", !privateWifi);
  document.getElementById("lan-ip").setAttribute("aria-invalid", String(badIp));
  document.getElementById("hostname").setAttribute("aria-invalid", String(badHost));
  const wsEl = document.getElementById("wifi-ssid");
  const wkEl = document.getElementById("wifi-key");
  if (wsEl) wsEl.setAttribute("aria-invalid", String(badWifiSsid));
  if (wkEl) wkEl.setAttribute("aria-invalid", String(badWifiKey));
  const anyBad = badIp || badHost || badWifiSsid || badWifiKey;
  error.classList.toggle("hidden", !anyBad);
  error.textContent = reserved ? "Địa chỉ IPv4 này thuộc dải đặc biệt. Hãy chọn IP LAN khác."
    : badIp ? "Nhập IPv4 hợp lệ, ví dụ 192.168.10.1. Không thêm số 0 ở đầu mỗi phần."
    : badHost ? "Hostname chỉ gồm 1–32 chữ cái không dấu, chữ số hoặc dấu gạch ngang."
    : badWifiSsid ? "Tên Wi-Fi phải từ 1–32 byte UTF-8 và không chứa xuống dòng."
    : badWifiKey ? (wifiSsid && !wifiKey ? "Khi đặt tên Wi-Fi riêng tư, bắt buộc nhập mật khẩu WPA2 (8–63 ký tự)." : "Mật khẩu Wi-Fi WPA2 phải từ 8–63 ký tự ASCII in được.") : "";
  document.getElementById("copy-uci").disabled = anyBad || Boolean(wifiKey);
  document.getElementById("network-fix").classList.toggle("hidden", !anyBad);
  const sum = document.querySelector("#defaults-details summary");
  if (sum) {
    sum.textContent = anyBad ? "Kiểm tra lại IP / Hostname / Wi-Fi" : (net.lan_ip || net.hostname || privateWifi)
      ? `⚙️ Đã đặt: ${[net.lan_ip ? `IP ${net.lan_ip}` : "", net.hostname ? `Host ${net.hostname}` : "", privateWifi ? "Wi-Fi riêng tư" : ""].filter(Boolean).join(" · ")}`
      : "Cấu hình IP / Hostname / Wi-Fi (nhúng thẳng vào ROM)";
  }
  const previewLines = [
    "#!/bin/sh",
    `uci set network.lan.ipaddr='${ip}'`,
    `uci set system.@system[0].hostname='${host}'`,
    "uci commit network",
    "uci commit system",
  ];
  if (privateWifi && !badWifiSsid && !badWifiKey) {
    previewLines.push(`# [PRIVATE BUILD ONLY] SSID: ${wifiSsid || "(giữ mặc định)"}`);
    if (wifiKey) previewLines.push("# [PRIVATE BUILD ONLY] WPA2-PSK: ******** (đã ẩn, không gửi GitHub)");
  }
  previewLines.push("exit 0");
  document.getElementById("uci-preview").textContent = anyBad ? "" : previewLines.join("\n");
}

function syncManualTextarea() {
  const ta = document.getElementById("manual-pkgs");
  if (!ta || document.activeElement === ta) return;
  ta.value = [...state.selected, ...invalidPackages].join(" ");
}

function makeChkPill(p) {
  const checked = state.selected.has(p.name);
  const isK9 = p.source === "kiddin9/op-packages";
  const cb = el("input", {
    type: "checkbox",
    checked: checked ? "checked" : null,
    onchange: (e) => {
      if (e.target.checked) state.selected.add(p.name);
      else state.selected.delete(p.name);
      pill.classList.toggle("checked", e.target.checked);
      syncManualTextarea();
      renderSummary();
    },
  });
  const pill = el("label", {
    class: "chk-pill" + (checked ? " checked" : ""),
    title: `${p.name} · ${p.desc} (${p.source}, ~${fmtSize(p.size_kb_est || 0)})`,
  }, [
    cb,
    el("span", { text: pkgShortLabel(p) }),
    isK9 ? el("span", { class: "chk-tag is-k9", text: "k9" }) : null,
  ]);
  return pill;
}

function renderPkgRows() {
  const rProxy = document.getElementById("row-proxy");
  const rDns = document.getElementById("row-dns");
  const rTheme = document.getElementById("row-theme");
  const rTools = document.getElementById("row-tools");
  if (!state.catalog || !rProxy) return;

  const q = state.query.toLowerCase();
  const all = state.catalog.packages || [];
  const byName = new Map(all.map((p) => [p.name, p]));
  document.getElementById("count-curated").textContent = String(all.length);

  const matchQ = (p) => !q || `${p.name} ${p.label} ${pkgShortLabel(p)} ${p.desc} ${p.source}`.toLowerCase().includes(q);

  rProxy.replaceChildren();
  rDns.replaceChildren();
  rTheme.replaceChildren();
  rTools.replaceChildren();

  if ((!q || "passwall2 passwall 2".includes(q)) && currentRoms().some(({ g }) => g.passwall)) {
    rProxy.appendChild(el("a", {
      class: "chk-pill is-link",
      href: "#default-roms",
      title: "Xem bản PassWall 2 của nhánh đang chọn trong mục ROM mặc định.",
    }, [
      el("span", { text: "PassWall 2" }),
      el("span", { class: "chk-tag is-ok", text: "Có bản tải" }),
    ]));
  }

  for (const name of PROXY_ORDER) {
    const p = byName.get(name);
    if (p && matchQ(p)) rProxy.appendChild(makeChkPill(p));
  }

  if (!q || "honk dae ebpf".includes(q)) {
    rProxy.appendChild(el("span", {
      class: "chk-pill is-disabled",
      title: "Không bật vì cần kernel DEBUG_INFO_BTF (tránh đổi vermagic kernel).",
    }, [
      el("span", { text: "Honk/Dae" }),
      el("span", { class: "chk-tag is-warn", text: "Cần BTF" }),
    ]));
  }

  const used = new Set([...PROXY_ORDER, ...DNS_ORDER]);
  for (const name of DNS_ORDER) {
    const p = byName.get(name);
    if (p && matchQ(p)) rDns.appendChild(makeChkPill(p));
  }

  for (const p of all) {
    if (used.has(p.name) || !matchQ(p)) continue;
    if (p.group === "theme") rTheme.appendChild(makeChkPill(p));
    else rTools.appendChild(makeChkPill(p));
  }
}

// Use the same group mapping for the selector, downloads and PassWall badge.
function deviceBranches(dev) {
  const byTag = new Map();
  for (const b of dev.builds || []) {
    const g = state.rawGroups[b.g];
    if (!g?.key || !b.f?.length) continue;
    const base = g.key.replace(/-Passwall$/, "").replace(/^Duydoan-Master-Passwall-/, "Duydoan-Master-");
    const ib = IB_BATCH1_MAP[base];
    if (!ib || ALLOWED_IB_TAGS[ib.ibTag] !== ib.target) continue;
    if (!byTag.has(ib.ibTag)) {
      const label = [g.short_label || base, "Kernel " + g.kernel].join(" · ");
      byTag.set(ib.ibTag, { ...ib, label, roms: [] });
    }
    byTag.get(ib.ibTag).roms.push({ b, g });
  }
  return [...byTag.values()].sort((a, b) => a.prio - b.prio);
}

function currentRoms() {
  const dev = state.devices.find(d => d.pid === state.profile);
  return dev?.branches.find(branch => branch.ibTag === state.ibTag)?.roms || [];
}

function renderBranches(branches) {
  const select = document.getElementById("ib-select");
  select.replaceChildren(...branches.map(b => new Option(b.label, b.ibTag)));
  select.value = state.ibTag;
  select.disabled = branches.length < 2;
  document.getElementById("ib-field").classList.toggle("hidden", !branches.length);
}

function renderDefaultRoms() {
  ui("source-mode").value = "defconfig_only";
  ui("source-passwall").checked = false;
  renderSource();
  compareImages();
  ui("kit-result").textContent = "";
  const box = document.getElementById("default-roms");
  const allLink = document.getElementById("default-roms-all");
  if (!box) return;
  box.replaceChildren();
  if (allLink) allLink.href = state.profile ? `../?q=${encodeURIComponent(state.profile)}` : "../";
  if (!state.profile) {
    box.textContent = "Chọn router để xem ROM mặc định.";
    return;
  }

  const pool = currentRoms();
  if (!pool.length) {
    box.appendChild(el("small", { class: "muted", text: "Không tìm thấy ROM mặc định cho thiết bị này trên Firmware Finder." }));
    return;
  }

  const cleanPick = pool.find((x) => !x.g.passwall) || null;
  const pwPick = pool.find((x) => x.g.passwall) || null;
  const picks = [cleanPick, pwPick].filter(Boolean);

  for (const { b, g } of picks) {
    const isPw = Boolean(g.passwall);
    const title = isPw ? "🛡️ ROM có PassWall 2" : "⚪ ROM Thuần (Không PassWall)";
    const meta = [g.short_label || g.branch, g.build_date, g.modem_version ? `Modem ${g.modem_version}` : ""].filter(Boolean).join(" · ");
    const files = (b.f || []).slice().sort((x, y) => Number(y[1] === "sysupgrade") - Number(x[1] === "sysupgrade"));
    const links = files.map((f) => {
      const [fname, ftype, fsize] = f;
      const lbl = ftype === "sysupgrade" ? `Sysupgrade (${fmtBytesMb(fsize)})`
        : ftype === "initramfs" ? `Initramfs (${fmtBytesMb(fsize)})`
        : ftype === "factory" ? `Factory (${fmtBytesMb(fsize)})`
        : `${ftype} (${fmtBytesMb(fsize)})`;
      return el("a", {
        class: "default-dl-btn" + (ftype === "sysupgrade" ? "" : " is-alt"),
        href: `${g.dl_base}${fname}`,
        target: "_blank",
        rel: "noopener noreferrer",
        title: fname,
        text: `⬇ ${lbl}`,
      });
    });
    box.appendChild(el("div", { class: "default-rom-card" + (isPw ? " is-pw" : "") }, [
      el("div", { class: "default-rom-head" }, [
        el("strong", { text: title }),
        el("span", { class: "pill " + (isPw ? "pill-ok" : ""), text: isPw ? "PassWall 2" : "Thuần" }),
      ]),
      el("span", { class: "default-rom-meta", text: meta }),
      releaseStatus(g),
      el("div", { class: "default-rom-links" }, links),
    ]));
  }
}

function isEmptyBuildAllowed(modemMode, doanduyModules) {
  return modemMode !== "doanduy" || Boolean(doanduyModules && doanduyModules !== "all");
}

function syncModemUrl(modemMode, modemProtos, doanduyModules) {
  if (!state.profile) return;
  try {
    const u = new URL(window.location.href);
    if (modemMode && modemMode !== "doanduy") u.searchParams.set("modem", modemMode);
    else u.searchParams.delete("modem");
    if (modemMode === "proto" && Array.isArray(modemProtos) && modemProtos.length) u.searchParams.set("protos", modemProtos.join(","));
    else u.searchParams.delete("protos");
    if (doanduyModules && doanduyModules !== "all") u.searchParams.set("ddmods", doanduyModules);
    else u.searchParams.delete("ddmods");
    if (u.toString() !== window.location.href) window.history.replaceState(null, "", u.toString());
  } catch (_) {}
}

let selectionKey = "";
function renderSummary() {
  const { badIp, badHost, badWifiSsid, badWifiKey, privateWifi, net } = readNetwork();
  const { modemMode, modemProtos, badModem, doanduyModules } = (typeof readModemSelection === "function") ? readModemSelection() : { modemMode: "doanduy", modemProtos: [], badModem: false, doanduyModules: "all" };
  syncModemUrl(modemMode, modemProtos, doanduyModules);
  const anyBad = badIp || badHost || badWifiSsid || badWifiKey || badModem;
  const allowEmpty = isEmptyBuildAllowed(modemMode, doanduyModules);
  const key = JSON.stringify([state.profile, state.ibTag, modemMode, modemProtos, doanduyModules || "all", ...state.selected]);
  if (selectionKey && key !== selectionKey) {
    const live = document.getElementById("live-result");
    const wasWatching = Boolean(buildController);
    stopBuildWatcher();
    if (wasWatching) {
      const log = live.querySelector("a") || el("a", { href: CUSTOM_WORKFLOW_URL, target: "_blank", rel: "noopener noreferrer", text: "GitHub Actions ↗" });
      live.className = "live-result is-waiting";
      live.replaceChildren("Đã dừng theo dõi. Bản build trước có thể vẫn đang chạy trên GitHub. ", log);
    } else {
      live.classList.add("hidden");
    }
  }
  selectionKey = key;
  const pkgs = (state.catalog && state.catalog.packages) || [];
  const chosen = pkgs.filter((p) => state.selected.has(p.name));
  const totalKb = chosen.reduce((sum, p) => sum + (Number(p.size_kb_est) || 0), 0);
  document.getElementById("sel-size").textContent = `~${fmtSize(totalKb)} ước tính`;
  checkSelection(totalKb);

  const storageEl = document.getElementById("storage-note");
  if (storageEl) {
    const proxyCount = chosen.filter((p) => PROXY_MANAGERS.has(p.name)).length;
    const overSmall = state.hasCriticalFlash && totalKb > 1200;
    const lang = document.documentElement.lang === "en" ? "en" : "vi";
    let audits = [];
    if (window.DDAdvisor && typeof window.DDAdvisor.auditSelection === "function") {
      audits = window.DDAdvisor.auditSelection({ proxyCount, totalKb, hasCriticalFlash: state.hasCriticalFlash, ibTag: state.ibTag, lang });
    } else {
      if (proxyCount > 1) audits.push({ level: "warn", text: `Đang chọn ${proxyCount} proxy — nên chọn 1.` });
      else if (overSmall) audits.push({ level: "warn", text: `Kiểm tra dung lượng trống trước khi thêm gói (~${fmtSize(totalKb)}).` });
    }
    if (audits.length) {
      storageEl.classList.remove("hidden");
      storageEl.classList.toggle("is-flash-warn", audits.some((a) => a.level === "warn"));
      storageEl.textContent = (audits[0].level === "warn" ? "⚠️ " : "ℹ️ ") + audits[0].text;
    } else {
      storageEl.classList.add("hidden");
      storageEl.classList.remove("is-flash-warn");
      storageEl.textContent = "";
    }
  }

  const presetBar = document.getElementById("preset-bar");
  if (presetBar && window.DDAdvisor && typeof window.DDAdvisor.buildSmartPresets === "function") {
    const lang = document.documentElement.lang === "en" ? "en" : "vi";
    const tgt = ALLOWED_IB_TAGS[state.ibTag] || "";
    const spKey = `${lang}:${tgt}`;
    if (presetBar.dataset.smartKey !== spKey) {
      presetBar.dataset.smartKey = spKey;
      presetBar.querySelectorAll(".is-smart").forEach((n) => n.remove());
      for (const sp of window.DDAdvisor.buildSmartPresets(tgt, lang)) {
        const btn = el("button", { type: "button", class: "preset-btn is-smart", text: sp.label });
        btn.dataset.smartId = sp.id;
        btn.dataset.smartPkgs = sp.packages.join(",");
        presetBar.appendChild(btn);
      }
    }
  }
  document.getElementById("sel-count").textContent = `${chosen.length} gói`;
  const tagsEl = document.getElementById("selection");
  tagsEl.replaceChildren();
  chosen.forEach((p) => tagsEl.appendChild(el("span", { class: "sel-tag", text: pkgShortLabel(p) })));

  const spec = chosen.map((p) => p.name).join(",");
  const cmdEl = document.getElementById("command");
  const reqEl = document.getElementById("request");
  const directBtn = document.getElementById("direct-build");
  const waitBtn = document.getElementById("wait-build");
  const copyBtn = document.getElementById("copy");
  directBtn.disabled = Boolean(buildController) || anyBad || !!invalidPackages.length || (!chosen.length && !allowEmpty);
  ui("owner-issue").disabled = directBtn.disabled || privateWifi || !state.ibTag || (!chosen.length && !allowEmpty);
  if (invalidPackages.length || (!chosen.length && !allowEmpty) || !state.profile || anyBad) {
    if (state.profile && !chosen.length && !allowEmpty && !anyBad && !invalidPackages.length) {
      const compat = ui("compatibility");
      if (compat && !compat.textContent.trim()) {
        compat.append(note("Cấu hình DoanDuy 5G + Auto-Mesh chuẩn (0 gói ngoài) đã có sẵn ngay tại khung ROM mặc định ở trên — tải trực tiếp không cần chờ build, hoặc chọn kịch bản / tích thêm gói để đóng gói riêng."));
      }
    }
    reqEl.removeAttribute("href");
    cmdEl.textContent = "";
    reqEl.classList.add("hidden");
    if (directBtn) directBtn.classList.add("hidden");
    if (waitBtn) waitBtn.classList.add("hidden");
    copyBtn.disabled = true;
    return;
  }
  copyBtn.disabled = privateWifi;
  if (state.ibTag) {
    if (privateWifi) {
      cmdEl.textContent = "# Chế độ Wi-Fi riêng tư: khóa xuất CLI/Issue/GitHub công khai. Hãy bấm Build ROM.";
      reqEl.removeAttribute("href");
    } else {
      const pkgSpec = spec || (allowEmpty ? "-" : "");
      const netCli = `${net.lan_ip ? ` -f lan_ip=${net.lan_ip}` : ""}${net.hostname ? ` -f hostname=${net.hostname}` : ""}`;
      const modemCli = (modemMode !== "doanduy" ? ` -f modem_mode=${modemMode}${modemMode === "proto" ? ` -f modem_protos=${modemProtos.join(",")}` : ""}` : "") + (doanduyModules && doanduyModules !== "all" ? ` -f doanduy_modules=${doanduyModules}` : "");
      cmdEl.textContent = `gh workflow run custom-imagebuilder.yml --repo ${CATALOG_REPO} -f ib_tag=${state.ibTag} -f target=${state.target} -f profile=${state.profile} -f packages=${pkgSpec}${modemCli}${netCli}`;
      const issue = new URL(`https://github.com/${CATALOG_REPO}/issues/new`);
      const issueSpec = spec || "-";
      const modemLabel = modemMode === "doanduy" ? "DoanDuy Modem 5G" : modemMode === "none" ? "Không cài trình quản lý modem" : `Giao thức rời (${modemProtos.join(", ")})`;
      const customModemPayload = {
        ...(modemMode !== "doanduy" ? { modem_mode: modemMode } : {}),
        ...(modemMode === "proto" ? { modem_protos: modemProtos } : {}),
        ...(doanduyModules && doanduyModules !== "all" ? { doanduy_modules: doanduyModules } : {}),
      };
      const customModemLine = Object.keys(customModemPayload).length
        ? `\nCustom-Modem: ${JSON.stringify(customModemPayload)}`
        : "";
      issue.searchParams.set("title", `Custom build ${state.profile} | ${state.ibTag} | ${state.target} | ${issueSpec}`);
      issue.searchParams.set("body", `Yêu cầu build ROM tùy biến cho **${state.deviceName || state.profile}** (\`${state.profile}\`).\n\n- ImageBuilder: \`${state.ibTag}\`\n- Target: \`${state.target}\`\n- Modem: \`${modemLabel}\`\n- Gói LuCI (${chosen.length}): \`${spec || "(trống)"}\`\n\n👉 Bấm **Create** / **Submit new issue** để GitHub Actions tự động đóng gói (~1–1.5 phút). Sau khi xong, bot sẽ gửi link tải \`.bin\` trực tiếp ngay tại Issue này.${customModemLine}`);
      reqEl.href = issue.toString();
    }
    if (directBtn) {
      directBtn.classList.remove("hidden");
      directBtn.textContent = privateWifi ? "🔒 Build ROM riêng tư" : "🚀 Build ROM";
    }
    reqEl.classList.add("hidden");
    if (waitBtn) waitBtn.classList.add("hidden");
    return;
  }
  const baseArg = state.baseRun ? ` -f base_run_id=${state.baseRun}` : "";
  cmdEl.textContent = `gh workflow run jdc-imagebuilder.yml --repo ${CATALOG_REPO} -f packages=${spec}${baseArg}`;
  reqEl.classList.add("hidden");
  if (directBtn) directBtn.classList.add("hidden");
  if (waitBtn) waitBtn.classList.add("hidden");
}

let pollTimer = null;
let countdownTimer = null;
// Match the filename contract in jdc_image.artifact_label, including cached
// builds where the same packages were requested in a different order.
function isCustomAsset(asset) {
  if (!asset?.name || !/^[a-zA-Z0-9_+.-]+$/.test(asset.name) || !(asset.size > 0)) return false;
  const url = String(asset.browser_download_url || "");
  for (const rel of ["custom-roms", "custom-roms-cdn"]) {
    const base = `https://github.com/${CATALOG_REPO}/releases/download/${rel}/`;
    if (url === base + asset.name || url === base + encodeURIComponent(asset.name)) return true;
  }
  if (url === `${BUILD_RELAY_URL}/public-dl/${encodeURIComponent(String(asset.run_id || ""))}/${asset.name}`) return true;
  const relayPrefix = `${BUILD_RELAY_URL}/public-dl/`;
  if (url.startsWith(relayPrefix)) {
    const rest = url.slice(relayPrefix.length);
    return /^[1-9][0-9]{4,19}\/[a-zA-Z0-9_+.-]+$/.test(rest) && rest.endsWith("/" + asset.name);
  }
  return Boolean((asset.storage_backend === "r2") && /^https:\/\/[^/]+\/custom-roms\/[1-9][0-9]{4,19}\/[a-zA-Z0-9_+.-]+$/.test(url));
}

async function firmwareMatcher(profile, packages, getRun, modemMode = "doanduy", modemProtos = [], doanduyModules = "all") {
  let expected;
  const labels = packages.map(name => name.replace(/^luci-app-/, "").replace(/^luci-/, ""));
  const modsVal = String(doanduyModules || "all").trim().toLowerCase();
  if (modemMode !== "doanduy" || modsVal !== "all") {
    let mSig;
    if (modsVal === "all") {
      if (modemMode === "doanduy") mSig = "all";
      else if (modemMode === "proto") mSig = "adshield,mwan,rf,sentinel,smarthome,sms";
      else mSig = "adshield,mwan,sentinel,smarthome";
    } else if (modsVal === "mesh" || modsVal === "none") {
      mSig = "";
    } else {
      mSig = modsVal.split(",").map(s => s.trim()).filter(s => s && s !== "mesh").sort().join(",");
    }
    const sig = `mode=${modemMode}|protos=${[...modemProtos].sort().join(",")}|mods=${mSig}|pkgs=${[...packages].sort().join(",")}`;
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(sig));
    const hash = Array.from(new Uint8Array(digest, 0, 5), b => b.toString(16).padStart(2, "0")).join("");
    expected = `custom-${packages.length}pkgs-${hash}`;
  } else {
    expected = labels.join("-");
    if (expected.length > 40) {
      const input = new TextEncoder().encode([...packages].sort().join(","));
      const digest = await crypto.subtle.digest("SHA-256", input);
      const hash = Array.from(new Uint8Array(digest, 0, 5), b => b.toString(16).padStart(2, "0")).join("");
      expected = `custom-${packages.length}pkgs-${hash}`;
    }
  }
  const prefix = `doanduy-custom-${profile}-`;
  return asset => {
    if (!isCustomAsset(asset) || !/\.(bin|itb|ubi|ubin|img\.gz|img|trx|tar)$/i.test(asset.name)) return false;
    const stem = buildStem(asset.name);
    if (!stem.startsWith(prefix)) return false;
    const run = stem.match(/-run(\d+)$/);
    if (!run || run[1] !== getRun()) return false;
    const label = stem.slice(prefix.length, -run[0].length);
    if (label === expected) return true;
    if (labels.join("-").length > 40) return false;
    const remaining = new Set(labels);
    let rest = label;
    while (rest) {
      const part = [...remaining].sort((a, b) => b.length - a.length)
        .find(value => rest === value || rest.startsWith(value + "-"));
      if (!part) return false;
      remaining.delete(part);
      rest = rest.slice(part.length + 1);
    }
    return remaining.size === 0;
  };
}

let buildController;
function stopBuildWatcher() {
  buildController?.abort();
  buildController = null;
  clearTimeout(pollTimer);
  pollTimer = null;
  clearInterval(countdownTimer);
  countdownTimer = null;
  const { badIp, badHost, badWifiSsid, badWifiKey, privateWifi } = readNetwork();
  const { modemMode, badModem, doanduyModules } = readModemSelection();
  const allowEmpty = isEmptyBuildAllowed(modemMode, doanduyModules);
  document.getElementById("direct-build").disabled = badIp || badHost || badWifiSsid || badWifiKey || badModem || !!invalidPackages.length || (!state.selected.size && !allowEmpty);
  ui("owner-issue").disabled = ui("direct-build").disabled || privateWifi || badModem || !state.ibTag || (!state.selected.size && !allowEmpty);
  document.getElementById("wait-build").textContent = "Chờ & lấy link tải";
}
function fmtClock(sec) {
  const s = Math.max(0, Math.abs(Math.round(sec)));
  const m = String(Math.floor(s / 60)).padStart(2, "0");
  const r = String(s % 60).padStart(2, "0");
  return `${m}:${r}`;
}
function renderCountdownBox(box, title, startMs, runUrl = "") {
  const update = () => {
    const clockText = fmtClock(Math.floor((Date.now() - startMs) / 1000));
    const clockEl = box.querySelector(".countdown");
    if (clockEl) clockEl.textContent = clockText;
  };
  box.className = "live-result is-waiting";
  box.classList.remove("hidden");
  box.replaceChildren(...[
    el("div", { class: "live-head" }, [
      el("strong", { text: title }),
      el("span", { class: "countdown", text: fmtClock(0), title: "Thời gian đã chờ" }),
    ]),
    runUrl ? el("a", { class: "dl-all-link", href: runUrl, target: "_blank", rel: "noopener noreferrer", text: "Log ↗" }) : null,
  ].filter(Boolean));
  if (countdownTimer) clearInterval(countdownTimer);
  countdownTimer = setInterval(update, 1000);
  update();
}
function renderDoneBox(box, fws, runUrl) {
  box.className = "live-result";
  box.classList.remove("hidden");
  box.replaceChildren(...[
    el("strong", { text: "✅ ROM sẵn sàng!" }),
    ...fws.map((a) => el("a", { class: "dl-row", href: a.browser_download_url, target: "_blank", rel: "noopener noreferrer", title: a.name }, [
      el("span", { class: "dl-row-label", text: fileBadge(a.name) }),
      el("span", { class: "dl-row-size", text: fmtBytesMb(a.size) }),
    ])),
    runUrl ? el("a", { class: "dl-all-link", href: runUrl, target: "_blank", rel: "noopener noreferrer", text: "Xem trên GitHub ↗" }) : null,
  ].filter(Boolean));
}

const TOKEN_KEY = `duydoan_gh_pat_v1:${CATALOG_REPO}`;
function getSavedToken() {
  try { return (localStorage.getItem(TOKEN_KEY) || "").trim(); } catch { return ""; }
}
function updateTokenUi(msg = "") {
  const sum = document.getElementById("token-summary");
  const st = document.getElementById("token-status");
  const has = Boolean(getSavedToken());
  if (sum) sum.textContent = has ? "🔑 Token: Đã bật" : "🔑 Token build thẳng";
  if (st) st.textContent = msg;
}

function startBuildWatcher() {
  return watchBuild("issue");
}

function triggerDirectBuild() {
  const { privateWifi } = readNetwork();
  return watchBuild(privateWifi ? "private_relay" : (getSavedToken() ? "github" : "relay"));
}

async function downloadPrivateAsset(url, token, filename, btn) {
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Đang tải...";
  try {
    const resp = await fetch(url, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      referrerPolicy: "no-referrer",
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const blob = await resp.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objUrl), 10000);
    btn.textContent = orig;
  } catch (e) {
    btn.textContent = `Lỗi tải (${e.message})`;
  } finally {
    btn.disabled = false;
  }
}

function renderPrivateDoneBox(box, fws, dlToken) {
  box.className = "live-result";
  box.classList.remove("hidden");
  box.replaceChildren(
    el("strong", { text: "🔒 ROM riêng tư sẵn sàng (tự xóa sau 30 phút)!" }),
    ...fws.map((a) => {
      const btn = el("button", {
        type: "button",
        class: "dl-row",
        title: a.name,
        onclick: () => downloadPrivateAsset(a.url, dlToken, a.name, btn),
      }, [
        el("span", { class: "dl-row-label", text: fileBadge(a.name) }),
        el("span", { class: "dl-row-size", text: fmtBytesMb(a.size) }),
      ]);
      return btn;
    }),
  );
}

async function watchBuild(mode) {
  if (sourceBuild()) return;
  const box = document.getElementById("live-result");
  const { profile, target, ibTag } = state;
  const packages = [...state.selected];
  const { badIp, badHost, badWifiSsid, badWifiKey, privateWifi, net } = readNetwork();
  const { modemMode, modemProtos, badModem, doanduyModules } = (typeof readModemSelection === "function") ? readModemSelection() : { modemMode: "doanduy", modemProtos: [], badModem: false, doanduyModules: "all" };
  const allowEmpty = isEmptyBuildAllowed(modemMode, doanduyModules);
  if (privateWifi && mode !== "private_relay") mode = "private_relay";
  if (invalidPackages.length || badIp || badHost || badWifiSsid || badWifiKey || badModem || !profile || !target || !ibTag || (!packages.length && !allowEmpty) || !box ||
      document.getElementById("ib-select").value !== ibTag ||
      document.getElementById("device-select").value !== profile) return;
  stopBuildWatcher();
  buildController = new AbortController();
  const { signal } = buildController;
  const start = Date.now();
  const api = `https://api.github.com/repos/${CATALOG_REPO}`;
  const headers = mode === "github" ? { Authorization: `Bearer ${getSavedToken()}` } : {};
  const inputs = {
    profile, target, ib_tag: ibTag, packages,
    modem_mode: modemMode,
    ...(modemMode === "proto" ? { modem_protos: modemProtos.join(",") } : {}),
    ...(doanduyModules && doanduyModules !== "all" ? { doanduy_modules: doanduyModules } : {}),
    ...net,
  };
  ui("owner-issue").disabled = true;
  ui("sent-config").classList.remove("hidden");
  ui("sent-config").replaceChildren(note("Cấu hình lúc gửi"), el("code", {
    text: [profile, ibTag, modemMode === "none" ? "Không dùng modem" : modemMode === "proto" ? "WWAN: " + modemProtos.join(",") : "DoanDuy Modem", packages.join(", ") || "0 gói", net.lan_ip || "192.168.1.1", readNetwork().host, privateWifi ? "Wi-Fi: PRIVATE (đã ẩn)" : ""].filter(Boolean).join(" · "),
  }));
  let runId = "";
  let runUrl = mode === "relay" ? "" : CUSTOM_WORKFLOW_URL;
  let isLocalBackend = false;
  let since = start;
  let matches;
  let failures = 0;
  let runComplete = false;
  let privateJobId = "";
  let privateDlToken = "";
  const title = mode === "private_relay"
    ? `🔒 Đang đóng gói ROM riêng tư · ${profile} · ${packages.length} gói`
    : `Đang chờ ROM · ${profile} · ${packages.length} gói`;
  document.getElementById("direct-build").disabled = true;
  if (mode === "issue") document.getElementById("wait-build").textContent = "Dừng chờ";
  renderCountdownBox(box, title, start);

  function finish(message) {
    stopBuildWatcher();
    const parts = [el("strong", { text: message })];
    if (mode !== "private_relay" && runUrl) {
      parts.push(el("a", { class: "dl-all-link", href: runUrl, target: "_blank", rel: "noopener noreferrer", text: "Kiểm tra trên GitHub ↗" }));
    }
    box.replaceChildren(...parts);
  }

  async function request(url, body) {
    const options = {
      cache: "no-cache",
      signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]),
      headers,
    };
    if (body) {
      options.method = "POST";
      options.headers = { ...headers, "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    const data = response.status === 204 ? {} : await response.json().catch(() => null);
    signal.throwIfAborted();
    if (!response.ok || !data || data.ok === false) throw new Error(data?.error || `HTTP ${response.status}`);
    return data;
  }

  try {
    if (mode !== "private_relay") {
      matches = await firmwareMatcher(profile, packages, () => runId, modemMode, modemProtos, doanduyModules || "all");
      signal.throwIfAborted();
    }
    if (mode === "private_relay") {
      const data = await request(`${BUILD_RELAY_URL}/private-build`, inputs);
      if (signal.aborted) return;
      if (!data.ok || !data.job_id || !data.download_token) throw new Error("Máy chủ riêng tư chưa sẵn sàng");
      privateJobId = String(data.job_id);
      privateDlToken = String(data.download_token);
      if (data.stats) renderLiveStats(data.stats);
      renderCountdownBox(box, title, start);
    } else if (mode !== "issue") {
      const data = mode === "relay"
        ? await request(`${BUILD_RELAY_URL}/build`, inputs)
        : await request(`${api}/actions/workflows/custom-imagebuilder.yml/dispatches`, {
            ref: "main", inputs: { ...inputs, packages: packages.join(",") || (allowEmpty ? "-" : "") },
          });
      if (signal.aborted) return;
      if (mode === "relay" && !data.ok) throw new Error("Thiếu xác nhận từ máy build");
      if (mode === "relay" && data.stats) renderLiveStats(data.stats);
      runId = String(data.run_id || data.workflow_run_id || "");
      since = Number(data.since_ms || start);
      isLocalBackend = data.storage_backend === "local" || data.storage_backend === "r2";
      runUrl = (!isLocalBackend && runId) ? `https://github.com/${CATALOG_REPO}/actions/runs/${runId}` : "";
      if (data.cache_hit && Array.isArray(data.assets) && data.assets.length) {
        const hitPrefix = `doanduy-custom-${profile.toLowerCase()}-`;
        const hitFws = data.assets.filter((a) => {
          if (!isCustomAsset(a) || !/\.(bin|itb|ubi|ubin|img\.gz|img|trx|tar)$/i.test(a.name)) return false;
          if (runId && matches) return matches(a);
          return a.name.toLowerCase().startsWith(hitPrefix);
        });
        if (hitFws.length) {
          stopBuildWatcher();
          const updated = [...(data.meta || []).filter(isCustomAsset), ...hitFws];
          const assets = new Map(updated.map((a) => [a.name, a]));
          state.releaseAssets = [...assets.values(), ...(state.releaseAssets || []).filter((a) => !assets.has(a.name))];
          renderDirectDownloads();
          renderDoneBox(box, hitFws, runUrl);
          loadDirectReleases(hitFws[0].name);
          return;
        }
      }
      renderCountdownBox(box, title, start, runUrl);
    }
  } catch (error) {
    if (signal.aborted) return;
    finish(`Chưa xác nhận được yêu cầu (${error.message}). Kiểm tra trước khi gửi lại.`);
    ui("fallback").open = true;
    return;
  }

  let localQueueActive = false;
  async function poll() {
    if (signal.aborted) return;
    const pollLimitMs = isLocalBackend && localQueueActive ? 2700000 : (mode === "relay" ? 900000 : 300000);
    if (Date.now() - start >= pollLimitMs) {
      finish("Chưa xác nhận được file ROM phù hợp trong thời gian chờ.");
      return;
    }
    try {
      if (mode === "private_relay") {
        const resp = await fetch(`${BUILD_RELAY_URL}/private-status/${encodeURIComponent(privateJobId)}`, {
          headers: { Authorization: `Bearer ${privateDlToken}` },
          cache: "no-store",
          referrerPolicy: "no-referrer",
          signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]),
        });
        const status = await resp.json().catch(() => null);
        signal.throwIfAborted();
        if (!resp.ok || !status || !status.ok) throw new Error(status?.error || `HTTP ${resp.status}`);
        if (status.status === "completed") {
          if (status.conclusion !== "success") {
            finish(`Build riêng tư thất bại (${status.error || status.conclusion || "lỗi"}). Không đẩy lên GitHub.`);
            return;
          }
          const files = (status.assets || []).map((a) => ({
            ...a,
            url: `${BUILD_RELAY_URL}/private-dl/${encodeURIComponent(privateJobId)}/${encodeURIComponent(a.name)}`,
          }));
          stopBuildWatcher();
          renderPrivateDoneBox(box, files, privateDlToken);
          return;
        }
        renderCountdownBox(box, title, start);
        failures = 0;
        pollTimer = setTimeout(poll, 2000);
        return;
      }
      let files = [];
      let meta = [];
      if (mode === "relay" || runId) {
        const query = new URLSearchParams({ profile, since_ms: String(since) });
        if (runId) query.set("run_id", runId);
        const status = mode === "relay"
          ? await request(`${BUILD_RELAY_URL}/status?${query}`)
          : await request(`${api}/actions/runs/${runId}`);
        if (signal.aborted) return;
        const id = String(status.run_id || status.id || "");
        if (runId && id && id !== runId) throw new Error("Mã build không khớp");
        if (status.storage_backend === "local" || status.storage_backend === "r2") isLocalBackend = true;
        localQueueActive = status.status === "queued" || status.status === "in_progress";
        if (!runId && id) {
          runId = id;
          runUrl = isLocalBackend ? "" : `https://github.com/${CATALOG_REPO}/actions/runs/${runId}`;
          renderCountdownBox(box, title, start, runUrl);
        }
        if (status.status === "completed") {
          runComplete = true;
          if (status.conclusion !== "success") {
            finish(`Build chưa thành công (${status.conclusion || "chưa có kết luận"}).`);
            return;
          }
          files = (status.assets || []).filter(matches);
          meta = status.meta || [];
        }
      }
      // GitHub may return 204 without a run ID. Never guess a run from its age.
      if (mode === "github" && !runId) {
        finish("GitHub không trả mã lần chạy. Hãy kiểm tra Actions trước khi gửi lại.");
        return;
      }
      if (mode !== "relay" && runComplete && !files.length && runId) {
        const release = await request(`${api}/releases/tags/custom-roms`);
        if (signal.aborted) return;
        files = (release.assets || []).filter(a => matches(a) && Date.parse(a.updated_at) >= since - 1000);
        meta = release.assets || [];
      }
      if (files.length) {
        stopBuildWatcher();
        const updated = [...meta.filter(isCustomAsset), ...files];
        const assets = new Map(updated.map(a => [a.name, a]));
        state.releaseAssets = [...assets.values(),
          ...(state.releaseAssets || []).filter(a => !assets.has(a.name))];
        renderDirectDownloads();
        renderDoneBox(box, files, runUrl);
        for (const delay of [15000, 60000, 150000]) {
          setTimeout(() => loadDirectReleases(files[0].name), delay);
        }
        return;
      }
      if (runComplete) {
        renderCountdownBox(box, "GitHub đã build xong · Đang chờ đồng bộ file ROM phù hợp", start, runUrl);
      } else if (failures) renderCountdownBox(box, title, start, runUrl);
      failures = 0;
    } catch (error) {
      if (signal.aborted) return;
      failures += 1;
      if (failures === 2) renderCountdownBox(box, `Đang thử lại · ${error.message}`, start, runUrl);
    }
    pollTimer = setTimeout(poll, Math.min(30000, (mode === "relay" ? 2000 : 12000) * 2 ** failures));
  }
  pollTimer = setTimeout(poll, mode === "issue" ? 0 : 2000);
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
  document.getElementById("panel-form").classList.toggle("hidden", !isCur);
  document.getElementById("panel-kiddin9").classList.toggle("hidden", isCur);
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

let hostnameEdited = false;

function clearDevice(message = "Chọn router để bắt đầu") {
  Object.assign(state, { profile: "", target: "", ibTag: "", deviceName: "", hasCriticalFlash: false });
  document.title = "Duydoan LuCI Customizer";
  document.getElementById("page-title").textContent = message;
  document.getElementById("page-subtitle").textContent = "Kiểm tra đúng phiên bản và bố cục phân vùng trước khi build.";
  document.querySelector(".back-link").href = "../";
  const note = document.getElementById("device-flash-note");
  note.textContent = "";
  note.classList.add("hidden");
  if (!hostnameEdited) document.getElementById("hostname").value = "OpenWrt-Doanduy";
  const url = new URL(location.href);
  for (const key of ["profile", "target", "ib_tag"]) url.searchParams.delete(key);
  if (url.href !== location.href) history.replaceState(null, "", url);
  renderBranches([]);
  renderPkgRows();
  renderDefaultRoms();
  renderDirectDownloads();
  renderUciPreview();
  renderSummary();
}

function applySelectedDevice(dev, updateUrl = true, branch = dev.branches[0]) {
  state.profile = dev.pid;
  state.target = branch.target;
  state.ibTag = branch.ibTag;
  state.deviceName = dev.name;
  state.hasCriticalFlash = Boolean(dev.hasCriticalFlash);

  const h1 = document.getElementById("page-title");
  const sub = document.getElementById("page-subtitle");
  const sel = document.getElementById("device-select");
  if (sel && sel.value !== dev.pid) sel.value = dev.pid;
  const back = document.querySelector(".back-link");
  const host = document.getElementById("hostname");
  const flashNote = document.getElementById("device-flash-note");

  document.title = `Duydoan LuCI Customizer · ${dev.name || dev.pid}`;
  if (h1) h1.textContent = dev.name || dev.pid;
  if (sub) sub.textContent = `${dev.pid} · ${state.target}`;
  if (back) back.href = `../?q=${encodeURIComponent(dev.pid)}`;
  if (host && !hostnameEdited) host.value = dev.pid.replace(/[^a-zA-Z0-9-]/g, "-").slice(0, 32) || "OpenWrt-Doanduy";
  if (flashNote) {
    const limitedRam = dev.pid === "viettel_vap-120wd" && currentRoms().some(({ g }) => g.passwall);
    flashNote.classList.toggle("hidden", !state.hasCriticalFlash && !limitedRam);
    flashNote.textContent = limitedRam
      ? "Viettel vAP-120WD có bản PassWall 2. Nên dùng bản thuần vì RAM chỉ có 128 MB."
      : state.hasCriticalFlash ? "Kiểm tra cảnh báo phần cứng và phân vùng trong Firmware Finder trước khi nạp." : "";
  }
  renderDefaultRoms();
  renderDirectDownloads();
  renderBranches(dev.branches);
  renderPkgRows();
  if (updateUrl) {
    try {
      const u = new URL(window.location.href);
      u.searchParams.set("profile", dev.pid);
      u.searchParams.set("target", state.target);
      u.searchParams.set("ib_tag", state.ibTag);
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
  const list = state.devices.filter(d => !q ||
    `${d.name} ${d.pid} ${d.vendor}`.toLowerCase().includes(q) ||
    d.branches.some(b => `${b.target} ${b.ibTag}`.toLowerCase().includes(q)));
  if (countEl) countEl.textContent = `${list.length}/${state.devices.length} thiết bị`;
  sel.replaceChildren();
  const prompt = new Option(list.length ? "Chọn router và phiên bản" : "Không tìm thấy thiết bị phù hợp", "");
  prompt.disabled = true;
  sel.appendChild(prompt);
  sel.disabled = !list.length;
  for (const d of list) {
    const opt = el("option", {
      value: d.pid,
      text: `${d.name} — ${d.pid} (${d.branches[0].target.split("/")[1]})`,
    });
    if (d.pid === state.profile) opt.selected = true;
    sel.appendChild(opt);
  }
  if (!sel.value || sel.value !== state.profile) sel.selectedIndex = 0;
}

function buildStem(name) {
  let s = String(name || "");
  for (const suf of [
    ".evidence.json", ".manifest", ".sha256sums", ".img.gz",
    ".bin", ".itb", ".ubi", ".ubin", ".img", ".trx", ".tar",
  ]) {
    if (s.toLowerCase().endsWith(suf)) {
      s = s.slice(0, -suf.length);
      break;
    }
  }
  return s.replace(/[-.](?:(?:squashfs|ext4|initramfs|ubifs|erofs|f2fs|jffs2(?:-[a-z0-9]+)?|vfat)-)?(?:sysupgrade|combined-efi|combined|factory|initramfs(?:-kernel)?|kernel|recovery)$/i, "");
}

function parseSlugPackages(raw) {
  let rem = raw.replace(/-(sysupgrade|combined-efi|combined|factory)$/i, "");
  const out = [];
  for (const k of KNOWN_SLUGS) {
    const re = new RegExp(`(?:^|-)${k}(?=-|$)`, "g");
    if (re.test(rem)) {
      out.push(k);
      rem = rem.replace(re, "-");
    }
  }
  for (const tok of rem.split("-")) {
    if (tok) out.push(tok);
  }
  return out;
}

function fileBadge(name) {
  const n = name.toLowerCase();
  if (n.endsWith(".manifest")) return "📋 packages.manifest";
  if (n.endsWith(".sha256sums")) return "🔐 SHA256SUMS";
  if (n.endsWith(".evidence.json")) return "🧾 evidence.json";
  if (n.includes("sysupgrade")) return "⬇️ Sysupgrade";
  if (n.includes("combined-efi")) return "⬇️ Combined EFI";
  if (n.includes("combined")) return "⬇️ Combined BIOS";
  if (n.includes("factory")) return "⬇️ Factory";
  if (n.includes("initramfs")) return "⬇️ Initramfs";
  if (/-kernel\./.test(n)) return "⬇️ Kernel";
  if (/-recovery\./.test(n)) return "⬇️ Recovery";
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
  const sum = document.getElementById("custom-history-summary");
  if (!box) return;
  box.replaceChildren();
  if (!state.profile) {
    if (sum) sum.textContent = "Lịch sử ROM tùy biến";
    return;
  }
  const assets = (state.releaseAssets || []).filter(isCustomAsset);
  const pid = (state.profile || "").toLowerCase();
  // Stock PIDs can prefix another layout (e.g. ax3000t and ax3000t-ubootmod).
  const longer = state.rawDevices.map(d => d.pid?.toLowerCase()).filter(id => id?.startsWith(pid + "-"));
  const matchesProfile = (name) => {
    const n = name.toLowerCase();
    if (pid === "wirelesstag_zx7981pd" && n.startsWith("doanduy-zx7981pd-custom-")) return true;
    const tail = n.replace(/^doanduy-(?:custom-)?/, "");
    return tail !== n && tail.startsWith(pid + "-") && !longer.some(id => tail.startsWith(id + "-"));
  };
  const grouped = new Map();
  for (const a of assets) {
    const recorded = state.evidenceMap[buildStem(a.name)]?.profile;
    if (recorded ? recorded !== state.profile : !matchesProfile(a.name)) continue;
    const stem = buildStem(a.name);
    if (!grouped.has(stem)) grouped.set(stem, { stem, updatedAt: "", fw: [], meta: [] });
    const g = grouped.get(stem);
    if (a.updated_at && a.updated_at > g.updatedAt) g.updatedAt = a.updated_at;
    const n = a.name.toLowerCase();
    if (/\.(bin|itb|ubi|ubin|img\.gz|img|trx|tar)$/i.test(n)) g.fw.push(a);
    else if (n.endsWith(".manifest") || n.endsWith(".sha256sums") || n.endsWith(".evidence.json")) g.meta.push(a);
  }
  const builds = [...grouped.values()].filter((g) => g.fw.length > 0).sort((a, b) => (b.updatedAt || "").localeCompare(a.updatedAt || ""));
  if (sum) {
    sum.textContent = `📦 Lịch sử mọi nhánh (${builds.length})`;
  }
  if (!builds.length) {
    const msg = state.releaseError
      ? state.releaseError
      : `Chưa có bản build tùy biến riêng cho ${state.profile || "thiết bị này"}.`;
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
        slugPkgs = parseSlugPackages(rest.replace(/-run\d+$/, ""));
      }
    }
    const pkgList = (ev && ev.requested) ? ev.requested : slugPkgs;
    const title = pkgList.length ? `${pkgList.length} gói LuCI` : (pkgMatch ? pkgMatch[1].replace("pkgs", " gói LuCI") : "Bản tùy biến");
    const metaParts = [];
    if (b.updatedAt) metaParts.push(fmtDateVi(b.updatedAt));
    if (ev && ev.timings && ev.timings.total_s) metaParts.push(`build ${ev.timings.total_s}s`);
    const fileRows = [];
    const run = String(ev?.run_id || b.stem.match(/-run(\d+)$/)?.[1] || "");
    const info = [note("Experimental · Custom"), note(ev?.ib_tag || "Chưa rõ nhánh")];
    if (ev?.modem_mode === "none") info.push(note("Không modem"));
    else if (ev?.modem_mode === "proto") info.push(note("WWAN: " + ((ev.modem_protos || []).join(",") || "custom")));
    const isLocalEv = ev?.storage_backend === "local" || ev?.storage_backend === "r2" || ev?.mode === "local_debian";
    if (/^\d+$/.test(run) && !isLocalEv) info.push(el("a", {href: "https://github.com/"+CATALOG_REPO+"/actions/runs/"+run, text:"Run #"+run+" ↗"}));
    if (ev?.custom_lan_ip) info.push(note("IP LAN tùy chỉnh"));
    if (ev?.custom_hostname) info.push(note("Hostname tùy chỉnh"));
    b.fw.sort((x, y) => Number(y.name.includes("sysupgrade")) - Number(x.name.includes("sysupgrade")));
    for (const a of b.fw) {
      fileRows.push(el("a", {
        class: "dl-row",
        href: a.browser_download_url,
        target: "_blank",
        rel: "noopener noreferrer",
        title: a.name,
      }, [
        el("span", { class: "dl-row-label", text: fileBadge(a.name) }),
        el("span", { class: "dl-row-size", text: fmtBytesMb(a.size) }),
      ]));
      const hash = a.sha256 || (ev?.image === a.name && ev.image_sha256);
      if (hash) fileRows.push(note("SHA-256 "+hash));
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
      ...info,
      pkgList.length ? el("div", { class: "build-pkg-tags" }, pkgList.map((p) => el("span", { class: "build-pkg-tag", text: p.replace(/^luci-(app|theme)-/, "") }))) : null,
      el("div", { class: "build-card-files" }, [...fileRows, ...metaRowNodes]),
    ]));
  }
}

let indexRequest = 0;
async function loadDirectReleases(expectedFile) {
  const seq = ++indexRequest;
  let localData = null;
  try {
    const lr = await fetch(`${BUILD_RELAY_URL}/public-index?t=${Date.now()}`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    const lj = await lr.json();
    if (lr.ok && lj && lj.schema === 2 && Array.isArray(lj.assets)) localData = lj;
  } catch {}
  try {
    const response = await fetch(indexUrl+"?t="+Date.now(), {cache:"no-store",signal:AbortSignal.timeout(6000)});
    const data = await response.json();
    if (response.ok && data.schema === 2 && Array.isArray(data.assets)) {
      const mergedMap = new Map();
      for (const a of [...(data.assets || []), ...(localData?.assets || [])]) {
        const prev = mergedMap.get(a.name);
        if (!prev || String(a.updated_at || "") >= String(prev.updated_at || "")) mergedMap.set(a.name, a);
      }
      const mergedAssets = [...mergedMap.values()];
      if (seq !== indexRequest || (expectedFile && !mergedAssets.some(a=>a.name===expectedFile))) return;
      const names = new Set(mergedAssets.map(a=>a.name));
      state.releaseAssets = [...mergedAssets, ...(state.releaseAssets || []).filter(a=>!names.has(a.name) && /-run\d+-/.test(a.name) && a.updated_at > data.updated_at)];
      state.evidenceMap = { ...(data.evidence || {}), ...(localData?.evidence || {}) };
      state.releaseError = "";
      ui("index-status").textContent = "Catalog · "+fmtDateVi(localData?.updated_at > data.updated_at ? localData.updated_at : data.updated_at);
      renderDirectDownloads();
      return;
    }
  } catch {}
  if (localData && seq === indexRequest && (!expectedFile || localData.assets.some((a) => a.name === expectedFile))) {
    state.releaseAssets = localData.assets;
    state.evidenceMap = localData.evidence || {};
    state.releaseError = "";
    ui("index-status").textContent = "Local Build · "+fmtDateVi(localData.updated_at);
    renderDirectDownloads();
    return;
  }
  if (expectedFile || seq !== indexRequest) return;
  ui("index-status").textContent = "Đang dùng nguồn dự phòng, lịch sử có thể chưa cập nhật.";
  if (state.releaseAssets?.length) return;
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
      state.releaseError = "Tạm chạm giới hạn GitHub API. Mở 'Kho custom-roms ↗' để tải trực tiếp.";
    } else if (resp.ok) {
      const data = await resp.json();
      const assets = (data.assets || []).filter((a) => a.browser_download_url && String(a.browser_download_url).startsWith(`https://github.com/${CATALOG_REPO}/releases/download/`));
      state.releaseAssets = assets;
      try { sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), assets })); } catch (_) {}
    }
  } catch (_) {}
  renderDirectDownloads();
}

async function init() {
  initTools();
  document.getElementById("network-fix").addEventListener("click", (event) => {
    event.preventDefault();
    document.getElementById("defaults-details").open = true;
    document.querySelector('#defaults-details [aria-invalid="true"]')?.focus();
  });
  document.getElementById("device-search").addEventListener("input", (e) => {
    state.deviceQuery = e.target.value.trim();
    renderDeviceSelect();
    const sel = document.getElementById("device-select");
    if (!sel.value) clearDevice();
  });
  document.getElementById("device-select").addEventListener("change", (e) => {
    const match = state.devices.find((d) => d.pid === e.target.value);
    if (match) applySelectedDevice(match, true);
  });
  document.getElementById("ib-select").addEventListener("change", (event) => {
    const dev = state.devices.find(d => d.pid === state.profile);
    const branch = dev?.branches.find(b => b.ibTag === event.target.value);
    if (branch) applySelectedDevice(dev, true, branch);
  });
  document.getElementById("tab-curated").addEventListener("click", () => switchTab("curated"));
  document.getElementById("tab-kiddin9").addEventListener("click", () => switchTab("kiddin9"));
  document.getElementById("search-input").addEventListener("input", (e) => {
    state.query = e.target.value.trim();
    state.extLimit = EXT_PAGE_SIZE;
    if (state.tab === "curated") renderPkgRows();
    else renderKiddin9();
  });
  document.getElementById("manual-pkgs").addEventListener("input", (e) => {
    if (state.catalog) setPackages(e.target.value.split(/[\s,]+/).filter(Boolean));
  });
  document.getElementById("preset-bar").addEventListener("click", (e) => {
    const btn = e.target.closest(".preset-btn");
    if (!btn) return;
    if ((btn.dataset.preset === "mesh" || btn.dataset.smartId === "clean") && typeof window.applyDoanduyPreset === "function") {
      window.applyDoanduyPreset("mesh", false);
      setPackages([]);
      return;
    }
    if (btn.dataset.smartId === "modem5g" && typeof window.applyDoanduyPreset === "function") {
      window.applyDoanduyPreset("all", true);
      setPackages([]);
      return;
    }
    const list = btn.dataset.smartPkgs !== undefined ? (btn.dataset.smartPkgs ? btn.dataset.smartPkgs.split(",") : []) : PRESETS[btn.dataset.preset];
    if (!list) return;
    const allowedSet = new Set(((state.catalog && state.catalog.packages) || []).map((p) => p.name));
    setPackages(list.filter(n=>allowedSet.has(n)));
  });
  document.getElementById("btn-more-kiddin9").addEventListener("click", () => {
    state.extLimit += EXT_PAGE_SIZE;
    renderKiddin9();
  });
  document.getElementById("lan-ip").addEventListener("input", () => { renderUciPreview(); renderSummary(); });
  const wifiSsidIn = document.getElementById("wifi-ssid");
  const wifiKeyIn = document.getElementById("wifi-key");
  if (wifiSsidIn) wifiSsidIn.addEventListener("input", () => { renderUciPreview(); renderSummary(); });
  if (wifiKeyIn) wifiKeyIn.addEventListener("input", () => { renderUciPreview(); renderSummary(); });
  document.getElementById("hostname").addEventListener("input", (e) => {
    hostnameEdited = Boolean(e.target.value.trim());
    renderUciPreview();
    renderSummary();
  });
  document.getElementById("copy").addEventListener("click", () => copyFrom("command", "copy-status", "Đã sao chép lệnh build."));
  document.getElementById("copy-uci").addEventListener("click", () => copyFrom("uci-preview", "copy-uci-status", "Đã sao chép script uci-defaults."));
  document.getElementById("direct-build").addEventListener("click", triggerDirectBuild);
  document.getElementById("save-token").addEventListener("click", () => {
    const v = (document.getElementById("gh-token-input").value || "").trim();
    if (!v) { updateTokenUi("Hãy dán Token trước khi lưu."); return; }
    try { localStorage.setItem(TOKEN_KEY, v); } catch (_) {}
    document.getElementById("gh-token-input").value = "";
    updateTokenUi("Đã lưu Token trên trình duyệt này.");
    renderSummary();
  });
  document.getElementById("clear-token").addEventListener("click", () => {
    try { localStorage.removeItem(TOKEN_KEY); } catch (_) {}
    updateTokenUi("Đã xóa Token khỏi trình duyệt.");
    renderSummary();
  });
  updateTokenUi();
  document.getElementById("request").addEventListener("click", () => {
    const sel = (typeof readModemSelection === "function") ? readModemSelection() : { modemMode: "doanduy", doanduyModules: "all" };
    if (state.ibTag && (state.selected.size || isEmptyBuildAllowed(sel.modemMode, sel.doanduyModules))) startBuildWatcher();
  });
  document.getElementById("wait-build").addEventListener("click", () => {
    if (pollTimer) {
      stopBuildWatcher();
      document.getElementById("wait-build").textContent = "Chờ & lấy link tải";
    } else {
      startBuildWatcher();
    }
  });

  const params = new URLSearchParams(window.location.search);
  const qProfile = (params.get("profile") || "").trim();
  const qTarget = (params.get("target") || "").trim();
  const qIbTag = (params.get("ib_tag") || "").trim();
  const qModem = (params.get("modem") || "").trim().toLowerCase();
  const qProtos = (params.get("protos") || "").trim().toLowerCase();
  const qDdMods = (params.get("ddmods") || "").trim().toLowerCase();
  if ((qModem || qProtos || qDdMods) && typeof window.applyModemState === "function") {
    window.applyModemState(
      qModem || "doanduy",
      qProtos ? qProtos.split(",").filter(Boolean) : undefined,
      qDdMods || undefined,
    );
  }

  renderUciPreview();

  const [catRes, devRes] = await Promise.allSettled([
    fetch("catalog.json", { cache: "no-cache" }),
    fetch("../data/devices.json", { cache: "no-cache" }),
  ]);

  if (devRes.status === "fulfilled" && devRes.value.ok) {
    try {
      const data = await devRes.value.json();
      const groups = data.groups || [];
      state.rawGroups = groups;
      state.rawDevices = data.devices || [];
      const seen = new Set();
      const items = [];
      for (const dev of state.rawDevices) {
        if (!dev || !dev.pid || seen.has(dev.pid)) continue;
        const branches = deviceBranches(dev);
        if (!branches.length) continue;
        seen.add(dev.pid);
        items.push({
          pid: dev.pid,
          name: dev.name || dev.pid,
          vendor: dev.vendor || "",
          branches,
          hasCriticalFlash: Boolean(dev.flash && dev.flash.c),
        });
      }
      items.sort((a, b) => a.name.localeCompare(b.name, "vi", { numeric: true }));
      state.devices = items;
    } catch (_) {}
  }

  const initial = state.devices.find(d => d.pid === qProfile);
  const initialBranch = initial?.branches.find(b =>
    (!qIbTag || b.ibTag === qIbTag) && (!qTarget || b.target === qTarget));

  if (catRes.status === "fulfilled" && catRes.value.ok) {
    state.catalog = await catRes.value.json();
    state.catalog.packages = (state.catalog.packages || []).filter((p) => !p.hidden);
    state.selected = new Set();
    renderPkgRows();
  }

  renderDeviceSelect();
  if (initialBranch && Array.from(document.getElementById("device-select").options).some(opt => opt.value === initial.pid)) {
    applySelectedDevice(initial, false, initialBranch);
  } else if (!state.devices.length) {
    clearDevice("Không tải được danh sách router. Hãy tải lại trang.");
  } else {
    clearDevice(qProfile ? "Thiết bị hoặc biến thể không khớp. Hãy chọn lại router." : undefined);
  }
  loadDirectReleases();
  loadTopDevices();
}

const liveStats = { dl_clean: 0, dl_pw2: 0, dl_custom: 0, custom_builds: 0 };
function renderLiveStats(next) {
  if (next && typeof next === "object") {
    for (const k of Object.keys(liveStats)) {
      if (next[k] !== undefined) liveStats[k] = Number(next[k] || 0);
    }
  }
  const box = document.getElementById("live-stats");
  if (!box) return;
  const fmt = (n) => Number(n || 0).toLocaleString("vi-VN");
  box.replaceChildren(
    el("span", { class: "live-stat-pill" }, [document.createTextNode("⚡ Tải Thuần: "), el("b", { text: fmt(liveStats.dl_clean) })]),
    el("span", { class: "live-stat-pill" }, [document.createTextNode("🛡️ Tải PassWall 2: "), el("b", { text: fmt(liveStats.dl_pw2) })]),
    el("span", { class: "live-stat-pill" }, [document.createTextNode("🧩 Tải Custom: "), el("b", { text: fmt(liveStats.dl_custom) })]),
    el("span", { class: "live-stat-pill" }, [document.createTextNode("🔧 Build LuCI: "), el("b", { text: fmt(liveStats.custom_builds) })]),
  );
  box.classList.remove("hidden");
}
const REAL_DL_DEDUP_KEY = "dd_real_dl_dedup_v1";
const REAL_DL_DEDUP_MS = 24 * 60 * 60 * 1000;
function shouldCountRealUserDownload(devId) {
  const key = String(devId || "").trim();
  if (!key) return true;
  const now = Date.now();
  try {
    const raw = JSON.parse(localStorage.getItem(REAL_DL_DEDUP_KEY) || "{}");
    const map = raw && typeof raw === "object" ? raw : {};
    const last = Number(map[key] || 0);
    if (last > 0 && now - last < REAL_DL_DEDUP_MS) return false;
    map[key] = now;
    const cutoff = now - 7 * REAL_DL_DEDUP_MS;
    for (const k of Object.keys(map)) {
      if (Number(map[k] || 0) < cutoff) delete map[k];
    }
    localStorage.setItem(REAL_DL_DEDUP_KEY, JSON.stringify(map));
  } catch (_) {}
  return true;
}

let liveDeviceHits = Object.create(null);
function initLiveStats() {
  let liveStatsLoaded = false;
  fetch(`${BUILD_RELAY_URL}/stats`, { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (d && d.ok) {
        liveStatsLoaded = true;
        if (d.device_hits && typeof d.device_hits === "object") {
          liveDeviceHits = Object.assign(Object.create(null), d.device_hits);
        }
        renderLiveStats(d);
        loadTopDevices();
      }
    })
    .catch(() => {});
  document.addEventListener("click", (e) => {
    const a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
    if (!a) return;
    const low = String(a.getAttribute("href") || "").toLowerCase();
    if (!/\.(bin|itb|ubi|ubin|img\.gz|img|trx|tar)(\?|$)/.test(low)) return;
    let kind = "";
    if (low.includes("duydoan-luci-catalog/releases/download/") || low.includes("/public-dl/") || low.includes("/custom-roms/")) kind = "custom";
    else if (low.includes("duydoan-ipq-mdt/releases/download/")) kind = (low.includes("passwall") && !low.includes("nopasswall")) ? "pw2" : "clean";
    if (!kind) return;
    const rawProf = String(state.profile || "").trim();
    const canonicalDev = rawProf === "generic" ? "x86_64_generic" : rawProf;
    if (!shouldCountRealUserDownload(canonicalDev || kind)) return;
    const devParam = canonicalDev ? `&device=${encodeURIComponent(canonicalDev)}&profile=${encodeURIComponent(rawProf)}` : "";
    const url = `${BUILD_RELAY_URL}/hit?type=${kind}${devParam}`;
    try {
      if (navigator.sendBeacon) navigator.sendBeacon(url, "");
      else fetch(url, { method: "POST", keepalive: true }).catch(() => {});
    } catch (_) {}
    const field = kind === "clean" ? "dl_clean" : kind === "pw2" ? "dl_pw2" : "dl_custom";
    liveStats[field] += 1;
    if (liveStatsLoaded) renderLiveStats();
  });
}

const TOP_DEVICES_CACHE_KEY = "dd_top_devices_real_v2";
const TOP_DEVICES_TTL_MS = 10 * 60 * 1000;
function renderTopDevices(items) {
  const box = document.getElementById("top-devices");
  if (!box || !Array.isArray(items) || !items.length) return;
  const byPid = new Map(state.devices.map((d) => [d.pid, d]));
  const rows = items.filter((it) => byPid.has(it.pid)).slice(0, 8);
  if (!rows.length) return;
  const fmt = (n) => Number(n || 0).toLocaleString("vi-VN");
  const medals = ["🥇", "🥈", "🥉"];
  box.replaceChildren(
    el("span", {
      class: "top-devices-label",
      text: "🏆 Tải nhiều nhất:",
      title: "Xếp hạng theo số người tải thật (đã lọc nền bot/CI kiểm thử và chống đếm trùng 24h)",
    }),
    ...rows.map((it, idx) => {
      const dev = byPid.get(it.pid);
      return el("button", {
        type: "button",
        class: "top-device-chip",
        title: `#${idx + 1} · ${dev.name} (${dev.pid}) · ${fmt(it.count)} người tải thật`,
        onclick: () => {
          const search = document.getElementById("device-search");
          if ((search && search.value) || state.deviceQuery) {
            if (search) search.value = "";
            state.deviceQuery = "";
            renderDeviceSelect();
          }
          if (dev.branches && dev.branches.length) applySelectedDevice(dev, true, dev.branches[0]);
        },
      }, [document.createTextNode(`${medals[idx] || ("#" + (idx + 1))} ${dev.name} `), el("b", { text: fmt(it.count) })]);
    }),
  );
  box.classList.remove("hidden");
}
async function loadTopDevices() {
  if (!state.devices.length) return;
  try {
    let devicesData = null;
    try {
      const cached = JSON.parse(localStorage.getItem(TOP_DEVICES_CACHE_KEY) || "null");
      if (cached && Date.now() - Number(cached.ts || 0) < TOP_DEVICES_TTL_MS && Array.isArray(cached.devs)) {
        devicesData = cached.devs;
      }
    } catch (_) {}
    if (!devicesData) {
      const res = await fetch("../data/devices.json", { cache: "no-cache" });
      if (!res.ok) return;
      const json = await res.json();
      devicesData = Array.isArray(json && json.devices)
        ? json.devices.map((d) => ({ id: d.id, pid: d.pid, dl: Number(d.dl || 0), pdl: Number(d.pdl || 0) }))
        : [];
      try { localStorage.setItem(TOP_DEVICES_CACHE_KEY, JSON.stringify({ ts: Date.now(), devs: devicesData })); } catch (_) {}
    }
    const items = devicesData
      .map((d) => {
        const live = Math.max(0, Number(liveDeviceHits[d.id] || 0)) + (d.pid && d.pid !== d.id ? Math.max(0, Number(liveDeviceHits[d.pid] || 0)) : 0);
        const snap = Math.max(0, Number(d.pdl || 0));
        const gh = Math.max(0, Number(d.dl || 0));
        const hasLive = Object.keys(liveDeviceHits).length > 0;
        const delta = hasLive ? Math.max(0, live - snap) : 0;
        const count = Math.max(hasLive ? live : snap, gh + delta);
        return { pid: d.pid, count };
      })
      .filter((x) => x.count > 0)
      .sort((a, b) => b.count - a.count || a.pid.localeCompare(b.pid))
      .slice(0, 12);
    renderTopDevices(items);
  } catch (_) {}
}

init();
initLiveStats();
