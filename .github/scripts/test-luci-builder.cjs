// Run with Node, playwright-core and Chrome: node .github/scripts/test-luci-builder.cjs
// All browser requests stay local. No build or download is sent.
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium } = require("playwright-core");

const root = path.resolve(__dirname, "../assets/portal");
const base = "https://portal.test/luci-builder/";
const stock = "xiaomi_mi-router-ax3000t";
const master = "ib-Duydoan-Master-MediaTek-Filogic-All";
const groups = [
  "Duydoan-6.12-Filogic-MT7981-HNAT-WED",
  "Duydoan-6.12-Filogic-MT7981-HNAT-WED-Passwall",
  "Duydoan-Master-MediaTek-Filogic-All",
  "Duydoan-WiFi7-QualcommBE-IPQ95xx",
  "Duydoan-6.12-FullNSS-IPQ807x", "Duydoan-6.12-FullNSS-IPQ60xx",
].map((key, i) => ({
  key, passwall: i === 1, kernel: i < 2 ? "6.12" : "6.18",
  short_label: i < 2 ? "25.12" : "K6.18", dl_base: "https://portal.test/rom/" + i + "/",
}));
const devices = [stock, stock + "-ubootmod", "xiaomi_be7000", "asus_rt-ax59u",
  "asus_rt-ax59u-ubi", "xiaomi_mi-router-3g", "xiaomi_mi-router-3g-v2"].map((pid, i) => ({
  pid, name: pid, builds: (i === 2 ? [3] : [0, 1, 2]).map(g => ({
    g, f: [[pid + "-sysupgrade.bin", "sysupgrade", 1024]],
  })),
}));
for (const [pid,g] of [["xiaomi_ax3600",4],["jdcloud_re-cs-02",5]]) {
  devices.push({pid,name:pid,builds:[{g,f:[[pid+".bin","sysupgrade",1024]]}]});
}
const assets = [1, 4, 6].map(i => {
  const name = "doanduy-custom-" + devices[i].pid + "-sqm-sysupgrade.bin";
  return { name, size: 1024, browser_download_url:
    "https://github.com/Doanduy09/Duydoan-LuCI-Catalog/releases/download/custom-roms/" + name };
});

