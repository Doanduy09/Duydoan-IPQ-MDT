"use strict";
const ui = id => document.getElementById(id);
const note = text => el("small", { text });
let invalidPackages = [];
let limits = {};
const indexUrl = "https://raw.githubusercontent.com/Doanduy09/Duydoan-LuCI-Catalog/main/catalog/custom-roms-index.json";

function distance(a,b) {
  const row = Array.from({ length:b.length+1 }, (_,i) => i);
  for (const ch of a) {
    let prev = row[0]++;
    for (let i=1; i<=b.length; i++) {
      const next = row[i];
      row[i] = Math.min(next+1,row[i-1]+1,prev+Number(ch!==b[i-1]));
      prev = next;
    }
  }
  return row[b.length];
}

function setPackages(tokens) {
  const names = state.catalog.packages.map(p=>p.name);
  const allowed = new Set(names);
  state.selected = new Set(tokens.filter(t=>allowed.has(t)));
  invalidPackages = [...new Set(tokens.filter(t=>!allowed.has(t)))];
  const error = ui("package-error");
  error.classList.toggle("hidden", !invalidPackages.length);
  ui("manual-pkgs").setAttribute("aria-invalid",String(Boolean(invalidPackages.length)));
  error.replaceChildren();
  if (invalidPackages.length) {
    error.append(note("Gói không có trong danh mục. Hãy sửa hoặc xóa trước khi build."));
    for (const token of invalidPackages.slice(0,5)) {
      const near = token.length < 80 && names.map(n=>[n,distance(n,token)])
        .sort((a,b)=>a[1]-b[1])[0];
      error.append(el("code",{text:token + (near && near[1]<=3 ? " → "+near[0]+"?" : "")+" "}));
    }
  }
  syncManualTextarea();
  renderPkgRows();
  renderSummary();
}

function checkSelection(totalKb) {
  const warnings = ui("compatibility");
  warnings.replaceChildren();
  const { doanduyModules } = readModemSelection();
  const hasMwan = doanduyModules === "all" || doanduyModules.split(",").includes("mwan");
  if (state.selected.has("luci-app-sqm") || state.selected.has("luci-app-eqos")) {
    warnings.append(note("SQM / EQoS chạy hàng đợi phần mềm (CAKE/HTB), có thể làm giảm hoặc tắt tăng tốc phần cứng PPE / HNAT+WED / NSS / Airoha NPU / MT7987 HNAT / IPQ50xx NSS."));
  }
  if (state.selected.has("luci-app-dawn") || state.selected.has("luci-app-usteer")) {
    warnings.append(note("DoanDuy Auto-Mesh Đa Chip (802.11k/v + L2 Roaming) đã tích hợp sẵn — không nên cài thêm DAWN / uSteer để tránh xung đột chuyển vùng."));
  }
  if (hasMwan && state.selected.has("luci-app-mwan3")) {
    warnings.append(note("DoanDuy Gộp Băng Thông 2–14 WAN đang bật — cài thêm MWAN3 sẽ xung đột fwmark và bảng định tuyến."));
  }
  for (const [group,apps] of Object.entries({
    DNS:["smartdns","adguardhome","mosdns"], SMB:["samba4","ksmbd"],
    Adblock:["adblock","adblock-fast","adguardhome"]
  })) {
    const selected = apps.filter(name=>state.selected.has("luci-app-"+name));
    if (selected.length>1) warnings.append(note("Kiểm tra dịch vụ trùng chức năng hoặc cổng."), el("code",{text:group+" · "+selected.join(" + ")}));
  }
  const size = currentRoms().find(x=>!x.g.passwall)?.b.f?.find(f=>f[1]==="sysupgrade")?.[2];
  const max = state.ibTag?.startsWith("ib-Duydoan-Master-") && limits[state.profile];
  const meter = ui("meter-fill");
  meter.parentElement.hidden = !(max && size);
  const estimate = ui("estimate");
  estimate.replaceChildren();
  if (!state.profile) return;
  if (!size) return estimate.append(note("Thiếu ROM Thuần cùng nhánh để ước tính."));
  const kb = Math.ceil(size/1024)+totalKb;
  estimate.append(note("ROM Thuần + gói, chưa tính phụ thuộc và thay đổi khi nén."),el("code",{text:"≈ "+fmtSize(kb)}));
  if (!max) return estimate.append(note("Chưa rõ giới hạn phân vùng."));
  const pct = Math.ceil(100*kb/max);
  meter.style.width = Math.min(100,pct)+"%";
  estimate.append(el("code",{text:" / IMAGE_SIZE "+fmtSize(max)+" · "+pct+"%"}));
  if (pct>=90) warnings.append(note("Gần hoặc vượt giới hạn ảnh ROM. Hãy giảm số gói."));
}

