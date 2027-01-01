"use strict";
const assert = require("assert");
const path = require("path");
require(path.join(__dirname, "../assets/portal/advisor.js"));
const adv = globalThis.DDAdvisor;
assert.ok(adv, "DDAdvisor exported");

assert.equal(adv.normalizeVi("Định tuyến Wi-Fi 7 Thuần"), "dinh tuyen wi-fi 7 thuan");

const i1 = adv.parseIntent("nr3053 nss passwall2 5g");
assert.equal(i1.family, "qualcomm-nss");
assert.equal(i1.passwall, "passwall");
assert.equal(i1.modem, true);
assert.deepEqual(i1.tokens, ["nr3053", "5g"]);

const i2 = adv.parseIntent("en7523 hnat k612 thuan");
assert.equal(i2.family, "filogic-wed");
assert.equal(i2.kernel, "6.12");
assert.equal(i2.passwall, "clean");
assert.ok(i2.tokens.includes("en7523"));

assert.equal(adv.getTruthBadge({ key: "Duydoan-6.12-FullNSS-IPQ60xx" }, "vi").cls, "truth-nss");
assert.equal(adv.getTruthBadge({ key: "Duydoan-6.12-Filogic-MT7986-HNAT-WED" }, "vi").cls, "truth-hnat");
assert.equal(adv.getTruthBadge({ key: "Duydoan-Master-Airoha-EN7523" }, "vi").cls, "truth-ppe");
assert.equal(adv.getTruthBadge({ key: "Duydoan-Master-Rockchip-ARMv8-All" }, "vi").cls, "truth-sw");
assert.equal(adv.getTruthBadge({ key: "Duydoan-Master-MediaTek-Filogic-All", accel: "PPE" }, "vi").label, "HW: MediaTek PPE");
assert.equal(adv.getTruthBadge({ key: "Custom-Board", accel: "PPE" }, "vi").label, "HW: PPE Offload");

const w1 = adv.auditSelection({ proxyCount: 2, totalKb: 500, lang: "vi" });
assert.equal(w1[0].level, "warn");
const w2 = adv.auditSelection({ proxyCount: 0, totalKb: 100, ibTag: "ib-Duydoan-6.12-Filogic-MT7987-HNAT", lang: "en" });
assert.equal(w2[0].level, "info");
const w3 = adv.auditSelection({ proxyCount: 1, totalKb: 1500, hasCriticalFlash: true, lang: "vi" });
assert.equal(w3[0].level, "warn");
assert.equal(adv.auditSelection({ proxyCount: 1, totalKb: 200, lang: "vi" }).length, 0);

const hit = adv.findInstantHit("NR3053", [{ id: "viettel_nr3053", name: "NR3053" }]);
assert.equal(hit.id, "viettel_nr3053");

const sp = adv.buildSmartPresets("mediatek/filogic", "vi");
const sp5g = sp.find((x) => x.id === "modem5g");
const spQos = sp.find((x) => x.id === "qos");
const spClean = sp.find((x) => x.id === "clean");
assert.deepEqual(sp5g.packages, []);
assert.deepEqual(spClean.packages, []);
assert.ok(spQos.packages.includes("luci-app-sqm"));
assert.ok(!spQos.packages.includes("luci-app-nlbwmon"));

console.log("[PASS] advisor.js unit tests (all assertions green)");