async function check(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 850 }, serviceWorkers: "block" });
  const posts = [], errors = [];
  page.setDefaultTimeout(5000);
  page.on("pageerror", err => errors.push(err.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.route("**/*", route => {
    const req = route.request();
    const url = new URL(req.url());
    if (req.method() === "POST") {
      posts.push(req.postDataJSON());
      return route.fulfill({ json: { ok: true, run_id: 123, run_url: "https://github.com/example/runs/123" } });
    }
    if (url.pathname === "/data/devices.json") return route.fulfill({ json: { devices, groups } });
    if (url.pathname === "/data/custom-roms-index.json") return route.fulfill({ json: { assets } });
    if (url.origin !== "https://portal.test") return route.fulfill({ json: { ok: true } });
    const file = url.pathname === "/luci-builder/" ? "/luci-builder/index.html" : url.pathname;
    return route.fulfill({ path: path.join(root, file) });
  });
  const id = name => page.locator("#" + name);
  const select = pid => id("device-select").selectOption(pid);
  const pill = page.locator("#row-proxy .is-link");
  const history = page.locator("#direct-downloads .dl-row");
  const ready = () => page.waitForFunction(() => document.querySelector("#device-select").options.length > 1);
  await page.goto(base);
  await ready();
  assert.equal(await pill.count(), 0);
  await select("xiaomi_be7000");
  assert.equal(await pill.count(), 0);
  assert.ok(await id("ib-select").isDisabled());
  for (const i of [0, 3, 5]) {
    await select(devices[i].pid);
    assert.equal(await history.count(), 0);
    await select(devices[i + 1].pid);
    assert.equal(await history.count(), 1);
  }
  await select(stock);
  assert.equal(await pill.count(), 1);
  await id("manual-pkgs").fill("luci-app-sqm");
  await page.locator("#defaults-details summary").click();
  const build = id("direct-build");
  for (const bad of ["999.1.1.1", "192.168.1", "abc", "10.01.1.1"]) {
    await id("lan-ip").fill(bad);
    assert.ok(await id("network-error").isVisible());
    assert.ok(await build.isDisabled());
    assert.equal(await id("command").textContent(), "");
    assert.equal(await id("uci-preview").textContent(), "");
    await build.dispatchEvent("click");
  }
  for (const ip of ["0.0.0.0", "0.2.3.4", "127.0.0.1", "224.0.0.1", "240.0.0.1", "255.255.255.255"]) {
    await id("lan-ip").fill(ip);
    assert.match(await id("network-error").innerText(), /dải đặc biệt/);
    assert.ok(await build.isDisabled());
    assert.equal(await id("command").textContent(), "");
    assert.equal(await id("uci-preview").textContent(), "");
  }
  await page.locator(".portal-language [lang=en]").click();
  assert.match(await id("network-error").innerText(), /special-use range/);
  await page.locator(".portal-language [lang=vi]").click();
  for (const ip of ["10.0.1.0", "10.0.0.255"]) {
    await id("lan-ip").fill(ip);
    assert.ok(await build.isEnabled());
  }
  await id("lan-ip").fill("192.168.10.1");
  await id("hostname").fill("invalid name");
  assert.ok(await build.isDisabled());
  await id("hostname").fill("Duy-Test");
  assert.equal(posts.length, 0);
  await id("ib-select").selectOption(master);
  assert.equal(new URL(page.url()).searchParams.get("ib_tag"), master);
  assert.equal(await pill.count(), 0);
  assert.equal(await page.locator("#default-roms a").count(), 1);
  assert.match(await page.locator("#default-roms a").getAttribute("href"), /rom\/2\//);
  assert.ok((await id("command").textContent()).includes(master));
  assert.match(await id("uci-preview").textContent(), /192\.168\.10\.1/);
  assert.equal(await id("modem-manager").inputValue(), "doanduy");
  await id("modem-manager").selectOption("qmodem");
  assert.ok(await build.isHidden());
  assert.ok(await page.locator("#qm-driver option[value=nss]").isDisabled());
  await build.dispatchEvent("click");
  assert.equal(posts.length, 0);
  assert.match(await id("source-command").textContent(), /target=filogic .*manager=qmodem .*mode=defconfig_only/);
  await id("source-passwall").check();
  await id("source-mode").selectOption("build");
  assert.match(await id("source-command").textContent(), /passwall=true -f mode=build/);
  assert.doesNotMatch(await id("source-command").textContent(), /192\.168|Duy-Test|sqm/);
  await page.locator(".portal-language [lang=en]").click();
  assert.match(await id("suite-warning").innerText(), /Excludes/);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.locator(".portal-language [lang=vi]").click();
  await id("modem-manager").selectOption("none");
  assert.match(await id("source-command").textContent(), /manager=none/);
  assert.ok(await id("qm-driver").isHidden());
  await id("modem-manager").selectOption("doanduy");
  assert.ok(await build.isVisible());
  await id("save-kit").click();
  await id("manual-pkgs").fill("luci-app-sqm luci-app-sqmm");
  assert.ok(await build.isDisabled());
  assert.match(await id("package-error").innerText(), /→ luci-app-sqm/);
  assert.equal(await id("command").textContent(),"");
  await id("load-kit").click();
  assert.equal(await id("manual-pkgs").inputValue(),"luci-app-sqm");
  assert.equal(await page.locator("#compare-grid select").count(),2);
  await page.evaluate(()=>{window.confirm=()=>true;window.open=url=>{window.draft=url;};});
  await id("owner-issue").dispatchEvent("click");
  const body = new URL(await page.evaluate(()=>window.draft)).searchParams.get("body");
  assert.deepEqual(JSON.parse(body.split("Custom-Net: ")[1]), {lan_ip:"192.168.10.1",hostname:"Duy-Test"});
  assert.deepEqual(await page.evaluate(async pid=>{
    const match = await firmwareMatcher(pid,["luci-app-sqm"],()=>"123");
    return ["-run124","-run123",""].map(run=>{
      const name="doanduy-custom-"+pid+"-sqm"+run+"-sysupgrade.bin";
      return match({name,size:100,browser_download_url:"https://github.com/Doanduy09/Duydoan-LuCI-Catalog/releases/download/custom-roms/"+name});
    });
  },stock),[false,true,false]);
  await build.click();
  await id("hostname").fill("Changed");
  assert.match(await id("sent-config").textContent(),/Duy-Test/);
  await page.locator("#live-result a").waitFor();
  assert.deepEqual(posts, [{ profile: stock, target: "mediatek/filogic", ib_tag: master,
    packages: ["luci-app-sqm"], lan_ip: "192.168.10.1", hostname: "Duy-Test" }]);
  await page.locator(".portal-language [lang=en]").click();
  assert.ok(await build.isDisabled());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await id("ib-select").selectOption({ index: 0 });
  assert.match(await id("live-result").innerText(), /Tracking stopped/);
  assert.match(await page.locator("#live-result a").getAttribute("href"), /runs\/123/);
  assert.equal(await pill.count(), 1);
  await page.goto(base + "?profile=" + stock + "&ib_tag=" + master);
  await ready();
  assert.equal(await id("ib-select").inputValue(), master);
  await select("xiaomi_ax3600");
  await id("modem-manager").selectOption("qmodem");
  await id("qm-driver").selectOption("nss");
  assert.match(await id("source-command").textContent(), /target=ipq807x .*driver=nss/);
  await select("jdcloud_re-cs-02");
  assert.match(await id("source-command").textContent(), /target=ipq60xx .*driver=auto/);
  assert.match(await id("resolved-driver").textContent(), /Vendor USB/);
  assert.ok(await page.locator("#qm-driver option[value=nss]").isDisabled());
  await id("device-search").fill("no-match");
  assert.equal(await id("source-command").textContent(),"");
  assert.equal(await id("device-select").inputValue(), "");
  assert.ok(await id("ib-select").isHidden());
  assert.equal(posts.length, 1);
  assert.deepEqual(errors, []);
  await page.route("https://raw.githubusercontent.com/**",route=>route.fulfill({json:{
    schema:2,assets,evidence:{},updated_at:"2026-12-24T02:00:00Z"
  }}));
  await id("refresh-index").dispatchEvent("click");
  await page.waitForFunction(()=>document.querySelector("#index-status").textContent.includes("Catalog"));
  await page.goto(base+"status.html");
  await page.waitForSelector(".health-card[data-ok=true]");
  assert.equal(await page.locator(".health-card").count(),4);
  assert.equal(posts.length,1);
  assert.deepEqual(errors,[]);
  await page.close();
  console.log("PASS LuCI Builder", width);
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1440]) await check(browser, width);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