function compareImages() {
  const variants = state.devices.find(d=>d.pid===state.profile)?.branches.flatMap(b=>b.roms) || [];
  const grid = ui("compare-grid");
  grid.replaceChildren();
  ui("compare").classList.toggle("hidden",variants.length<2);
  if (variants.length<2) return;
  for (const side of [0,1]) {
    const select = el("select",{"aria-label":"ROM "+(side+1)});
    variants.forEach(({g},i)=>select.add(new Option((g.short_label || g.branch)+" · "+(g.passwall?"PassWall 2":"No-PassWall"),i)));
    select.selectedIndex = side;
    const details = el("div",{});
    select.onchange = () => {
      const {g,b} = variants[select.selectedIndex];
      details.replaceChildren(note([g.build_date,g.kernel && "Linux "+g.kernel,g.accel].filter(Boolean).join(" · ")));
      for (const [name,type,size,sha] of b.f || []) {
        details.append(el("a",{href:g.dl_base+name,text:type+" · "+fmtBytesMb(size),title:name}),
          el("code",{text:"SHA-256 "+(sha || "—")}));
        if (/^[a-f0-9]{64}$/i.test(sha) && g.hardware_verified_sha256 === sha && g.hardware_report?.startsWith("https://github.com/Doanduy09/"))
          details.append(el("a",{href:g.hardware_report,text:"Hardware Verified ↗"}));
      }
      details.append(releaseStatus(g));
    };
    select.onchange();
    grid.append(el("section",{},[select,details]));
  }
}

function readDoanduyModules() {
  const mode = ui("modem-manager")?.value || "doanduy";
  const allBoxes = Array.from(document.querySelectorAll('#doanduy-modules-row input[type="checkbox"][data-ddmod]'))
    .filter(cb => cb.dataset.ddmod !== "mesh");
  const checked = allBoxes.filter(cb => !cb.disabled && cb.checked).map(cb => cb.dataset.ddmod);
  const maxAllowed = allBoxes.filter(cb => !cb.disabled).map(cb => cb.dataset.ddmod);
  if (mode === "doanduy" && checked.length === maxAllowed.length) return "all";
  if (mode === "proto" && checked.length === maxAllowed.length) return "all";
  if (mode === "none" && checked.length === maxAllowed.length) return "all";
  return checked.length ? ["mesh", ...checked].join(",") : "mesh";
}

function syncDoanduyModuleLocks() {
  const mode = ui("modem-manager")?.value || "doanduy";
  document.querySelectorAll('#doanduy-modules-row input[type="checkbox"][data-ddmod]').forEach(cb => {
    const k = cb.dataset.ddmod;
    const pill = cb.closest(".chk-pill");
    if (k === "mesh") {
      cb.checked = true;
      cb.disabled = true;
      if (pill) pill.classList.add("checked", "is-locked");
      return;
    }
    const lockedByMode = (mode === "proto" && k === "dialer") || (mode === "none" && ["dialer", "sms", "rf"].includes(k));
    if (lockedByMode) {
      cb.checked = false;
      cb.disabled = true;
      if (pill) { pill.classList.remove("checked"); pill.classList.add("is-disabled"); }
    } else {
      if (cb.disabled) cb.checked = true;
      cb.disabled = false;
      if (pill) { pill.classList.remove("is-disabled"); pill.classList.toggle("checked", cb.checked); }
    }
  });
}

function readModemSelection() {
  const modemMode = ui("modem-manager")?.value || "doanduy";
  const doanduyModules = readDoanduyModules();
  if (modemMode !== "proto") return { modemMode, modemProtos: [], badModem: false, doanduyModules };
  const protos = Array.from(document.querySelectorAll('#modem-protos-row input[type="checkbox"][data-proto]'))
    .filter(cb => cb.checked)
    .map(cb => cb.dataset.proto)
    .sort();
  return { modemMode, modemProtos: protos, badModem: protos.length === 0, doanduyModules };
}

