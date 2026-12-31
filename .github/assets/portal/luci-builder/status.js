"use strict";
const checks = [
  ["Firmware Finder", "../data/devices.json", d=>d.devices?.length],
  ["Catalog", "https://raw.githubusercontent.com/Doanduy09/Duydoan-LuCI-Catalog/main/catalog/custom-roms-index.json", d=>d.schema===2 && Array.isArray(d.assets)],
  ["Build relay · /stats", "https://debian.tail4005ab.ts.net:10000/stats", d=>d.ok],
  ["GitHub Actions", "https://api.github.com/repos/Doanduy09/Duydoan-LuCI-Catalog/actions/workflows/custom-imagebuilder.yml", d=>d.state==="active"]
];
const retry = document.getElementById("retry");
async function checkAll() {
  retry.disabled = true;
  const grid = document.getElementById("checks");
  grid.replaceChildren();
  await Promise.all(checks.map(async ([name,url,validate])=>{
    const card=document.createElement("div");
    const output=document.createElement("output");
    card.className="health-card";
    card.append(name,output);
    grid.append(card);
    output.textContent="Đang kiểm tra…";
    let ok=false;
    try {
      const r=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(8000)});
      ok=Boolean(r.ok && validate(await r.json()));
    } catch {}
    card.dataset.ok=String(ok);
    output.textContent=ok?"Kết nối được":"Chưa xác nhận được";
  }));
  retry.disabled=false;
}
retry.onclick=checkAll;
checkAll();
