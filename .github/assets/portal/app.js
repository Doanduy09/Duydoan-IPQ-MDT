/* [VERIFIED-GOLDEN: firmware-finder-portal-ui-v3 | 2026-12-19 | DO NOT MODIFY UNLESS TARGETED] */
/* Duydoan Firmware Finder - Zero-XSS, Zero-Dependency Client Search */
(function () {
  "use strict";

  const ALLOWED_URL_PREFIX = "https://github.com/Doanduy09/Duydoan-IPQ-MDT/";
  const PAGE_SIZE = 40;

  const NAT_COLLATOR = new Intl.Collator("vi", { numeric: true, sensitivity: "base" });

  const VENDOR_URL_ALIASES = {
    link: "LinkNN (领克)",
    linknn: "LinkNN (领克)",
    "linknn (领克)": "LinkNN (领克)",
    redmi: "Xiaomi",
    "xiaomi / redmi": "Xiaomi",
    sdmc: "Viettel",
    "viettel / sdmc": "Viettel",
    ruijie: "Ruijie / Reyee",
    reyee: "Ruijie / Reyee",
    ubnt: "Ubiquiti",
    bananapi: "Banana Pi",
    zbt: "Zbtlink (ZBT)",
    zbtlink: "Zbtlink (ZBT)",
    "zbtlink (zbt)": "Zbtlink (ZBT)",
    netis: "Netis",
    zn: "Zhaoneng (ZN)",
    zhao: "Zhaoneng (ZN)",
    zhaoneng: "Zhaoneng (ZN)",
  };

  const FAMILIES = [
    { id: "all", label: "Tất cả" },
    { id: "wifi7", label: "Wi-Fi 7 (IPQ95/53)" },
    { id: "filogic-wed", label: "Filogic 25.12 (mt_wifi)" },
    { id: "qualcomm-nss", label: "Qualcomm NSS (K6.12)" },
    { id: "qualcomm-k618", label: "IPQ50xx K6.18" },
    { id: "filogic-k618", label: "Filogic / MT7622 K6.18 (mt76)" },
    { id: "rockchip", label: "Rockchip (71 máy)" },
    { id: "legacy-x86", label: "MT7621 / IPQ40 / x86" },
    { id: "airoha", label: "Airoha EN7523 (K6.18)" },
    { id: "zte-zwrt", label: "ZTE ONT ZWRT (K7.3)" },
    { id: "broadcom-hybrid", label: "Broadcom BCM6755 (RG-MA2820)" },
    { id: "openonu-pon", label: "OpenONU PON 10G/2.5G (K7.4)" },
    { id: "master-extra", label: "BCM4908 / SF21 / IPQ806x" },
    { id: "filogic-2410", label: "Filogic 24.10 (mt_wifi)" },
    { id: "5g-cpe-hybrid", label: "5G CPE MT6890 (ZLT X28)" },
  ];

  const QUICK_DEVICES = [
    "NR3053",
    "32X6",
    "42X6",
    "RG-MA2820",
    "AX3000T",
    "TUF-AX6000",
    "BE7000",
    "Flint 3",
    "AX6600",
    "AX3600",
    "Linksys",
    "E8450",
    "NanoPi R4S",
    "WG3526",
    "G-Dock",
    "Xiaomi 3G",
    "F7615",
    "G7615",
    "SR1010",
    "x86-64",
  ];

  const WORKFLOWS_CATALOG = [
    {
      tier: "Tầng 1 · Build ROM Firmware (14 Workflows)",
      items: [
        { name: "[1-Build] 01 - Filogic 25.12 (MT7981 + MT7986 | K6.12 HNAT/WED)", file: "build-filogic-wed-25.12.yml", branch: "filogic-wed-25.12", desc: "MediaTek MT7981/MT7986 dùng mt_wifi + HNAT/WED (Thuần & PassWall2)" },
        { name: "[1-Build] 02 - Qualcomm NSS 25.12 (IPQ60xx + IPQ807x | K6.12 Full-NSS)", file: "build-qualcomm-nss-25.12.yml", branch: "qualcomm-nss-25.12", desc: "Qualcomm IPQ60xx/IPQ807x tăng tốc phần cứng Full-NSS 12.5" },
        { name: "[1-Build] 03 - Qualcomm Wi-Fi 7 (IPQ95xx + IPQ53xx | K6.18 PPE)", file: "build-qualcommbe-wifi7.yml", branch: "qualcommbe-wifi7", desc: "BE7000/Pro, BE10000/Pro, Flint 3, GL-BE6500, Xiaomi BE6500, JDCloud BE6500/ER2, LN6001" },
        { name: "[1-Build] 04 - Master No-PassWall (Filogic + MT7622 + IPQ50xx + MT7621 + IPQ40xx + x86 | K6.18)", file: "build-master.yml", branch: "master", desc: "Bản Thuần Kernel 6.18 cho Filogic, MT7622 (E8450/AX6S), IPQ50xx, MT7621, IPQ40xx, x86-64" },
        { name: "[1-Build] 05 - Master PassWall2 (Filogic + MT7622 + IPQ50xx + MT7621 + IPQ40xx + x86 | K6.18)", file: "build-master-passwall.yml", branch: "master-passwall", desc: "Bản PassWall 2 Sing-Box Kernel 6.18 cho Filogic, MT7622, IPQ50xx, MT7621, IPQ40xx, x86-64" },
        { name: "[1-Build] 06 - Rockchip ARMv8 (71 Boards | K6.18)", file: "build-rockchip.yml", branch: "rockchip", desc: "71 bo mạch NanoPi R2S..R6S/R28S/R76S, Orange Pi 5+, Radxa, HINLINK" },
        { name: "[1-Build] 07 - ZTE ONT & Router ZWRT (ZX279133 + ZX279132 | K7.3 NPU/PON)", file: "build-zte-zwrt.yml", branch: "zte-zwrt", desc: "65 thiết bị ZTE/Skyworth/Star/CMCC ONT & Router (54 ZX279133 + 11 ZX279132) nền fxfall/ZWRT K7.3" },
        { name: "[1-Build] 08 - Ruijie RG-MA2820(T) Hybrid OpenWrt (Broadcom BCM6755)", file: "build-bcm6755-rg-ma2820.yml", branch: "master", desc: "Broadcom BCM6755 / BCM947622: Xuất trực tiếp ROM .bin (factory-web.bin & mtd0-rootfs.bin 37MB / 263-LEB) + A/B system.squashfs + CFE Recovery K6.18" },
        { name: "[1-Build] 09 - OpenONU 10G/2.5G PON Gateways (AN7581/83 + RTL9617C + BCM685xx | K7.4)", file: "build-openonu-pon.yml", branch: "master", desc: "28 mẫu quang 10G/2.5G Zero-Blob (Nokia XG-040G, FiberHome, VSOL, Youhua, Tianyi TEWA-1108V)" },
        { name: "[1-Build] 10 - ZTE ZWRT Extra (ZX279131 4 ONTs + ZX279128 Z500 | K7.3)", file: "build-zte-extra.yml", branch: "zte-zwrt", desc: "Ruijie T60G, ZTE F4610U, F7610M0, F7610U (ZX279131) & ZTE ZXHN Z500 (ZX279128 8MiB lean)" },
        { name: "[1-Build] 11 - Master Extra (BCM4908 + Siflower SF21 + IPQ806x | K6.18)", file: "build-master-extra.yml", branch: "master", desc: "42 bo: ASUS GT-AX6000, Netgear RAXE500/R7800, Banana Pi BPI-RV2, Linksys EA8500..." },
        { name: "[1-Build] 12 - ZLT X28 & X28 PRO 5G CPE (MT6890 | OpenWrt 23.05 + QEMU)", file: "build-zlt-x28-5g.yml", branch: "master", desc: "Gói Hybrid Kit cho 5G CPE ZLT X28 / X28 PRO (khóa band 5G, SMS, đã kiểm thử boot QEMU)" },
        { name: "[1-Build] 13 - Padavanonly Filogic Extra (15 Retail MT7981/86 | K6.6 mt_wifi)", file: "build-padavanonly-mt798x-extra.yml", branch: "master", desc: "15 mẫu bán lẻ chưa có trên filogic-wed (Netcore N30 Pro, Ruijie EW-6000GX Pro, TP-Link WMA301...)" },
        { name: "[1-Build] 14 - Viettel vGP-42X6V1 GPON + Wi-Fi 6 (Airoha EN7523 + EN7571 | K6.18)", file: "build-airoha-en7523-42x6.yml", branch: "master", desc: "Viettel/EcoNet 42X6: 2.5G GPON + OMCI + MT7916 Wi-Fi 6 AX3000 + LuCI Tiếng Việt (initramfs RAM + Slot B sysupgrade, FIT <= 0x3A0000)" },
      ],
    },
    {
      tier: "Tầng 2 · Hệ Thống & Điều Phối Tự Động (5 Workflows)",
      items: [
        { name: "[2-System] 01 - Lịch Build Tự Động Hằng Đêm (Nightly Orchestrator)", file: "nightly-orchestrator.yml", branch: "master", desc: "Chạy 23:37 ICT hằng đêm, chia 18/20 slot build đủ 47/47 nhóm ROM" },
        { name: "[2-System] 02 - Sync Upstream ImmortalWrt (SNAPSHOT K6.18)", file: "sync-immortalwrt.yml", branch: "master", desc: "Trial-Before-Push đồng bộ nguồn ImmortalWrt mà bảo toàn toàn bộ cấu hình Doanduy" },
        { name: "[2-System] 03 - Auto-Clean & Release Purge", file: "Auto-Clean.yml", branch: "master", desc: "Giữ 2 bản mới nhất/nhóm, gắn nhãn Rollback, dọn cache/artifact & cập nhật Portal" },
        { name: "[2-System] 04 - Firmware Finder & Device Portal (GitHub Pages)", file: "firmware-finder-pages.yml", branch: "master", desc: "Tổng hợp thiết bị từ 47 Release mới nhất lên trang Tìm Kiếm & Mục Lục OTA" },
        { name: "[2-System] 05 - Security & Upstream Drift Watch (25.12 / LEDE)", file: "security-drift-watch.yml", branch: "master", desc: "Theo dõi cập nhật bảo mật định kỳ Chủ Nhật hằng tuần" },
      ],
    },
    {
      tier: "Tầng 3 · Tiện Ích & Hỗ Trợ (4 Workflows)",
      items: [
        { name: "[3-Utility] 01 - Publish Pending Fallback Releases", file: "publish-pending-fallbacks.yml", branch: "master", desc: "Phát hành bù các artifact release-fallback-* chưa kịp đăng" },
        { name: "[3-Utility] 02 - Bump Embedded Modem Suite Pin (7 Branches)", file: "bump-modem-pin.yml", branch: "master", desc: "Cập nhật đồng bộ commit luci-app-doanduy-modem trên cả 7 nhánh" },
        { name: "[3-Utility] 03 - Auto-Triage Issue & Flash Safety Hint", file: "issue-triage.yml", branch: "master", desc: "Tự động phân loại chip và nhắc cảnh báo nạp firmware an toàn trên Issues" },
        { name: "[3-Utility] Build Recovery Bootloaders (MT798x DHCPD + ZTE ZWRT U-Boot)", file: "build-recovery-bootloaders.yml", branch: "master", desc: "Biên dịch tách biệt bộ U-Boot cứu hộ (Yuzhii0718/bl-mt798x-dhcpd + 11 ZTE fxfall/zwrt-uboot)" },
      ],
    },
  ];
  const WORKFLOWS = WORKFLOWS_CATALOG.flatMap((g) => g.items);

  const state = {
    data: null,
    bootloaders: Object.create(null),
    query: "",
    family: "all",
    passwall: "all",
    vendor: "all",
    sort: "default",
    deviceHits: Object.create(null),
    statsLoaded: false,
    topDeviceId: "",
    tab: "devices",
    limit: PAGE_SIZE,
    expandedIds: new Set(),
    filtered: [],
  };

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
      if (last > 0 && now - last < REAL_DL_DEDUP_MS) {
        return false;
      }
      map[key] = now;
      // Prune entries older than 7 days to keep storage tiny
      const cutoff = now - 7 * REAL_DL_DEDUP_MS;
      for (const k of Object.keys(map)) {
        if (Number(map[k] || 0) < cutoff) delete map[k];
      }
      localStorage.setItem(REAL_DL_DEDUP_KEY, JSON.stringify(map));
    } catch (_) {}
    return true;
  }

  function getDeviceGitHubReal(dev) {
    return dev ? Math.max(0, Number(dev.dl) || 0) : 0;
  }

  function getDevicePortalSnap(dev) {
    return dev ? Math.max(0, Number(dev.pdl) || 0) : 0;
  }

  function getDevicePortalClicks(dev) {
    if (!dev) return 0;
    if (!state.statsLoaded) return getDevicePortalSnap(dev);
    const idHits = Math.max(0, Number(state.deviceHits[dev.id]) || 0);
    const pidHits = dev.pid && dev.pid !== dev.id ? Math.max(0, Number(state.deviceHits[dev.pid]) || 0) : 0;
    return idHits + pidHits;
  }

  function getDeviceDownloads(dev) {
    if (!dev) return 0;
    const gh = getDeviceGitHubReal(dev);
    const livePortal = getDevicePortalClicks(dev);
    const snapPortal = getDevicePortalSnap(dev);
    const deltaLive = state.statsLoaded ? Math.max(0, livePortal - snapPortal) : 0;
    return Math.max(livePortal, gh + deltaLive);
  }

  function getTotalRealUsers() {
    if (!state.data || !Array.isArray(state.data.devices)) return 0;
    let total = 0;
    for (const d of state.data.devices) total += getDeviceDownloads(d);
    return total;
  }

  function getRankedTopDevices(limit = 8) {
    if (!state.data || !Array.isArray(state.data.devices)) return [];
    return state.data.devices
      .map((d) => ({ dev: d, dl: getDeviceDownloads(d), portal: getDevicePortalClicks(d) }))
      .filter((x) => x.dl > 0)
      .sort((a, b) => b.dl - a.dl || b.portal - a.portal || NAT_COLLATOR.compare(a.dev.name, b.dev.name))
      .slice(0, limit);
  }

  function formatDeviceDlBadge(dev) {
    const users = getDeviceDownloads(dev);
    if (users <= 0) return "";
    const txt = users.toLocaleString("vi-VN") + " người tải";
    return state.topDeviceId && dev.id === state.topDeviceId ? "🏆 #1 · " + txt : "👤 " + txt;
  }

  function formatDeviceDlTitle(dev) {
    const users = getDeviceDownloads(dev);
    const gh = getDeviceGitHubReal(dev);
    const portal = getDevicePortalClicks(dev);
    const fmt = (n) => Number(n || 0).toLocaleString("vi-VN");
    return (
      "Số người tải về thật: " + fmt(users) +
      " (Portal trực tiếp: " + fmt(portal) +
      " · GitHub đã lọc bot/CI: " + fmt(gh) +
      " · chống đếm trùng cùng người tải nhiều tệp)"
    );
  }

  function jumpToDevice(dev) {
    if (!dev) return;
    const si = document.getElementById("search-input");
    const cb = document.getElementById("clear-btn");
    state.query = dev.name || dev.id;
    if (si) si.value = state.query;
    if (cb) cb.classList.remove("hidden");
    state.expandedIds.add(dev.id);
    if (state.tab !== "devices") switchTab("devices", false);
    applyFilters();
    const listEl = document.getElementById("device-list");
    if (listEl && listEl.scrollIntoView) listEl.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function renderTopDownloads() {
    const box = document.getElementById("top-downloads");
    if (!box || !state.data || !Array.isArray(state.data.devices)) return;
    const ranked = getRankedTopDevices(8);
    state.topDeviceId = ranked.length ? ranked[0].dev.id : "";
    if (!ranked.length) {
      box.classList.add("hidden");
      return;
    }
    const fmt = (n) => Number(n || 0).toLocaleString("vi-VN");
    const medals = ["🥇", "🥈", "🥉"];
    box.replaceChildren(
      el("span", {
        class: "top-dl-label",
        text: "🏆 Thiết bị tải nhiều nhất:",
        title: "Xếp hạng theo số người tải thật (đã lọc bot/CI kiểm thử & chống đếm trùng cùng người tải nhiều tệp trong 24 giờ)",
      }),
      ...ranked.map(({ dev, dl }, idx) =>
        el("button", {
          type: "button",
          class: idx === 0 ? "top-dl-chip top-dl-first" : "top-dl-chip",
          title: "#" + (idx + 1) + " · " + dev.name + " (" + dev.id + ") · " + fmt(dl) + " người tải thật",
          onclick: () => jumpToDevice(dev),
        }, [
          el("span", { class: "top-dl-rank", text: medals[idx] || ("#" + (idx + 1)) }),
          document.createTextNode(" " + dev.name + " "),
          el("b", { text: fmt(dl) + (idx === 0 ? " người tải" : "") }),
        ])
      ),
      el("button", {
        type: "button",
        class: "top-dl-more",
        text: "Xem bảng xếp hạng ↓",
        title: "Sắp xếp danh sách thiết bị theo số người tải thật từ cao xuống thấp",
        onclick: () => {
          state.sort = "downloads";
          const sortEl = document.getElementById("sort-filter");
          if (sortEl) sortEl.value = "downloads";
          if (state.tab !== "devices") switchTab("devices", false);
          applyFilters();
          const listEl = document.getElementById("device-list");
          if (listEl && listEl.scrollIntoView) listEl.scrollIntoView({ behavior: "smooth", block: "start" });
        },
      })
    );
    box.classList.remove("hidden");
  }

  function safeUrl(url) {
    if (typeof url === "string" && url.startsWith(ALLOWED_URL_PREFIX)) {
      return url;
    }
    return "#";
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === undefined || v === null || v === false) continue;
        if (k === "class") node.className = String(v);
        else if (k === "text") node.textContent = String(v);
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, String(v));
      }
    }
    if (children) {
      const list = Array.isArray(children) ? children : [children];
      for (const c of list) {
        if (c === null || c === undefined || c === false) continue;
        node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
      }
    }
    return node;
  }

  function normText(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d")
      .replace(/Đ/g, "d")
      .toLowerCase();
  }

  function compactText(s) {
    return normText(s).replace(/[^\p{L}\p{N}]+/gu, "");
  }

  const PRIMARY_FILE_TYPES = new Set(["sysupgrade", "factory", "ubi", "kit", "sdcard", "combined-efi", "combined", "kernel", "rootfs"]);

  function formatFlashTemplate(tpl, stockFile, upgFile) {
    return String(tpl || "")
      .replace(/\{stock_file\}/g, stockFile || "factory.bin")
      .replace(/\{upg_file\}/g, upgFile || "sysupgrade.bin");
  }

  function pickRealUpgradeFilename(buildsList, upgHint) {
    const candidates = [];
    const sdCandidates = [];
    for (const b of buildsList || []) {
      for (const f of b.f || []) {
        if (f[1] === "sysupgrade" || f[1] === "combined-efi" || f[1] === "combined") {
          candidates.push(f);
        } else if (f[1] === "sdcard") {
          sdCandidates.push(f);
        }
      }
    }
    const pool = candidates.length ? candidates : sdCandidates;
    if (!pool.length) return upgHint || "squashfs-sysupgrade.bin";
    const hintLow = String(upgHint || "").toLowerCase();
    const wantsExt4 = hintLow.includes("ext4");
    const exactMatches = hintLow
      ? pool.filter((f) => String(f[0]).toLowerCase().endsWith(hintLow))
      : [];
    if (exactMatches.length) {
      if (!wantsExt4) {
        const sqExact = exactMatches.find((f) => String(f[0]).toLowerCase().includes("squashfs"));
        if (sqExact) return sqExact[0];
      }
      return exactMatches[0][0];
    }
    const sq = pool.find((f) => String(f[0]).toLowerCase().includes("squashfs"));
    return sq ? sq[0] : pool[0][0];
  }

  function renderFlashGuideSection(dev, showBuilds) {
    const flash = dev.flash;
    if (!flash || !flash.p) return null;
    const profiles = (state.data && state.data.flash_profiles) || {};
    const fp = profiles[flash.p];
    if (!fp) return null;

    const stockFile = flash.s || "factory.bin";
    const upgFile = flash.u || "sysupgrade.bin";
    const realUpgName = pickRealUpgradeFilename(showBuilds, upgFile);
    const stockText = formatFlashTemplate(fp.stock, stockFile, upgFile);
    const upgText = formatFlashTemplate(fp.upgrade, stockFile, upgFile);
    const rawCmdTpl = fp.cmd !== undefined ? String(fp.cmd) : "sysupgrade -n /tmp/{ssh_target}";
    const hasSingleBuild = (showBuilds || []).length === 1;
    const realFileSet = new Set();
    for (const b of showBuilds || []) {
      for (const f of b.f || []) {
        if (f && f[0]) realFileSet.add(String(f[0]));
      }
    }
    const candidateTarget = hasSingleBuild ? String(realUpgName || "") : "";
    const safeTargetRe = /^[A-Za-z0-9._-]+$/;
    const hasExecutableTarget =
      !rawCmdTpl.includes("{ssh_target}") ||
      (safeTargetRe.test(candidateTarget) && realFileSet.has(candidateTarget));
    const sshCmd =
      rawCmdTpl && hasExecutableTarget
        ? rawCmdTpl.replace("{ssh_target}", candidateTarget)
        : "";

    const step1Children = [
      el("div", { class: "flash-step-top" }, [
        el("strong", { class: "flash-step-title", text: "1️⃣ Nạp lần đầu (Từ ROM gốc / U-Boot / Breed)" }),
        el("span", { class: "flash-file-pill pill-stock", text: "Tệp: " + stockFile }),
      ]),
      el("p", { class: "flash-step-desc", text: stockText }),
    ];
    if (flash.n) {
      step1Children.push(el("div", { class: "flash-step-note", text: "💡 " + flash.n }));
    }

    const step2Children = [
      el("div", { class: "flash-step-top" }, [
        el("strong", { class: "flash-step-title", text: "2️⃣ Nâng cấp / Đổi bản (Từ OpenWrt / LuCI)" }),
        el("span", { class: "flash-file-pill pill-upg", text: "Tệp: " + upgFile }),
      ]),
      el("p", { class: "flash-step-desc", text: upgText }),
    ];
    if (sshCmd) {
      const copyKind = rawCmdTpl.includes("rg-ma2820-system-upgrade")
        ? "lệnh SSH A/B upgrade"
        : "lệnh SSH sysupgrade";
      step2Children.push(
        el("div", { class: "flash-cli-row" }, [
          el("code", { class: "flash-cli-code", text: sshCmd }),
          el("button", {
            type: "button",
            class: "btn-copy",
            title: "Sao chép lệnh nâng cấp sạch qua SSH",
            text: "📋 Copy lệnh SSH",
            onclick: () => copyText(sshCmd, copyKind),
          }),
        ])
      );
    }

    const accessText = fp.access
      ? String(fp.access)
      : flash.w === 0
        ? "LAN: http://192.168.1.1 (user: root · mật khẩu để trống)  |  Thiết bị cổng mạng LAN (không phát Wi-Fi mặc định — cắm cáp LAN trực tiếp)"
        : flash.w === 2
        ? "LAN: http://192.168.1.1 (user: root · mật khẩu để trống)  |  Cắm dây cổng LAN để cấu hình (nếu bo mạch gắn sẵn card Wi-Fi sẽ phát DOANDUY_2.4G / DOANDUY_5G)"
        : "LAN: http://192.168.1.1 (user: root · mật khẩu để trống)  |  Wi-Fi mặc định: DOANDUY_2.4G / DOANDUY_5G (hãy đặt mật khẩu ngay sau khi đăng nhập)";

    return el("div", { class: "flash-guide-box" }, [
      el("div", { class: "flash-guide-head" }, [
        el("div", { class: "flash-guide-title" }, [
          el("span", { text: "📖 Hướng Dẫn Flash ROM Chi Tiết · " }),
          el("strong", { text: dev.name }),
        ]),
        el("span", { class: "badge badge-method", text: fp.badge || "OpenWrt Flash" }),
      ]),
      el("div", { class: "flash-steps-grid" }, [
        el("div", { class: "flash-step step-stock" }, step1Children),
        el("div", { class: "flash-step step-upgrade" }, step2Children),
      ]),
      el("div", { class: "flash-access-bar" }, [
        el("strong", { text: "🔑 Sau khi nạp xong: " }),
        el("span", { text: accessText }),
      ]),
    ]);
  }

  function formatVietnamTime(isoStr) {
    if (!isoStr) return "N/A";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return isoStr;
      const parts = new Intl.DateTimeFormat("vi-VN", {
        timeZone: "Asia/Ho_Chi_Minh",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      }).formatToParts(d);
      const m = {};
      for (const p of parts) m[p.type] = p.value;
      return `${m.day}/${m.month}/${m.year} ${m.hour}:${m.minute} ICT (GMT+7)`;
    } catch (_) {
      return isoStr;
    }
  }

  function formatBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n <= 0) return "";
    if (n >= 1024 * 1024) return (n / (1024 * 1024)).toFixed(2) + " MB";
    if (n >= 1024) return (n / 1024).toFixed(1) + " KB";
    return n + " B";
  }

  function fileTypeLabel(ft) {
    const map = {
      sysupgrade: "Sysupgrade (Nâng cấp)",
      factory: "Factory (Cài lần đầu)",
      ubi: "Full UBI / MTD0 (.bin)",
      sdcard: "SD Card (Thẻ TF)",
      "combined-efi": "UEFI (x86)",
      combined: "BIOS (x86)",
      recovery: "Recovery",
      kit: "Hybrid Repack Kit",
      initramfs: "Initramfs (RAM)",
      kernel: "Kernel",
      fip: "U-Boot FIP",
      preloader: "Preloader",
      uboot: "U-Boot",
      rootfs: "RootFS",
      other: "Khác",
    };
    return map[ft] || ft;
  }

  let toastTimer = null;
  function showToast(msg) {
    const box = document.getElementById("toast");
    box.textContent = msg;
    box.classList.remove("hidden");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => box.classList.add("hidden"), 2400);
  }

  function copyText(text, label) {
    if (!text) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => showToast("Đã sao chép " + label),
        () => showToast("Không thể sao chép tự động")
      );
    } else {
      showToast(label + ": " + text.slice(0, 24) + "...");
    }
  }

  /* Theme Manager */
  function initTheme() {
    let saved = "system";
    try {
      const v = localStorage.getItem("duydoan-theme");
      if (v === "light" || v === "dark" || v === "system") saved = v;
    } catch (_) {}

    function apply(theme) {
      if (theme === "system") document.documentElement.removeAttribute("data-theme");
      else document.documentElement.setAttribute("data-theme", theme);
      try {
        if (theme === "system") localStorage.removeItem("duydoan-theme");
        else localStorage.setItem("duydoan-theme", theme);
      } catch (_) {}
      document.querySelectorAll(".theme-btn").forEach((btn) => {
        const active = btn.dataset.theme === theme;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-checked", active ? "true" : "false");
      });
    }

    apply(saved);
    document.querySelectorAll(".theme-btn").forEach((btn) => {
      btn.addEventListener("click", () => apply(btn.dataset.theme || "system"));
    });
  }

  function normalizeQueryTerms(s) {
    return normText(s)
      .replace(/\bwi-?fi\s*(7|6e|6)\b/g, "wifi$1")
      .replace(/\bpasswall\s*2\b/g, "passwall2")
      .replace(/\bno[-_\s]*passwall\b/g, "nopasswall")
      .replace(/\bfull[-_\s]*nss\b/g, "fullnss")
      .replace(/\bx86[-_/\s]+64\b/g, "x86_64");
  }

  /* Prepare Search Index: strictly separate device identity from build/group metadata to eliminate false-positive substring hits */
  function prepareIndex(data) {
    const groups = data.groups || [];
    for (const dev of data.devices || []) {
      const identityParts = [
        dev.name,
        dev.pid,
        dev.vendor,
        dev.soc || "",
        ...(dev.titles || []),
        ...(dev.aliases || []),
        ...(dev.supported || []),
      ];
      const identityNorm = normalizeQueryTerms(identityParts.join(" "));
      dev._identityNorm = identityNorm;
      dev._identityCompact = compactText(identityNorm);
      dev._identityWords = Array.from(new Set(identityNorm.split(/[^\p{L}\p{N}]+/u).filter(Boolean)));
      dev._nameNorm = normText(dev.name);
      dev._pidNorm = normText(dev.pid);
      dev._aliasCompact = (dev.aliases || []).map(compactText);

      const metaSet = new Set();
      for (const b of dev.builds || []) {
        const g = groups[b.g];
        if (!g) continue;
        const safeFamilyMeta =
          g.family === "legacy-x86" && dev.id !== "x86_64_generic"
            ? "legacy"
            : g.family;
        const rawMeta = normalizeQueryTerms(
          [
            g.short_label,
            g.branch,
            safeFamilyMeta,
            g.kernel,
            g.kernel ? "k" + g.kernel : "",
            g.accel,
            g.passwall ? "passwall passwall2 singbox" : "thuan nopasswall clean",
          ].join(" ")
        );
        for (const mt of rawMeta.split(/[^a-z0-9._]+/).filter(Boolean)) {
          metaSet.add(mt);
          const mc = mt.replace(/[^a-z0-9]+/g, "");
          if (mc.length >= 3) metaSet.add(mc);
        }
      }
      dev._metaTokens = metaSet;
    }
  }

  function tokenMatchesDevice(dev, tok) {
    const tc = compactText(tok);
    if (tc === "x86" || tc === "x8664") {
      return (
        dev.id === "x86_64_generic" ||
        dev.soc === "x86_64" ||
        dev._identityWords.includes("x86") ||
        dev._identityWords.includes("x8664")
      );
    }
    if (dev._metaTokens.has(tok)) return true;
    if (!tc) return false;
    if (tc.length <= 2) {
      if (/[^\x00-\x7f]/.test(tc)) {
        return dev._identityNorm.includes(tok) || dev._identityCompact.includes(tc);
      }
      return dev._identityWords.some((w) => w.startsWith(tc));
    }
    return (
      dev._identityNorm.includes(tok) ||
      dev._identityCompact.includes(tc) ||
      dev._metaTokens.has(tc)
    );
  }

  function scoreDevice(dev, tokens, qCompact) {
    if (!tokens.length) return 1;
    for (const tok of tokens) {
      if (!tokenMatchesDevice(dev, tok)) {
        return 0;
      }
    }
    let score = 10;
    if (compactText(dev.pid) === qCompact || compactText(dev.name) === qCompact) score += 120;
    else if (dev._aliasCompact.some((a) => a === qCompact)) score += 100;
    else if (tokens.every((t) => dev._identityWords.some((w) => w === compactText(t)))) score += 75;
    else if (dev._nameNorm.includes(tokens.join(" ")) || dev._pidNorm.includes(tokens.join(""))) score += 55;
    else if (qCompact.length >= 3 && dev._identityCompact.includes(qCompact)) score += 35;
    score += Math.min(dev.builds.length, 6);
    return score;
  }

  function syncUrlQuery() {
    try {
      const u = new URL(window.location.href);
      if (state.query.trim()) u.searchParams.set("q", state.query.trim());
      else u.searchParams.delete("q");
      if (state.family !== "all") u.searchParams.set("family", state.family);
      else u.searchParams.delete("family");
      if (state.passwall !== "all") u.searchParams.set("pw", state.passwall);
      else u.searchParams.delete("pw");
      if (state.vendor !== "all") u.searchParams.set("vendor", state.vendor);
      else u.searchParams.delete("vendor");
      if (state.sort !== "default") u.searchParams.set("sort", state.sort);
      else u.searchParams.delete("sort");
      if (state.tab !== "devices") u.searchParams.set("tab", state.tab);
      else u.searchParams.delete("tab");
      window.history.replaceState(null, "", u.toString());
    } catch (_) {}
  }

  function applyFilters() {
    if (!state.data) return;
    const groups = state.data.groups;
    const qNorm = normalizeQueryTerms(state.query).trim();
    const tokens = qNorm ? qNorm.split(/\s+/).filter(Boolean) : [];
    const qCompact = compactText(qNorm);

    const intent = (window.DDAdvisor && typeof window.DDAdvisor.parseIntent === "function")
      ? window.DDAdvisor.parseIntent(state.query)
      : null;
    const hasIntent = Boolean(intent && intent.tags.length > 0);
    if (intent && typeof window.DDAdvisor.renderIntentChips === "function") {
      const lang = document.documentElement.lang === "en" ? "en" : "vi";
      window.DDAdvisor.renderIntentChips(document.getElementById("intent-chips"), intent, lang, () => {
        const si = document.getElementById("search-input");
        const cb = document.getElementById("clear-btn");
        state.query = "";
        if (si) si.value = "";
        if (cb) cb.classList.add("hidden");
        applyFilters();
      });
    }

    function runFilter(useIntent) {
      const effFamily = state.family !== "all" ? state.family : (useIntent && intent && intent.family ? intent.family : "all");
      const effPasswall = state.passwall !== "all" ? state.passwall : (useIntent && intent && intent.passwall ? intent.passwall : "all");
      const effKernel = useIntent && intent && intent.kernel ? intent.kernel : "all";
      const effTokens = useIntent && intent ? intent.tokens : tokens;
      const effCompact = useIntent && intent ? compactText(effTokens.join(" ")) : qCompact;
      const out = [];
      for (const dev of state.data.devices) {
        if (state.vendor !== "all" && String(dev.vendor || "").toLowerCase() !== state.vendor.toLowerCase()) continue;
        if (effFamily !== "all" || effPasswall !== "all" || effKernel !== "all") {
          const hasCombo = dev.builds.some((b) => {
            const g = groups[b.g];
            if (!g) return false;
            if (effFamily !== "all" && g.family !== effFamily) return false;
            if (effPasswall !== "all" && Boolean(g.passwall) !== (effPasswall === "passwall")) return false;
            if (effKernel !== "all" && String(g.kernel || "") !== effKernel) return false;
            return true;
          });
          if (!hasCombo) continue;
        }
        const sc = scoreDevice(dev, effTokens, effCompact);
        if (sc > 0) out.push({ dev, sc });
      }
      return { out, effFamily, effPasswall, effKernel };
    }

    let res = runFilter(hasIntent);
    if (hasIntent && res.out.length === 0) {
      res = runFilter(false);
    }
    state.activeFilters = { family: res.effFamily, passwall: res.effPasswall, kernel: res.effKernel };
    const scored = res.out;
    if (state.sort === "downloads") {
      scored.sort((a, b) => getDeviceDownloads(b.dev) - getDeviceDownloads(a.dev) || getDevicePortalClicks(b.dev) - getDevicePortalClicks(a.dev) || b.sc - a.sc || NAT_COLLATOR.compare(a.dev.name, b.dev.name) || NAT_COLLATOR.compare(a.dev.id, b.dev.id));
    } else if (tokens.length) {
      scored.sort((a, b) => b.sc - a.sc || NAT_COLLATOR.compare(a.dev.name, b.dev.name) || NAT_COLLATOR.compare(a.dev.id, b.dev.id));
    } else {
      scored.sort((a, b) => NAT_COLLATOR.compare(a.dev.name, b.dev.name) || NAT_COLLATOR.compare(a.dev.id, b.dev.id));
    }
    state.filtered = scored.map((x) => x.dev);
    state.limit = PAGE_SIZE;

    // Auto-expand when user narrows down to <= 4 devices
    if (state.filtered.length > 0 && state.filtered.length <= 4) {
      state.filtered.forEach((d) => state.expandedIds.add(d.id));
    }

    renderDevices();
    syncUrlQuery();
  }

  function buildVariantCard(dev, build, group) {
    const badges = [
      el("span", { class: group.family === "wifi7" ? "badge badge-wifi7" : group.kernel === "6.12" ? "badge badge-k612" : "badge badge-k618", text: group.short_label }),
      el("span", { class: group.passwall ? "badge badge-pw" : "badge badge-clean", text: group.passwall ? "🛡️ PassWall 2" : "⚡ Bản Thuần" }),
      el("span", { class: "badge", text: "Kernel " + group.kernel }),
    ];
    if (window.DDAdvisor && typeof window.DDAdvisor.getTruthBadge === "function") {
      const tb = window.DDAdvisor.getTruthBadge(group, document.documentElement.lang === "en" ? "en" : "vi");
      badges.push(el("span", { class: "badge truth-badge " + tb.cls, text: tb.label }));
    }

    const metaParts = [
      el("span", { text: "Tăng tốc: " + group.accel }),
      el("span", { text: "Ngày: " + group.build_date }),
    ];
    if (group.modem_version) {
      metaParts.push(el("span", { text: "Modem: v" + group.modem_version }));
    }

    const links = [
      el("a", { href: safeUrl(group.release_url), target: "_blank", rel: "noopener noreferrer", text: "Trang Release ↗" }),
    ];
    if (group.sha256_url) {
      links.push(el("a", { href: safeUrl(group.sha256_url), target: "_blank", rel: "noopener noreferrer", text: "sha256sums" }));
    }
    if (group.rollback_url) {
      links.push(el("a", { href: safeUrl(group.rollback_url), target: "_blank", rel: "noopener noreferrer", text: "⏪ Rollback (" + group.rollback_date + ")" }));
    }

    function makeFileRow(f) {
      const [fname, ftype, fsize, fsha, fdl] = f;
      const dlUrl = safeUrl(group.dl_base + fname);
      const btns = [
        el("a", { class: "btn-download", href: dlUrl, "data-device-id": dev.id, target: "_blank", rel: "noopener noreferrer", text: "⬇ Tải về" }),
      ];
      if (fsha) {
        btns.push(
          el("button", {
            type: "button",
            class: "btn-copy",
            title: "Sao chép SHA-256: " + fsha,
            text: "SHA256",
            onclick: () => copyText(fsha, "SHA-256 của " + fname),
          })
        );
      }
      return el("div", { class: "file-row" }, [
        el("div", { class: "file-info" }, [
          el("div", { class: "file-top" }, [
            el("span", { class: "file-type ft-" + ftype, text: fileTypeLabel(ftype) }),
            el("span", { class: "file-size", text: formatBytes(fsize) }),
            Number(fdl) > 0 ? el("span", { class: "file-dl", title: "Lượt tải thật của tệp này (đã lọc nền bot/CI)", text: "⬇ " + Number(fdl).toLocaleString("vi-VN") }) : null,
          ]),
          el("div", { class: "file-name", text: fname }),
        ]),
        el("div", { class: "file-actions" }, btns),
      ]);
    }

    const step1SuffixLow = dev && dev.flash && dev.flash.s ? String(dev.flash.s).toLowerCase() : "";
    const hasDirectBin = build.f.some((x) => x[1] === "factory" || x[1] === "ubi");
    const isPrimaryForDev = (f) => {
      if (f[1] === "kit" && hasDirectBin) return false;
      return (
        PRIMARY_FILE_TYPES.has(f[1]) ||
        (step1SuffixLow && !step1SuffixLow.includes(" ") && String(f[0]).toLowerCase().endsWith(step1SuffixLow))
      );
    };
    const primaryList = build.f.filter(isPrimaryForDev);
    const extraList = build.f.filter((f) => !isPrimaryForDev(f));
    const filesNodes = [];
    if (primaryList.length > 0) {
      primaryList.forEach((f) => filesNodes.push(makeFileRow(f)));
      if (extraList.length > 0) {
        filesNodes.push(
          el("details", { class: "extra-files" }, [
            el("summary", { text: "🛠️ Tệp cứu hộ / U-Boot / Initramfs (" + extraList.length + " tệp)" }),
            el("div", { class: "files-list" }, extraList.map(makeFileRow)),
          ])
        );
      }
    } else {
      extraList.forEach((f) => filesNodes.push(makeFileRow(f)));
    }

    return el("article", { class: "variant-card" }, [
      el("div", { class: "variant-head" }, [
        el("div", { class: "variant-badges" }, badges),
        el("div", { class: "variant-meta" }, metaParts),
        el("div", { class: "variant-links" }, links),
      ]),
      el("div", { class: "files-list" }, filesNodes),
    ]);
  }

  function renderDeviceCard(dev) {
    const groups = state.data.groups;
    const isOpen = state.expandedIds.has(dev.id);
    const af = state.activeFilters || { family: state.family, passwall: state.passwall, kernel: "all" };
    const matchingBuilds = dev.builds.filter((b) => {
      const g = groups[b.g];
      if (!g) return false;
      if (af.family !== "all" && g.family !== af.family) return false;
      if (af.passwall === "passwall" && !g.passwall) return false;
      if (af.passwall === "clean" && g.passwall) return false;
      if (af.kernel !== "all" && String(g.kernel || "") !== af.kernel) return false;
      return true;
    });
    const showBuilds = matchingBuilds.length ? matchingBuilds : dev.builds;

    const hasClean = dev.builds.some((b) => groups[b.g] && !groups[b.g].passwall);
    const hasPw = dev.builds.some((b) => groups[b.g] && groups[b.g].passwall);
    const kernels = Array.from(new Set(dev.builds.map((b) => groups[b.g] && groups[b.g].kernel).filter(Boolean)));
    const totalFiles = showBuilds.reduce((acc, b) => acc + b.f.length, 0);

    const hasCritical = Boolean(dev.flash && dev.flash.c);
    const dlUsers = getDeviceDownloads(dev);
    const dlBadgeCls = dlUsers <= 0
      ? "badge badge-dl hidden"
      : (state.topDeviceId && dev.id === state.topDeviceId ? "badge badge-dl badge-dl-top" : "badge badge-dl");
    const metaBadges = [
      el("span", { class: "badge", text: dev.vendor }),
      dev.soc ? el("span", { class: "badge badge-soc", text: dev.soc }) : null,
      ...kernels.map((k) => el("span", { class: k === "6.12" ? "badge badge-k612" : "badge badge-k618", text: "K" + k })),
      hasClean ? el("span", { class: "badge badge-clean", text: "Thuần" }) : null,
      hasPw ? el("span", { class: "badge badge-pw", text: "PassWall 2" }) : null,
      hasCritical ? el("span", { class: "badge badge-critical", text: "🚨 Lưu ý Layout / Phần cứng" }) : null,
      el("span", { class: "badge", text: showBuilds.length + " phiên bản · " + totalFiles + " tệp" }),
      el("span", { class: dlBadgeCls, "data-dl-dev": dev.id, title: formatDeviceDlTitle(dev), text: formatDeviceDlBadge(dev) }),
    ];

    const headerBtn = el(
      "button",
      {
        type: "button",
        class: "device-header",
        "aria-expanded": isOpen ? "true" : "false",
        onclick: () => {
          if (state.expandedIds.has(dev.id)) state.expandedIds.delete(dev.id);
          else state.expandedIds.add(dev.id);
          renderDevices();
        },
      },
      [
        el("div", null, [
          el("div", { class: "device-title-row" }, [
            el("span", { class: "device-name", text: dev.name }),
            el("span", { class: "device-pid", text: dev.pid }),
          ]),
          el("div", { class: "device-meta-row" }, metaBadges),
        ]),
        el("div", { class: "device-right" }, [
          el("span", { class: "chevron", "aria-hidden": "true", text: "▼" }),
        ]),
      ]
    );

    const cardChildren = [headerBtn];
    if (isOpen) {
      const shareUrl = window.location.origin + window.location.pathname + "?q=" + encodeURIComponent(dev.pid);
      const subParts = [];
      if (dev.titles && dev.titles.length > 1) {
        subParts.push("Tên khác: " + dev.titles.slice(1).join(" · "));
      }
      if (dev.supported && dev.supported.length) {
        subParts.push("Board ID: " + dev.supported.join(", "));
      }

      const bodyChildren = [
        el("div", { class: "device-subinfo" }, [
          el("span", { text: subParts.join("  |  ") }),
          el("button", {
            type: "button",
            class: "btn-copy",
            text: "🔗 Copy link máy này",
            onclick: () => copyText(shareUrl, "link tìm thiết bị " + dev.name),
          }),
        ]),
      ];

      const critText = (dev.flash && dev.flash.c) ? String(dev.flash.c) : "";
      const warnItems = Array.isArray(dev.warnings) ? dev.warnings : [];
      if (critText || warnItems.length) {
        const noticeChildren = [
          el("div", { class: "critical-notice-head" }, [
            el("span", { class: "critical-pill", text: critText ? "🚨 LƯU Ý ĐẶC BIỆT BẮT BUỘC ĐỌC" : "⚠️ LƯU Ý KỸ THUẬT & MODEM" }),
            el("strong", { text: critText ? "Cảnh báo chống Brick & Phân vùng riêng cho " + dev.name : "Lưu ý khi nâng cấp & hỗ trợ Modem 4G/5G" }),
          ]),
        ];
        if (critText) {
          noticeChildren.push(el("p", { class: "critical-lead", text: critText }));
        }
        if (warnItems.length) {
          noticeChildren.push(el("ul", { class: "critical-list" }, warnItems.map((w) => el("li", { text: w }))));
        }
        bodyChildren.push(
          el("div", { class: "critical-notice-box" + (critText ? " is-danger" : "") }, noticeChildren)
        );
      }

      const guideNode = renderFlashGuideSection(dev, showBuilds);
      if (guideNode) {
        bodyChildren.push(guideNode);
      }

      const IB_MAP = {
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
        "Duydoan-6.12-Filogic-MT7987-HNAT": { prio: 1, target: "mediatek/filogic", ibTag: "ib-Duydoan-6.12-Filogic-MT7987-HNAT" },
        "Duydoan-6.12-FullNSS-IPQ50xx": { prio: 1, target: "qualcommax/ipq50xx", ibTag: "ib-Duydoan-6.12-FullNSS-IPQ50xx" },
        "Duydoan-Master-Airoha-EN7523": { prio: 2, target: "airoha/en7523", ibTag: "ib-Duydoan-Master-Airoha-EN7523" },
        "Duydoan-Master-Rockchip-ARMv8-All": { prio: 2, target: "rockchip/armv8", ibTag: "ib-Duydoan-Master-Rockchip-ARMv8-All" },
        "Duydoan-ZWRT-ZTE-ZX279133": { prio: 2, target: "zte/zx279133", ibTag: "ib-Duydoan-ZWRT-ZTE-ZX279133" },
        "Duydoan-ZWRT-ZTE-ZX279132": { prio: 2, target: "zte/zx279132", ibTag: "ib-Duydoan-ZWRT-ZTE-ZX279132" },
        "Duydoan-WiFi7-QualcommBE-IPQ95xx": { prio: 3, target: "qualcommbe/ipq95xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ95xx" },
        "Duydoan-WiFi7-QualcommBE-IPQ53xx": { prio: 3, target: "qualcommbe/ipq53xx", ibTag: "ib-Duydoan-WiFi7-QualcommBE-IPQ53xx" },
      };
      let ibMatch = null;
      for (const b of showBuilds) {
        const g = groups[b.g];
        if (!g || !g.key) continue;
        const baseKey = String(g.key).replace(/-Passwall$/, "").replace(/^Duydoan-Master-Passwall-/, "Duydoan-Master-");
        const cand = IB_MAP[baseKey];
        if (cand && (!ibMatch || cand.prio < ibMatch.prio)) {
          ibMatch = cand;
        }
      }
      if (ibMatch || dev.pid === "jdcloud_re-cs-02") {
        const qs = new URLSearchParams({ profile: dev.pid });
        if (ibMatch) {
          qs.set("target", ibMatch.target);
          qs.set("ib_tag", ibMatch.ibTag);
        }
        const warnNote = hasCritical ? " · Lưu ý kiểm tra dung lượng Flash Guard trước khi chọn nhiều gói nặng!" : "";
        bodyChildren.push(
          el("div", { class: "luci-builder-cta" }, [
            el("div", { class: "luci-builder-cta-copy" }, [
              el("strong", { text: "🛠️ Tùy chọn LuCI & Build Nhanh (kiddin9/op-packages + immortalwrt/luci)" }),
              el("p", {
                text: "Chọn thêm gói LuCI (WOL Plus, iPerf3 Server, SQM, TTYD, ZeroTier, Design Theme...) và đóng gói nhanh từ ImageBuilder (Doanduy Build System)" + warnNote,
              }),
            ]),
            el("a", {
              class: "luci-builder-cta-btn",
              href: "luci-builder/?" + qs.toString(),
              text: "Mở Tùy Chọn LuCI →",
            }),
          ])
        );
      }

      const blItems = Array.isArray(state.bootloaders?.[dev.pid]) ? state.bootloaders[dev.pid] : [];
      if (blItems.length > 0) {
        bodyChildren.push(
          el("div", { class: "luci-builder-cta" }, [
            el("div", { class: "luci-builder-cta-copy" }, [
              el("strong", { text: "🛡️ U-Boot Cứu Hộ (Có DHCP / Dual-Slot A/B) — Tách biệt khỏi OTA" }),
              el("p", {
                text: blItems[0].warning || "Chỉ nạp thủ công qua mtd/installer. Không dùng qua Sysupgrade/OTA.",
              }),
            ]),
            el(
              "div",
              { class: "variant-files" },
              blItems.map((bi) => {
                const href = safeUrl(bi.url);
                if (!href) return null;
                return el("a", {
                  class: "luci-builder-cta-btn",
                  href,
                  target: "_blank",
                  rel: "noopener noreferrer",
                  title: `${bi.name} · SHA-256: ${bi.sha256 || ""}`,
                  text: `${bi.label || bi.name} (${formatBytes(bi.size || 0)}) · ${String(bi.sha256 || "").slice(0, 8)}`,
                });
              }).filter(Boolean)
            ),
          ])
        );
      }

      bodyChildren.push(
        el(
          "div",
          { class: "variants-grid" },
          showBuilds.map((b) => buildVariantCard(dev, b, groups[b.g]))
        )
      );

      cardChildren.push(el("div", { class: "device-body" }, bodyChildren));
    }

    return el("section", { class: "device-card" + (isOpen ? " open" : "") }, cardChildren);
  }

  function renderDevices() {
    const listEl = document.getElementById("device-list");
    const summaryEl = document.getElementById("result-summary");
    const loadMoreBtn = document.getElementById("btn-load-more");
    const resetBtn = document.getElementById("btn-reset");
    const expandBtn = document.getElementById("btn-expand-all");
    const countBadge = document.getElementById("count-devices");

    const total = state.filtered.length;
    countBadge.textContent = String(total);

    const hasFilters = Boolean(state.query.trim() || state.family !== "all" || state.passwall !== "all" || state.vendor !== "all");
    resetBtn.classList.toggle("hidden", !hasFilters);
    expandBtn.classList.toggle("hidden", total === 0 || total > 12);
    if (total > 0 && total <= 12) {
      const allOpen = state.filtered.every((d) => state.expandedIds.has(d.id));
      expandBtn.textContent = allOpen ? "Thu gọn tất cả" : "Mở tất cả";
      expandBtn.dataset.mode = allOpen ? "collapse" : "expand";
    }

    const visible = state.filtered.slice(0, state.limit);
    const isZeroRebuild = Boolean(state.data && state.data.rebuilding && (state.data.devices || []).length === 0);
    summaryEl.textContent =
      isZeroRebuild
        ? "Hệ thống đang biên dịch loạt ROM mới trên GitHub Actions — danh sách thiết bị sẽ tự động xuất hiện ngay khi nhánh đầu tiên build xong."
        : total === 0
        ? "Không tìm thấy thiết bị phù hợp."
        : "Tìm thấy " + total + " thiết bị" + (visible.length < total ? " (đang hiện " + visible.length + ")" : "") + " — bấm vào thiết bị để xem đủ phiên bản & tải về.";

    listEl.textContent = "";
    if (total === 0) {
      if (isZeroRebuild) {
        listEl.appendChild(
          el("div", { class: "empty-state" }, [
            el("p", { text: "🚀 Toàn bộ 6 nhánh ROM mới đang được biên dịch sạch từ đầu trên GitHub Actions." }),
            el("p", { text: "Portal sẽ tự động cập nhật ngay khi từng nhánh phát hành xong (không còn link cũ 404)." }),
            el("p", null, [
              el("a", {
                class: "btn-secondary",
                href: safeUrl(ALLOWED_URL_PREFIX + "actions"),
                target: "_blank",
                rel: "noopener noreferrer",
                text: "⚙️ Xem tiến độ Build trực tiếp trên GitHub Actions ↗",
              }),
            ]),
          ])
        );
      } else {
        listEl.appendChild(
          el("div", { class: "empty-state" }, [
            el("p", { text: "Không có router nào khớp với bộ lọc hoặc từ khóa hiện tại." }),
            el("p", { text: "Thử nhập ngắn gọn hơn (VD: AX3000T, NR3053, BE7000, R4S, ASUS, Xiaomi) hoặc bấm Đặt lại bộ lọc." }),
          ])
        );
      }
      loadMoreBtn.classList.add("hidden");
      return;
    }

    const frag = document.createDocumentFragment();
    for (const dev of visible) {
      frag.appendChild(renderDeviceCard(dev));
    }
    listEl.appendChild(frag);

    if (visible.length < total) {
      loadMoreBtn.classList.remove("hidden");
      loadMoreBtn.textContent = "Hiển thị thêm (" + (total - visible.length) + " thiết bị còn lại)";
    } else {
      loadMoreBtn.classList.add("hidden");
    }
  }

  function renderReleasesDirectory() {
    const root = document.getElementById("releases-directory");
    const groups = state.data.groups || [];
    document.getElementById("count-releases").textContent = String(groups.length);
    root.textContent = "";

    if (groups.length === 0) {
      root.appendChild(
        el("div", { class: "empty-state" }, [
          el("p", { text: "🚀 Chưa có bản phát hành mới trong đợt rebuild hiện tại — các nhánh đang biên dịch trên GitHub Actions." }),
        ])
      );
      return;
    }

    const byFam = new Map();
    for (const g of groups) {
      if (!byFam.has(g.family_label)) byFam.set(g.family_label, []);
      byFam.get(g.family_label).push(g);
    }

    for (const [famLabel, items] of byFam.entries()) {
      const rows = items.map((g) =>
        el("tr", null, [
          el("td", null, [
            el("strong", { text: g.short_label }),
            document.createTextNode(" "),
            el("span", { class: "device-pid", text: g.branch }),
          ]),
          el("td", null, [
            el("span", { class: g.passwall ? "badge badge-pw" : "badge badge-clean", text: g.passwall ? "🛡️ PassWall 2" : "⚡ Bản Thuần" }),
          ]),
          el("td", { text: g.device_count + " máy (" + (g.firmware_count != null ? g.firmware_count : g.asset_count) + " tệp ROM)" }),
          el("td", null, [
            el("a", { href: safeUrl(g.release_url), target: "_blank", rel: "noopener noreferrer", text: g.build_date + " ↗" }),
          ]),
          el("td", null, [
            g.rollback_url
              ? el("a", { href: safeUrl(g.rollback_url), target: "_blank", rel: "noopener noreferrer", text: "⏪ " + g.rollback_date })
              : el("span", { text: "—" }),
          ]),
        ])
      );

      root.appendChild(
        el("section", { class: "dir-section" }, [
          el("h2", { text: famLabel }),
          el("p", { class: "table-scroll-hint", text: "← Vuốt ngang để xem đủ cột Bản Mới Nhất & Rollback →" }),
          el("div", { class: "table-wrap" }, [
            el("table", null, [
              el("thead", null, [
                el("tr", null, [
                  el("th", { text: "Nhóm & Nhánh" }),
                  el("th", { text: "Biến Thể" }),
                  el("th", { text: "Quy Mô" }),
                  el("th", { text: "Bản Mới Nhất" }),
                  el("th", { text: "Bản Dự Phòng" }),
                ]),
              ]),
              el("tbody", null, rows),
            ]),
          ]),
        ])
      );
    }
  }

  function renderActionsDirectory() {
    const countActionsEl = document.getElementById("count-actions");
    if (countActionsEl) countActionsEl.textContent = String(WORKFLOWS.length);
    const countBannerEl = document.getElementById("count-actions-banner");
    if (countBannerEl) countBannerEl.textContent = String(WORKFLOWS.length);
    const root = document.getElementById("actions-directory");
    root.textContent = "";
    for (const group of WORKFLOWS_CATALOG) {
      const rows = group.items.map((wf) =>
        el("tr", null, [
          el("td", null, [
            el("a", {
              href: safeUrl(ALLOWED_URL_PREFIX + "actions/workflows/" + wf.file),
              target: "_blank",
              rel: "noopener noreferrer",
              text: wf.name,
            }),
          ]),
          el("td", null, [el("span", { class: "device-pid", text: wf.branch })]),
          el("td", { text: wf.desc }),
        ])
      );
      root.appendChild(
        el("section", { class: "dir-section" }, [
          el("h2", { text: group.tier }),
          el("p", { class: "table-scroll-hint", text: "← Vuốt ngang để xem đủ tên nhánh & mô tả →" }),
          el("div", { class: "table-wrap" }, [
            el("table", null, [
              el("thead", null, [
                el("tr", null, [
                  el("th", { text: "Workflow (Actions Sidebar)" }),
                  el("th", { text: "Nhánh" }),
                  el("th", { text: "Chức Năng" }),
                ]),
              ]),
              el("tbody", null, rows),
            ]),
          ]),
        ])
      );
    }
  }

  function switchTab(tabId, shouldSyncUrl) {
    state.tab = tabId;
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      const active = btn.dataset.tab === tabId;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.getElementById("panel-devices").classList.toggle("hidden", tabId !== "devices");
    document.getElementById("panel-releases").classList.toggle("hidden", tabId !== "releases");
    document.getElementById("panel-actions").classList.toggle("hidden", tabId !== "actions");
    if (shouldSyncUrl !== false && state.data) syncUrlQuery();
  }

  function initControls() {
    const searchInput = document.getElementById("search-input");
    const clearBtn = document.getElementById("clear-btn");

    let inputDebounce = null;

    function setQuery(val) {
      if (inputDebounce) { clearTimeout(inputDebounce); inputDebounce = null; }
      state.query = val;
      searchInput.value = val;
      clearBtn.classList.toggle("hidden", !val);
      if (state.tab !== "devices") switchTab("devices", false);
      applyFilters();
    }

    searchInput.addEventListener("input", (e) => {
      const val = e.target.value;
      state.query = val;
      clearBtn.classList.toggle("hidden", !val);
      if (state.tab !== "devices") switchTab("devices", false);
      if (inputDebounce) clearTimeout(inputDebounce);
      inputDebounce = setTimeout(() => { inputDebounce = null; applyFilters(); }, 120);
    });

    clearBtn.addEventListener("click", () => {
      setQuery("");
      searchInput.focus();
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && document.activeElement !== searchInput && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        searchInput.focus();
      } else if (e.key === "Escape" && document.activeElement === searchInput && searchInput.value) {
        setQuery("");
      }
    });

    const quickBox = document.getElementById("quick-chips");
    quickBox.appendChild(el("span", { class: "quick-label", text: "Tìm nhanh:" }));
    for (const term of QUICK_DEVICES) {
      quickBox.appendChild(
        el("button", {
          type: "button",
          class: "chip",
          text: term,
          onclick: () => setQuery(term),
        })
      );
    }

    const famBox = document.getElementById("family-filters");
    for (const fam of FAMILIES) {
      famBox.appendChild(
        el("button", {
          type: "button",
          class: "chip" + (fam.id === "all" ? " active" : ""),
          "data-family": fam.id,
          text: fam.label,
          onclick: () => {
            state.family = fam.id;
            famBox.querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c.dataset.family === fam.id));
            if (state.tab !== "devices") switchTab("devices");
            applyFilters();
          },
        })
      );
    }

    document.getElementById("pw-filter").addEventListener("change", (e) => {
      state.passwall = e.target.value;
      if (state.tab !== "devices") switchTab("devices", false);
      applyFilters();
    });

    document.getElementById("vendor-filter").addEventListener("change", (e) => {
      state.vendor = e.target.value;
      if (state.tab !== "devices") switchTab("devices", false);
      applyFilters();
    });

    const sortSel = document.getElementById("sort-filter");
    if (sortSel) {
      sortSel.addEventListener("change", (e) => {
        state.sort = e.target.value || "default";
        if (state.tab !== "devices") switchTab("devices", false);
        applyFilters();
      });
    }

    document.getElementById("btn-load-more").addEventListener("click", () => {
      state.limit += PAGE_SIZE;
      renderDevices();
    });

    document.getElementById("btn-expand-all").addEventListener("click", (e) => {
      const collapse = e.currentTarget.dataset.mode === "collapse";
      state.filtered.forEach((d) => {
        if (collapse) state.expandedIds.delete(d.id);
        else state.expandedIds.add(d.id);
      });
      renderDevices();
    });

    document.getElementById("btn-reset").addEventListener("click", () => {
      if (inputDebounce) { clearTimeout(inputDebounce); inputDebounce = null; }
      state.query = "";
      state.family = "all";
      state.passwall = "all";
      state.vendor = "all";
      state.sort = "default";
      state.expandedIds.clear();
      searchInput.value = "";
      clearBtn.classList.add("hidden");
      document.getElementById("pw-filter").value = "all";
      document.getElementById("vendor-filter").value = "all";
      const sortResetEl = document.getElementById("sort-filter");
      if (sortResetEl) sortResetEl.value = "default";
      famBox.querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c.dataset.family === "all"));
      applyFilters();
    });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab || "devices", true));
    });

    const safetyToggleBtn = document.getElementById("safety-toggle-btn");
    const safetyBody = document.getElementById("safety-callout-body");
    if (safetyToggleBtn && safetyBody) {
      function applySafetyState(collapsed) {
        safetyBody.classList.toggle("hidden", collapsed);
        safetyToggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
        safetyToggleBtn.textContent = collapsed ? "Xem 4 quy tắc ▼" : "Thu gọn ▲";
      }
      let savedCollapsed = false;
      try {
        savedCollapsed = localStorage.getItem("duydoan-safety-collapsed") === "1";
      } catch (_) {}
      applySafetyState(savedCollapsed);
      safetyToggleBtn.addEventListener("click", () => {
        const nextCollapsed = !safetyBody.classList.contains("hidden");
        applySafetyState(nextCollapsed);
        try {
          if (nextCollapsed) localStorage.setItem("duydoan-safety-collapsed", "1");
          else localStorage.removeItem("duydoan-safety-collapsed");
        } catch (_) {}
      });
    }

    // Apply URL deep-link params (?q=, ?family=, ?pw=, ?vendor=, ?sort=, ?tab=)
    try {
      const params = new URLSearchParams(window.location.search);
      const q = params.get("q");
      const fam = params.get("family");
      const pw = params.get("pw");
      const ven = params.get("vendor");
      const sort = params.get("sort");
      const tab = params.get("tab");
      if (q) {
        state.query = q;
        searchInput.value = q;
        clearBtn.classList.remove("hidden");
      }
      if (fam && FAMILIES.some((f) => f.id === fam)) {
        state.family = fam;
        famBox.querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c.dataset.family === fam));
      }
      if (pw === "clean" || pw === "passwall") {
        state.passwall = pw;
        document.getElementById("pw-filter").value = pw;
      }
      if (ven) {
        state.vendor = ven;
      }
      if (sort === "downloads") {
        state.sort = "downloads";
        const sortInitEl = document.getElementById("sort-filter");
        if (sortInitEl) sortInitEl.value = "downloads";
      }
      if (tab === "releases" || tab === "actions") {
        switchTab(tab, false);
      }
    } catch (_) {}

    if (state.tab === "devices" && window.matchMedia && window.matchMedia("(pointer:fine)").matches) {
      searchInput.focus();
    }
  }

  async function boot() {
    initTheme();
    initControls();
    renderActionsDirectory();

    try {
      const verQ = (document.querySelector('script[src*="app.js?v="]')?.src.split("?v=")[1]) || String(Math.floor(Date.now() / 60000));
      const resp = await fetch("data/devices.json?v=" + encodeURIComponent(verQ), { cache: "no-cache" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      state.data = data;
      try {
        const blResp = await fetch("data/recovery-bootloaders.json?v=" + encodeURIComponent(verQ), { cache: "no-cache" });
        if (blResp.ok) {
          const blData = await blResp.json();
          if (blData && typeof blData.devices === "object" && blData.devices) state.bootloaders = blData.devices;
        }
      } catch (_) {}
      prepareIndex(data);
      renderTopDownloads();
      refreshLiveTotal();

      const st = data.stats || {};
      const expGroups = Number(data.expected_groups) || 31;
      const isRebuilding = Boolean(data.rebuilding) || (st.groups || 0) < expGroups;
      if (st.devices > 0) {
        document.title = `Duydoan Firmware Finder · ${st.devices} Thiết Bị OpenWrt / ImmortalWrt`;
        document.getElementById("hero-meta").textContent =
          (st.devices || 0) + " thiết bị · " + (st.groups || 0) + "/" + expGroups + " nhóm ROM · " + (st.files || 0) + " tệp tải trực tiếp";
      } else {
        document.getElementById("hero-meta").textContent = "Đang biên dịch đợt ROM mới trên GitHub Actions...";
      }
      document.getElementById("footer-updated").textContent =
        "Dữ liệu tự động đồng bộ từ GitHub Releases lúc: " + formatVietnamTime(data.generated_at);

      const relBanner = document.getElementById("releases-info-banner");
      if (relBanner && Array.isArray(data.groups) && data.groups.length > 0) {
        const famCnt = new Set(data.groups.map((g) => g.family).filter(Boolean)).size;
        relBanner.replaceChildren(
          el("strong", { text: "Mục lục các nhóm firmware chính thức:" }),
          document.createTextNode(` Toàn bộ ${data.groups.length} nhóm ROM được gom gọn theo ${famCnt} dòng chip, tách rõ `),
          el("strong", { text: "Bản Mới Nhất" }),
          document.createTextNode(" và "),
          el("strong", { text: "⏪ Bản Rollback" }),
          document.createTextNode(" (tự động đồng bộ ngay sau mỗi đợt build).")
        );
      }

      const rbBanner = document.getElementById("rebuild-banner");
      if (isRebuilding) {
        rbBanner.textContent = "";
        const msg = (st.groups || 0) === 0
          ? "🚀 Hệ thống đang biên dịch mới sạch toàn bộ " + expGroups + " nhóm ROM trên GitHub Actions. Trang này sẽ tự động cập nhật ngay khi từng nhánh hoàn tất!"
          : "⚡ Đang cập nhật đợt build mới: đã sẵn sàng " + st.groups + "/" + expGroups + " nhóm ROM — các nhóm còn lại sẽ tự động hiển thị ngay khi build xong.";
        rbBanner.appendChild(el("span", { text: msg }));
        rbBanner.appendChild(
          el("a", {
            href: safeUrl(ALLOWED_URL_PREFIX + "actions"),
            target: "_blank",
            rel: "noopener noreferrer",
            text: "Xem tiến độ Actions ↗",
          })
        );
        rbBanner.classList.remove("hidden");
      } else {
        rbBanner.classList.add("hidden");
      }

      // Populate vendor dropdown with case-insensitive deduplication sorted by device count
      const vMap = new Map();
      for (const d of data.devices || []) {
        const rawV = String(d.vendor || "Khác").trim() || "Khác";
        const key = rawV.toLowerCase();
        if (!vMap.has(key)) {
          vMap.set(key, { label: rawV, count: 0 });
        } else {
          const cur = vMap.get(key).label;
          if ((rawV === rawV.toUpperCase() && cur !== cur.toUpperCase()) || (cur === cur.toLowerCase() && rawV !== rawV.toLowerCase())) {
            vMap.get(key).label = rawV;
          }
        }
        vMap.get(key).count += 1;
      }
      const vendorSel = document.getElementById("vendor-filter");
      Array.from(vMap.values())
        .sort((a, b) => b.count - a.count || NAT_COLLATOR.compare(a.label, b.label))
        .forEach(({ label, count }) => {
          vendorSel.appendChild(el("option", { value: label, text: label + " (" + count + ")" }));
        });
      if (state.vendor !== "all") {
        const rawVenKey = state.vendor.trim().toLowerCase();
        const aliasedVen = VENDOR_URL_ALIASES[rawVenKey] ? VENDOR_URL_ALIASES[rawVenKey].toLowerCase() : rawVenKey;
        const matchV = vMap.get(aliasedVen) || vMap.get(rawVenKey);
        if (matchV) {
          state.vendor = matchV.label;
          vendorSel.value = matchV.label;
        } else {
          state.vendor = "all";
        }
      }

      renderReleasesDirectory();
      applyFilters();
    } catch (err) {
      document.getElementById("hero-meta").textContent = "Lỗi tải danh mục firmware";
      document.getElementById("result-summary").textContent = "Không tải được data/devices.json (" + String(err.message || err) + ").";
    }
  }

  let refreshLiveTotal = () => {};
  function initLiveStats() {
    const RELAY = "https://debian.tail4005ab.ts.net:10000";
    const box = document.getElementById("live-stats");
    if (!box) return;
    const stats = { dl_clean: 0, dl_pw2: 0, dl_custom: 0, custom_builds: 0 };
    const fmt = (n) => Number(n || 0).toLocaleString("vi-VN");
    const syncBadges = () => {
      const devById = state.data && Array.isArray(state.data.devices)
        ? new Map(state.data.devices.map((d) => [d.id, d]))
        : null;
      document.querySelectorAll("[data-dl-dev]").forEach((node) => {
        const id = node.getAttribute("data-dl-dev");
        const dev = devById && devById.get(id);
        if (!dev) return;
        const users = getDeviceDownloads(dev);
        node.textContent = formatDeviceDlBadge(dev);
        node.setAttribute("title", formatDeviceDlTitle(dev));
        node.classList.toggle("hidden", users <= 0);
        node.classList.toggle("badge-dl-top", users > 0 && Boolean(state.topDeviceId) && dev.id === state.topDeviceId);
      });
    };
    const render = () => {
      const realTotal = getTotalRealUsers();
      const topList = getRankedTopDevices(1);
      const topOne = topList.length ? topList[0] : null;
      const pills = [
        el("span", {
          class: "live-stat-pill live-stat-real",
          title: "Tổng số người tải firmware thật trên toàn hệ thống (đã lọc nền bot/CI kiểm thử và chống đếm trùng cùng người tải nhiều tệp)",
        }, [document.createTextNode("👥 Tổng người tải thật: "), el("b", { text: fmt(realTotal) })]),
      ];
      if (topOne) {
        pills.push(
          el("button", {
            type: "button",
            class: "live-stat-pill live-stat-top",
            title: "Thiết bị được nhiều người thật tải về nhất · Bấm để mở nhanh " + topOne.dev.name,
            onclick: () => jumpToDevice(topOne.dev),
          }, [
            document.createTextNode("🏆 Tải nhiều nhất: "),
            el("b", { text: topOne.dev.name + " (" + fmt(topOne.dl) + ")" }),
          ])
        );
      }
      pills.push(
        el("span", { class: "live-stat-pill", title: "Người tải bản Thuần trực tiếp qua Portal (chống đếm trùng 24h/máy)" }, [document.createTextNode("⚡ Portal Thuần: "), el("b", { text: fmt(stats.dl_clean) })]),
        el("span", { class: "live-stat-pill", title: "Người tải bản PassWall 2 trực tiếp qua Portal (chống đếm trùng 24h/máy)" }, [document.createTextNode("🛡️ Portal PW2: "), el("b", { text: fmt(stats.dl_pw2) })]),
        el("span", { class: "live-stat-pill", title: "Người tải Custom LuCI qua Portal (chống đếm trùng 24h/máy)" }, [document.createTextNode("🧩 Custom LuCI: "), el("b", { text: fmt(stats.dl_custom) })]),
        el("span", { class: "live-stat-pill" }, [document.createTextNode("🔧 Đã build LuCI: "), el("b", { text: fmt(stats.custom_builds) })]),
      );
      box.replaceChildren(...pills);
      box.classList.remove("hidden");
    };
    const applyStats = (d) => {
      if (!d || !d.ok) return;
      state.statsLoaded = true;
      for (const k of Object.keys(stats)) stats[k] = Number(d[k] || 0);
      if (d.device_hits && typeof d.device_hits === "object") {
        state.deviceHits = Object.create(null);
        for (const [dk, dv] of Object.entries(d.device_hits)) {
          const cnt = Number(dv || 0);
          if (cnt > 0) state.deviceHits[dk] = cnt;
        }
      }
      renderTopDownloads();
      render();
      syncBadges();
      if (state.sort === "downloads") applyFilters();
    };
    refreshLiveTotal = render;
    fetch(RELAY + "/stats", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then(applyStats)
      .catch(() => {});
    document.addEventListener("click", (e) => {
      const a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
      if (!a) return;
      const href = String(a.getAttribute("href") || "");
      const low = href.toLowerCase();
      if (!/\.(bin|itb|ubi|img\.gz|squashfs)(\?|$)/.test(low)) return;
      let kind = "";
      if (low.includes("duydoan-luci-catalog/releases/download/")) kind = "custom";
      else if (low.includes("duydoan-ipq-mdt/releases/download/")) {
        kind = low.includes("passwall") && !low.includes("nopasswall") ? "pw2" : "clean";
      }
      if (!kind) return;
      const devId = (a.getAttribute("data-device-id") || "").trim();
      // Count 1 unique real user per device per 24h in this browser (downloading factory + sysupgrade = 1 person)
      if (!shouldCountRealUserDownload(devId || kind)) return;
      const url = RELAY + "/hit?type=" + kind + (devId ? "&device=" + encodeURIComponent(devId) : "");
      fetch(url, { method: "POST", keepalive: true })
        .then((r) => (r.ok ? r.json() : null))
        .then(applyStats)
        .catch(() => {});
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    boot();
    initLiveStats();
  });
})();
/* [/VERIFIED-GOLDEN] */

import("./i18n.js?v=20261228a");