function applyDoanduyPreset(p, forceDoanduyManager = false) {
  const mm = ui("modem-manager");
  if (mm && (forceDoanduyManager || (p === "nodialer" && mm.value === "none")) && mm.value !== "doanduy") {
    mm.value = "doanduy";
    const box = ui("modem-protos-box");
    if (box) box.classList.add("hidden");
    syncDoanduyModuleLocks();
  }
  const want = p === "all" ? null
    : p === "mesh" ? new Set()
    : p === "nodialer" ? new Set(["mwan", "sms", "rf", "adshield", "smarthome", "sentinel"])
    : new Set(["mwan", "adshield"]);
  document.querySelectorAll('#doanduy-modules-row input[type="checkbox"][data-ddmod]').forEach(cb => {
    if (cb.disabled || cb.dataset.ddmod === "mesh") return;
    cb.checked = want === null ? true : want.has(cb.dataset.ddmod);
    const pill = cb.closest(".chk-pill");
    if (pill) pill.classList.toggle("checked", cb.checked);
  });
  renderSource();
  if (typeof renderSummary === "function") renderSummary();
}
window.applyDoanduyPreset = applyDoanduyPreset;

function applyModemState(modemMode, modemProtos, doanduyModules) {
  const mm = ui("modem-manager");
  const validMode = ["doanduy", "proto", "none"].includes(modemMode) ? modemMode : "doanduy";
  if (mm) mm.value = validMode;
  const box = ui("modem-protos-box");
  if (box) box.classList.toggle("hidden", validMode !== "proto");
  if (Array.isArray(modemProtos) && modemProtos.length) {
    const pSet = new Set(modemProtos.map(x => String(x).trim().toLowerCase()).filter(Boolean));
    document.querySelectorAll('#modem-protos-row input[type="checkbox"][data-proto]').forEach(cb => {
      cb.checked = pSet.has(cb.dataset.proto);
    });
  }
  syncDoanduyModuleLocks();
  if (doanduyModules !== undefined && doanduyModules !== null && doanduyModules !== "") {
    const raw = Array.isArray(doanduyModules)
      ? doanduyModules.map(x => String(x).trim().toLowerCase()).filter(Boolean)
      : String(doanduyModules).trim().toLowerCase().split(/[,\s]+/).filter(Boolean);
    const isAll = !raw.length || raw.includes("all");
    const isMeshOnly = raw.includes("mesh") && raw.every(x => x === "mesh" || x === "none");
    const want = isAll ? null : isMeshOnly ? new Set() : new Set(raw);
    document.querySelectorAll('#doanduy-modules-row input[type="checkbox"][data-ddmod]').forEach(cb => {
      if (cb.disabled || cb.dataset.ddmod === "mesh") return;
      cb.checked = want === null ? true : want.has(cb.dataset.ddmod);
      const pill = cb.closest(".chk-pill");
      if (pill) pill.classList.toggle("checked", cb.checked);
    });
  }
  const { badModem } = readModemSelection();
  const err = ui("modem-protos-error");
  if (err) err.classList.toggle("hidden", !badModem);
  renderSource();
  if (typeof renderSummary === "function") renderSummary();
}
window.applyModemState = applyModemState;

function getOffloadHint(target, ibTag) {
  const tag = String(ibTag || "");
  if (target === "airoha/en7523" || /airoha/i.test(tag)) return "Airoha EN7523: NPU offload phần cứng.";
  if (/MT7987/i.test(tag)) return "MediaTek MT7987: HNAT offload phần cứng.";
  if (target === "qualcommax/ipq50xx" && /FullNSS/i.test(tag)) return "IPQ50xx Full-NSS: NSS offload phần cứng.";
  return "";
}

