"use strict";

const workflow = "https://github.com/Doanduy09/Duydoan-LuCI-Catalog/actions/workflows/jdc-imagebuilder.yml";
const statusText = document.getElementById("status");
const selection = document.getElementById("selection");
const command = document.getElementById("command");
const copy = document.getElementById("copy");
const copyStatus = document.getElementById("copy-status");
const runLink = document.getElementById("run-link");
const request = document.getElementById("request");
const statistics = document.getElementById("statistics");
const nlbwmon = document.getElementById("nlbwmon");
let baseRun = null;

function render() {
  const apps = [];
  if (statistics.checked) apps.push("statistics");
  if (nlbwmon.checked) apps.push("nlbwmon");
  selection.textContent = apps.length ? apps.map(app => "luci-app-" + app).join(" + ") : "Chọn ít nhất một ứng dụng.";
  const preset = apps.join("-");
  request.hidden = command.hidden = copy.hidden = !baseRun || apps.length === 0;
  if (request.hidden) {
    request.removeAttribute("href");
    command.textContent = "";
  } else {
    const issue = new URL("https://github.com/Doanduy09/Duydoan-LuCI-Catalog/issues/new");
    issue.searchParams.set("title", `JDC firmware ${preset} base ${baseRun}`);
    issue.searchParams.set("body", "Tạo ảnh thử JDCloud RE-CS-02 theo lựa chọn trên Firmware Finder.");
    request.href = issue.toString();
    command.textContent = `gh workflow run jdc-imagebuilder.yml --repo Doanduy09/Duydoan-LuCI-Catalog -f packages=${preset} -f base_run_id=${baseRun}`;
  }
  copyStatus.textContent = "";
}

statistics.addEventListener("change", render);
nlbwmon.addEventListener("change", render);
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(command.textContent);
    copyStatus.textContent = "Đã sao chép.";
  } catch {
    command.focus();
    copyStatus.textContent = "Sao chép trực tiếp lệnh phía trên.";
  }
});

async function loadStatus() {
  try {
    const response = await fetch("status.json", {cache: "no-cache"});
    if (!response.ok) throw new Error("Không đọc được trạng thái.");
    const state = await response.json();
    if (state.profile !== "jdcloud_re-cs-02") throw new Error("Sai profile.");
    if (/^[0-9]{1,20}$/.test(state.latest_run_id)) {
      runLink.href = workflow.replace("workflows/jdc-imagebuilder.yml", "runs/" + state.latest_run_id);
    }
    if (state.state === "verified" && /^[0-9]{1,20}$/.test(state.base_run_id)) {
      baseRun = state.base_run_id;
      statusText.textContent = "Bản nền đã qua kiểm tra đóng gói. Chủ kho có thể chạy workflow với gói đã chọn.";
    } else if (state.state === "failed") {
      statusText.textContent = "Lượt build chưa qua kiểm tra. Chưa có ảnh để tải.";
    } else {
      statusText.textContent = "Đang kiểm tra bản nền và ảnh sysupgrade. Chưa có ảnh để tải.";
    }
  } catch {
    statusText.textContent = "Chưa đọc được trạng thái build. Xem chi tiết trên GitHub.";
  }
  render();
}

render();
loadStatus();
