/* Duydoan Super-Intelligent Portal Advisor (CSP-safe, zero innerHTML, VI/EN) */
(function (global) {
  "use strict";

  const PENDING_IB_TAGS = new Set([
    "ib-Duydoan-6.12-Filogic-MT7987-HNAT",
    "ib-Duydoan-6.12-FullNSS-IPQ50xx",
  ]);

  function normalizeVi(input) {
    return String(input || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function makeEl(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === "text") node.textContent = v;
        else if (k === "class") node.className = v;
        else if (k.startsWith("on") && typeof v === "function") {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else if (v !== null && v !== undefined && v !== false) {
          node.setAttribute(k, v === true ? "" : String(v));
        }
      }
    }
    if (Array.isArray(children)) {
      for (const c of children) {
        if (c !== null && c !== undefined && c !== false) {
          node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
        }
      }
    }
    return node;
  }

  function parseIntent(rawQuery) {
    const norm = normalizeVi(rawQuery);
    const tokens = norm ? norm.split(" ").filter(Boolean) : [];
    const tags = [];
    let family = null;
    let passwall = null;
    let kernel = null;
    let flashHint = null;
    let modem = false;
    const kept = [];

    for (const tok of tokens) {
      if (tok === "nss" || tok === "fullnss") {
        family = family || "qualcomm-nss";
        tags.push({ id: "nss", labelVi: "Full-NSS 12.5", labelEn: "Full-NSS 12.5" });
      } else if (tok === "hnat" || tok === "wed") {
        family = family || "filogic-wed";
        tags.push({ id: "hnat", labelVi: "HNAT + WED", labelEn: "HNAT + WED" });
      } else if (tok === "wifi7" || tok === "be") {
        family = family || "wifi7";
        tags.push({ id: "wifi7", labelVi: "Wi-Fi 7 PPE", labelEn: "Wi-Fi 7 PPE" });
      } else if (tok === "airoha" || tok === "en7523") {
        tags.push({ id: "airoha", labelVi: "Airoha NPU", labelEn: "Airoha NPU" });
        kept.push(tok);
      } else if (tok === "zwrt" || tok === "zx279133" || tok === "zx279132") {
        family = family || "zte-zwrt";
        tags.push({ id: "zwrt", labelVi: "ZTE NPU/PON", labelEn: "ZTE NPU/PON" });
        kept.push(tok);
      } else if (tok === "passwall" || tok === "passwall2" || tok === "pw" || tok === "pw2") {
        passwall = "passwall";
        tags.push({ id: "pw", labelVi: "PassWall 2", labelEn: "PassWall 2" });
      } else if (tok === "thuan" || tok === "clean" || tok === "nopw") {
        passwall = "clean";
        tags.push({ id: "clean", labelVi: "Bản Thuần", labelEn: "Clean Build" });
      } else if (tok === "k612" || tok === "6.12" || tok === "25.12") {
        kernel = "6.12";
        tags.push({ id: "k612", labelVi: "Kernel 6.12", labelEn: "Kernel 6.12" });
      } else if (tok === "k618" || tok === "6.18") {
        kernel = "6.18";
        tags.push({ id: "k618", labelVi: "Kernel 6.18", labelEn: "Kernel 6.18" });
      } else if (tok === "k73" || tok === "7.3") {
        kernel = "7.3";
        tags.push({ id: "k73", labelVi: "Kernel 7.3", labelEn: "Kernel 7.3" });
      } else if (tok === "5g" || tok === "wwan" || tok === "modem" || tok === "mbim" || tok === "qmi") {
        modem = true;
        tags.push({ id: "modem", labelVi: "5G Modem Ready", labelEn: "5G Modem Ready" });
        kept.push(tok);
      } else if (tok === "16m" || tok === "32m" || tok === "nho") {
        flashHint = tok;
        tags.push({ id: "flash", labelVi: "Flash nhỏ", labelEn: "Small Flash" });
        kept.push(tok);
      } else {
        kept.push(tok);
      }
    }

    const dedup = [];
    const seen = new Set();
    for (const t of tags) {
      if (!seen.has(t.id)) {
        seen.add(t.id);
        dedup.push(t);
      }
    }

    return { raw: String(rawQuery || ""), norm, tokens: kept, tags: dedup, family, passwall, kernel, modem, flashHint };
  }

  function renderIntentChips(container, intent, lang, onClear) {
    if (!container) return;
    container.textContent = "";
    if (!intent || !intent.tags.length) {
      container.classList.add("hidden");
      return;
    }
    container.classList.remove("hidden");
    const isEn = lang === "en";
    container.appendChild(makeEl("span", {
      class: "intent-label",
      text: isEn ? "Smart intent:" : "Hiểu ngữ cảnh:",
    }));
    for (const t of intent.tags) {
      container.appendChild(makeEl("span", {
        class: "intent-chip",
        text: isEn ? t.labelEn : t.labelVi,
      }));
    }
    if (typeof onClear === "function") {
      container.appendChild(makeEl("button", {
        type: "button",
        class: "intent-clear",
        text: isEn ? "Clear" : "Bỏ lọc AI",
        onClick: onClear,
      }));
    }
  }

  function getTruthBadge(group, lang) {
    const isEn = lang === "en";
    const key = String((group && group.key) || "");
    const accel = String((group && group.accel) || "").toLowerCase();
    if (/FullNSS|IPQ(60xx|807x)/i.test(key) || accel.includes("nss")) {
      return { cls: "truth-nss", label: "HW: Full-NSS 12.5" };
    }
    if (/MT798[16]-HNAT-WED|filogic-wed/i.test(key) || (accel.includes("hnat") && accel.includes("wed"))) {
      return { cls: "truth-hnat", label: "HW: HNAT + WED" };
    }
    if (/MT7987-HNAT/i.test(key) || accel.includes("hnat")) {
      return { cls: "truth-hnat", label: "HW: MTK HNAT" };
    }
    if (/ZWRT|ZTE-ZX279/i.test(key) || accel.includes("zte")) {
      return { cls: "truth-ppe", label: "HW: ZTE NPU" };
    }
    if (/Airoha-EN7523-42X6/i.test(key)) {
      return { cls: "truth-ppe", label: "PON: EN7523 GPON + AX3000" };
    }
    if (/Airoha-EN7523/i.test(key) || accel.includes("airoha") || accel.includes("npu")) {
      return { cls: "truth-ppe", label: "HW: Airoha NPU" };
    }
    if (/QualcommBE|IPQ(53xx|95xx)/i.test(key)) {
      return { cls: "truth-ppe", label: "HW: QCOM PPE" };
    }
    if (/MediaTek|Filogic|MT762[12]/i.test(key) && accel.includes("ppe")) {
      return { cls: "truth-hnat", label: "HW: MediaTek PPE" };
    }
    if (accel.includes("ppe")) {
      return { cls: "truth-ppe", label: "HW: PPE Offload" };
    }
    if (/Broadcom-BCM6755/i.test(key)) {
      return { cls: "truth-ppe", label: "Hybrid: Broadcom BCM6755" };
    }
    if (/ZLT-X28/i.test(key)) {
      return { cls: "truth-ppe", label: "Hybrid: 5G CPE MT6890" };
    }
    if (/BCM4908|BCM685/i.test(key)) {
      return { cls: "truth-sw", label: "SoC: Broadcom ARM64" };
    }
    if (/RTL9617|Realtek/i.test(key)) {
      return { cls: "truth-sw", label: "SoC: Realtek PON" };
    }
    if (/Siflower|SF21/i.test(key)) {
      return { cls: "truth-sw", label: "SoC: Siflower SF21" };
    }
    if (/IPQ806x|IPQ40xx/i.test(key)) {
      return { cls: "truth-sw", label: "Driver: ath10k / NFT" };
    }
    if (/Padavanonly/i.test(key)) {
      return { cls: "truth-hnat", label: "HW: MTK HNAT + WED" };
    }
    if (/MediaTek|Filogic|MT762|MT798/i.test(key)) {
      return { cls: "truth-sw", label: "Driver: mt76 / NFT" };
    }
    if (/Rockchip|x86/i.test(key)) {
      return { cls: "truth-sw", label: "SW: NFT Offload" };
    }
    return { cls: "truth-sw", label: "SW: OpenWrt NFT" };
  }

  function buildSmartPresets(target, lang) {
    const isEn = lang === "en";
    const isSmall = /mt7621|ipq40xx/i.test(String(target || ""));
    return [
      {
        id: "modem5g",
        label: isEn ? "5G Modem" : "Modem 5G",
        packages: [],
      },
      {
        id: "qos",
        label: isEn ? "Gaming / SQM" : "Giảm Ping / SQM",
        packages: isSmall ? ["luci-app-sqm"] : ["luci-app-sqm", "luci-app-iperf3-server"],
      },
      {
        id: "clean",
        label: isEn ? "Zero-Bloat" : "Siêu gọn nhẹ",
        packages: [],
      },
    ];
  }

  function auditSelection(opts) {
    const o = opts || {};
    const isEn = o.lang === "en";
    const warnings = [];
    const proxyCount = Number(o.proxyCount) || 0;
    const totalKb = Number(o.totalKb) || 0;
    const ibTag = String(o.ibTag || "");

    if (proxyCount > 1) {
      warnings.push({
        level: "warn",
        text: isEn
          ? `${proxyCount} proxy managers selected — pick 1 to avoid port/routing conflicts.`
          : `Đang chọn ${proxyCount} trình proxy — nên giữ 1 để tránh xung đột cổng/định tuyến.`,
      });
    }
    if (o.hasCriticalFlash && totalKb > 1200) {
      warnings.push({
        level: "warn",
        text: isEn
          ? `Estimated ~${Math.round(totalKb)} KB may exceed small router flash.`
          : `Ước tính ~${Math.round(totalKb)} KB — kiểm tra dung lượng trống trên router flash nhỏ.`,
      });
    }
    if (ibTag && PENDING_IB_TAGS.has(ibTag)) {
      warnings.push({
        level: "info",
        text: isEn
          ? `ImageBuilder ${ibTag} will auto-publish after its next CI build finishes.`
          : `ImageBuilder ${ibTag} đang chờ lượt build CI kế tiếp để xuất bản tự động.`,
      });
    }
    return warnings;
  }

  function findInstantHit(query, devices) {
    const norm = normalizeVi(query);
    if (!norm || !Array.isArray(devices)) return null;
    for (const d of devices) {
      const id = normalizeVi(d.id || d.pid || "");
      const name = normalizeVi(d.name || "");
      if (id === norm || name === norm) return d;
    }
    return null;
  }

  global.DDAdvisor = {
    PENDING_IB_TAGS,
    normalizeVi,
    parseIntent,
    renderIntentChips,
    getTruthBadge,
    buildSmartPresets,
    auditSelection,
    findInstantHit,
  };
})(typeof window !== "undefined" ? window : globalThis);