function initTools() {
  for (const id of ["modem-manager","source-toggle","source-passwall","source-mode"]) {
    ui(id).onchange = () => {
      if (id === "modem-manager") {
        const box = ui("modem-protos-box");
        if (box) box.classList.toggle("hidden", ui("modem-manager").value !== "proto");
        syncDoanduyModuleLocks();
      }
      renderSource();
      if (typeof renderSummary === "function") renderSummary();
    };
  }
  const ddModRow = ui("doanduy-modules-row");
  if (ddModRow) {
    ddModRow.addEventListener("change", (e) => {
      const cb = e.target;
      if (cb && cb.matches && cb.matches('input[type="checkbox"][data-ddmod]')) {
        const pill = cb.closest(".chk-pill");
        if (pill) pill.classList.toggle("checked", cb.checked);
      }
      renderSource();
      if (typeof renderSummary === "function") renderSummary();
    });
  }
  const ddPresets = ui("ddmod-presets");
  if (ddPresets) {
    ddPresets.addEventListener("click", (e) => {
      const btn = e.target.closest(".preset-btn");
      if (!btn || !btn.dataset.ddpreset) return;
      applyDoanduyPreset(btn.dataset.ddpreset, false);
    });
  }
  syncDoanduyModuleLocks();
  const protosRow = ui("modem-protos-row");
  if (protosRow) {
    protosRow.addEventListener("change", () => {
      const { badModem } = readModemSelection();
      const err = ui("modem-protos-error");
      if (err) err.classList.toggle("hidden", !badModem);
      renderSource();
      if (typeof renderSummary === "function") renderSummary();
    });
  }
  const allBtn = ui("modem-protos-all");
  if (allBtn) {
    allBtn.onclick = () => {
      document.querySelectorAll('#modem-protos-row input[type="checkbox"][data-proto]').forEach(cb => { cb.checked = true; });
      const err = ui("modem-protos-error");
      if (err) err.classList.add("hidden");
      renderSource();
      if (typeof renderSummary === "function") renderSummary();
    };
  }
  ui("source-copy").onclick = () => copyFrom("source-command", "source-status", "Đã sao chép lệnh.");
  renderSource();
  fetch("image-limits.json").then(r=>r.json()).then(data=>{
    limits=data.masterKiB || {};
    if (state.catalog) renderSummary();
  }).catch(()=>{});
  ui("refresh-index").onclick = ()=>loadDirectReleases();
  for (const action of ["save","load","delete"]) {
    ui(action+"-kit").onclick = ()=>{
      const key="kit:"+state.profile+":"+state.ibTag;
      const result=ui("kit-result");
      if (!state.profile || !state.ibTag) return result.textContent="Chọn router để bắt đầu";
      try {
        if (action==="save") {
          const { modemMode, modemProtos, badModem, doanduyModules } = readModemSelection();
          const allowEmpty = typeof isEmptyBuildAllowed === "function" && isEmptyBuildAllowed(modemMode, doanduyModules);
          if (badModem || invalidPackages.length || (!state.selected.size && !allowEmpty)) return result.textContent="Hãy chọn gói hợp lệ.";
          localStorage.setItem(key, JSON.stringify({
            packages: [...state.selected],
            modemMode,
            modemProtos,
            doanduyModules,
          }));
          result.textContent="Đã lưu trên trình duyệt này.";
        } else if (action==="load") {
          const saved=JSON.parse(localStorage.getItem(key));
          if (Array.isArray(saved)) {
            setPackages(saved);
          } else if (saved && typeof saved === "object" && Array.isArray(saved.packages)) {
            applyModemState(saved.modemMode, saved.modemProtos, saved.doanduyModules);
            setPackages(saved.packages);
          } else {
            return result.textContent="Chưa có bộ gói cho nhánh này.";
          }
          result.textContent="Đã khôi phục bộ gói.";
        } else {
          localStorage.removeItem(key);
          result.textContent="Đã xóa bộ gói.";
        }
      } catch { result.textContent="Không truy cập được bộ nhớ trình duyệt."; }
    };
  }
  ui("owner-issue").onclick = ()=>{
    const {badIp,badHost,net}=readNetwork();
    if (sourceBuild() || !ui("request").href || badIp || badHost || invalidPackages.length || buildController) return;
    const url=new URL(ui("request").href);
    if (Object.keys(net).length) {
      if (!confirm(document.documentElement.lang==="en"?"Publish the current LAN IP or hostname in a public GitHub Issue?":"Công khai IP LAN hoặc hostname hiện tại trong Issue GitHub?")) return;
      url.searchParams.set("body",url.searchParams.get("body")+"\nCustom-Net: "+JSON.stringify(net));
    }
    window.open(url.href,"_blank","noopener,noreferrer");
  };
}


function releaseStatus(g) {
  const button = el("button",{class:"preset-btn",text:"Kiểm tra nhãn phát hành"});
  button.onclick = async () => {
    button.disabled = true;
    try {
      const url = "https://api.github.com/repos/Doanduy09/Duydoan-IPQ-MDT/releases/tags/"+encodeURIComponent(g.tag);
      const r = await fetch(url,{signal:AbortSignal.timeout(8000)});
      const data = await r.json();
      if (!r.ok || !g.tag || data.tag_name !== g.tag || data.draft) throw Error();
      const label = data.prerelease ? "Experimental" : /^\[Stable\]/i.test(data.name) ? "Stable" : "Chưa xác nhận độ ổn định";
      button.replaceWith(el("a",{href:g.release_url,text:label}));
    } catch {
      button.textContent="Chưa xác nhận được";
      button.disabled=false;
    }
  };
  return button;
}

function sourceBuild() {
  return Boolean(ui("source-toggle")?.checked);
}

function renderSource() {
  const { modemMode: manager, modemProtos, badModem, doanduyModules } = readModemSelection();
  const box = ui("modem-protos-box");
  if (box) box.classList.toggle("hidden", manager !== "proto");
  const err = ui("modem-protos-error");
  if (err) err.classList.toggle("hidden", !badModem);
  const enabled = sourceBuild();
  ui("source-choice").classList.remove("hidden");
  ui("source-panel").classList.toggle("hidden", !enabled);
  ui("quick-panel").classList.toggle("hidden", enabled);
  ui("quick-build").classList.toggle("hidden", enabled);
  ui("source-status").textContent = "";
  ui("source-command").textContent = "";
  ui("source-copy").disabled = true;
  if (!enabled) return;
  const warn = ui("suite-warning");
  warn.classList.toggle("hidden", manager === "doanduy");
  if (manager === "proto") {
    warn.textContent = "v3 Mesh-first: giữ Auto-Mesh + OTA và các kịch bản đã chọn (không gồm dialer); gỡ trình quay số DoanDuy và chỉ cài các giao thức WWAN + kmod đã chọn.";
  } else if (manager === "none") {
    warn.textContent = "v3 Mesh-first: giữ Auto-Mesh + OTA và các kịch bản không dùng WWAN; gỡ sạch 100% trình quay số, luci-proto-*, doanduy-modem-common và WWAN kmod (giữ nguyên driver Ethernet/USB-LAN).";
  }
  const offloadHint = getOffloadHint(state.target, state.ibTag);
  const targets = {
    "qualcommax/ipq807x":"ipq807x", "qualcommax/ipq60xx":"ipq60xx",
    "qualcommbe/ipq53xx":"ipq53xx", "qualcommbe/ipq95xx":"ipq95xx",
    "rockchip/armv8":"armv8", "mediatek/mt7622":"mt7622", "qualcommax/ipq50xx":"ipq50xx",
    "ipq40xx/generic":"ipq40xx", "ramips/mt7621":"mt7621", "x86/64":"x86",
    "airoha/en7523":"en7523", "zte/zx279133":"zx279133", "zte/zx279132":"zx279132",
  };
  const target = state.target === "mediatek/filogic" ?
    (state.ibTag.includes("MT7981") ? "mt7981" : state.ibTag.includes("MT7986") ? "mt7986" : state.ibTag.includes("MT7987") ? "mt7987" : "filogic") :
    targets[state.target];
  const master = ["filogic","mt7622","ipq50xx","ipq40xx","mt7621","x86"].includes(target);
  ui("source-pw").classList.toggle("hidden", !master);
  if (!target || !/^[A-Za-z0-9][A-Za-z0-9_.+-]{0,99}$/.test(state.profile)) {
    ui("source-status").textContent = offloadHint || "Chọn router để bắt đầu";
    return;
  }
  if (badModem) {
    ui("source-status").textContent = "Hãy chọn ít nhất 1 giao thức WWAN.";
    return;
  }
  if (offloadHint) ui("source-status").textContent = offloadHint;
  const extraPkgs = [...state.selected].sort();
  const options = {target, profile:state.profile, manager,
    ...(manager === "proto" ? {protos:modemProtos.join(",")} : {}),
    ...(doanduyModules && doanduyModules !== "all" ? {modules:doanduyModules} : {}),
    ...(extraPkgs.length ? {packages:extraPkgs.join(",")} : {}),
    passwall:master && ui("source-passwall").checked, mode:ui("source-mode").value};
  ui("source-command").textContent = "gh workflow run modem-source.yml -R Doanduy09/Duydoan-IPQ-MDT --ref master " +
    Object.entries(options).map(([name,value])=>"-f "+name+"="+value).join(" ");
  ui("source-copy").disabled = false;
}
