# Duydoan ImmortalWrt & Wi-Fi 7 Firmware Suite (`25.12` Kernel 6.12 Full-NSS / HNAT-WED • `SNAPSHOT` & `QualcommBE` Kernel 6.18)

Hệ thống biên dịch tự động Multi-Target cho router **Qualcomm Wi-Fi 7 IPQ95xx / IPQ53xx (Xiaomi BE7000/BE10000, GL.iNet Flint 3 GL-BE9300, JDCloud BE6500/ER2, Askey SBE1V1K, Linksys LN6001, 8devices Kiwi-DVK)**, **Qualcomm IPQ60xx / IPQ807x / IPQ40xx (P&W R619AC)**, **MediaTek Filogic (99 hồ sơ gồm 31 router Wi-Fi 7: MT7981 / MT7986 / MT7987 / MT7988)**, **Ramips MT7621**, **Rockchip ARMv8 (70 bo mạch)** và **x86-64**, tích hợp sẵn trình quay số 5G & Nhà Thông Minh `luci-app-doanduy-modem`, LuCI Argon Tiếng Việt, Wake-on-LAN, ttyd và nhận diện đồng nhất `DOANDUY` (`DOANDUY_2.4G` / `DOANDUY_5G` / `DOANDUY_6G`).

## Build thử trình quay số DoanDuy

Các build tự động dùng commit modem đã ghim trong `scripts/ci-prepare.sh`.
Để kiểm tra phiên bản modem mới trên một đích ROM, chạy workflow thủ công với
`modem_revision` là SHA đầy đủ từ kho modem và `release=false`. Kết quả xuất
trong GitHub Actions để thử trên thiết bị trước khi đổi commit mặc định.

Mỗi bộ ROM được kiểm tra theo target và phiên bản modem trong manifest. Bản
dành cho MT7986 trở lên theo ma trận có ASUS TUF-AX6000 phải chứa ảnh sysupgrade
của model này. Tệp `modem-source.json` ghi commit ROM, commit modem và phiên bản
gói đã dùng để build.

---

## 🗂️ Bảng Ánh Xạ 6 Nhánh Chiến Lược ↔ 9 Kịch Bản & Điều Phối Tự Động Hàng Đêm (ICT / GMT+7)

> **Kiến trúc Single Orchestrator (chống trùng lịch & vượt trần 20 job):** GitHub Actions [`.github/workflows/nightly-orchestrator.yml`](.github/workflows/nightly-orchestrator.yml) chạy tự động hằng đêm lúc **`00:11 ICT`** (`11 17 * * *` UTC) đóng gói tối đa **18/20 job song song** + **Trial-Before-Push** (chỉ đẩy cập nhật nhánh sau khi biên dịch thử thành công), kèm dự phòng tự động trên Debian VM (`/usr/local/bin/github_nightly_guard.sh`, `00:45 ICT` chỉ kích bù nếu GitHub cron lỡ nhịp), và [`Auto-Clean.yml`](.github/workflows/Auto-Clean.yml) dọn lúc **`04:05 ICT`** (`5 21 * * *` UTC) giữ bản mới nhất mỗi nhóm.

| STT | Thứ Tự Đêm (ICT) | Nguồn Điều Phối | Nhánh Nguồn | Nền Tảng & Kernel | Tăng Tốc Phần Cứng | Dòng Máy Build | PassWall | Kịch Bản GitHub Actions |
| :-: | :-: | :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **00:11 (Đợt 0)** | GitHub Orchestrator (`nightly-orchestrator.yml`) | `master`, `master-passwall`, `rockchip` | Sync Upstream | Đồng bộ `immortalwrt:master` (Trial-Before-Push bảo toàn config, DTS & Rockchip patches) | — | — | `Sync Upstream ImmortalWrt (master->SNAPSHOT)` |
| **2** | **Đợt 1** | GitHub Orchestrator | **`qualcommbe-wifi7`** | **OpenWrt / LEDE Wi-Fi 7** (`Kernel 6.18`, `opkg`) | **Qualcomm PPE + `ath12k` PPE Direct Switch** (`kmod-qcom-ppe`, `backports-7.2`) | **Qualcomm Wi-Fi 7 (8 máy):** `IPQ95xx` (`Xiaomi BE7000`, `BE10000`, `Askey SBE1V1K`, `Linksys LN6001`, `8devices Kiwi-DVK`) + `IPQ53xx` (`GL.iNet Flint 3 GL-BE9300`, `JDCloud BE6500`, `JDCloud ER2`) | ⚙️ `false` / `true` / `both` | `[qualcommbe-wifi7] Build Qualcomm Wi-Fi 7 IPQ95xx + IPQ53xx (Kernel 6.18 \| PPE + ath12k)` |
| **3** | **Đợt 1** | GitHub Orchestrator | **`master-passwall`** | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic (99 máy / 31 Wi-Fi 7)** + **MT7621** (`Mi 3G`, `3 Pro`) + **IPQ40xx** (`R619AC 128M`) + **x86-64** | ✅ `[Có PassWall 2]` (`sing-box`, `nftables`, `chinadns-ng`, `geoview`, `Tiếng Việt`) | `[master-passwall] Build Filogic + MT7621 + IPQ40xx (R619AC 128M) + x86-64 (K6.18) [Có PassWall]` |
| **4** | **Đợt 1** | GitHub Orchestrator | **`filogic-wed-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **`mt_wifi` + HNAT/WED** (`kmod-mediatek_hnat` + `warp`) | **MediaTek Filogic:** `MT7981` (`NR3053`, `32X6`, `sdmc_mt3053`...) + `MT7986` (`TUF-AX4200/AX6000`...) | ⚙️ `false` / `true` / `both` | `[filogic-wed-25.12] Build MediaTek MT7981 + MT7986 (Kernel 6.12 \| mt_wifi + HNAT/WED)` |
| **5** | **Đợt 1** | GitHub Orchestrator | **`rockchip`** | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | Mainline NFTables Flow Offload + BBR | **Rockchip ARMv8 (70 bo mạch):** `NanoPi R2S..R6S/R76S`, `R66S/R68S`, `T68M`, `OPi5+`, `Radxa 2A/2F/5A/5B/5C`... | ⚙️ `false` / `true` / `both` | `[rockchip] Build Rockchip ARMv8 (70 Boards: R2S..R6S, R66S/R68S, T68M, OPi5+, Radxa) (K6.18)` |
| **6** | **Đợt 1–2** | GitHub Orchestrator | **`master`** *(default)* | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic (99 máy, gồm 31 router Wi-Fi 7: BPi-R4 Pro, GL-BE10000/14000, ZenWiFi BT8, TP-Link BE450/7DR7299, Tenda BE12 Pro...)** + **MT7621** + **IPQ40xx** (`R619AC 128M/64M`) + **x86-64** | ❌ `[Không PassWall]` | `[master] Build Filogic + MT7621 + IPQ40xx (R619AC) + x86-64 (K6.18) [Không PassWall]` |
| **7** | **Đợt 2** | GitHub Orchestrator | **`qualcomm-nss-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **Full-NSS 12.5** (`NSS-LibWrt` + `sqm-scripts-nss`) | **Qualcomm IPQ:** `IPQ60xx` (`JDC AX6600`...) + `IPQ807x` (`ALL_PROFILES` + Flash Guard) | ⚙️ `false` / `true` / `both` | `[qualcomm-nss-25.12] Build Qualcomm IPQ60xx + IPQ807x (Kernel 6.12 \| Full-NSS 12.5)` |
| **8** | **04:05** | GitHub Cron (`Auto-Clean.yml`) | *(Hệ thống)* | Auto-Clean | Giữ 1 release/nhóm + bảo vệ artifact/run đang chạy & xóa cache quá hạn | — | — | `Auto-Clean & Release Purge` |
| **9** | **Khi cần** | Thủ công / Fallback | *(Tiện ích)* | Fallback Publisher | Tự động phát hành các artifact `release-fallback-*` chưa xuất bản | — | — | `[Utility] Publish Pending Fallback Releases` |

> **Lưu ý thiết bị Viettel, Xiaomi MT7621 & P&W R619AC (`ipq40xx`):**
> - **P&W R619AC (`qcom-ipq4019`)**: **`p2w_r619ac-128m`** có trên cả `master` (NoPassWall) và `master-passwall` (PassWall 2 Sing-Box) — **yêu cầu máy đã mod bảng phân vùng MIBIB 128MiB** (`qcom-ipq4019-r619ac-128m.dts`). Bản **`p2w_r619ac-64m`** chỉ build trên `master` (NoPassWall) để đảm bảo dung lượng overlay.
> - **Viettel SDMC NR3053** (`512MB RAM / 256MB NAND / 1W+3L`): `sdmc_mt3053` (U-Boot gốc `.bin`/`factory.ubi`) và `viettel_nr3053` (U-BootMod `.itb`) có trên `filogic-wed-25.12`, `master`, `master-passwall`.
> - **Viettel 32X6** (`256MB RAM / 128MB NAND / 1W+2L`): `viettel_32x6` (U-BootMod `.itb`) có trên `filogic-wed-25.12`, `master`, `master-passwall` — **TUYỆT ĐỐI KHÔNG flash chéo ảnh/FIP với NR3053**.
> - **Viettel vAP-120WD** (`MT7621AT`, `128MB RAM / 128MB NAND`): có trên `master` (`ramips-mt7621`, **Không PassWall** để tránh OOM trên RAM 128MB).
> - **Xiaomi Mi Router 3G** (`256MB RAM / 128MB NAND`) & **Xiaomi Mi Router 3 Pro** (`512MB RAM / 256MB NAND`): có trên cả `master` (`[Không PassWall]`) và `master-passwall` (`[Có PassWall 2]`).
> - **Ma trận phân loại thiết bị Viettel & Xiaomi MT7621 (nhóm build trực tiếp vs ONT/Mesh chạy Bridge Mode):** xem [`docs/VIETTEL_AND_XIAOMI_DEVICES.md`](docs/VIETTEL_AND_XIAOMI_DEVICES.md) và kho tra cứu chuyên sâu [`Doanduy09/viettel-router-hub`](https://github.com/Doanduy09/viettel-router-hub).

> **Lưu ý kỹ thuật:** Bộ driver Qualcomm NSS 12.5 hiện mới nhất trên thế giới là **Kernel 6.12 (`qualcomm-nss-25.12`)**, chưa có bản port cho Kernel 6.18. Trong khi đó MediaTek Filogic có đầy đủ **HNAT + WED** trên cả `filogic-wed-25.12` (`mt_wifi` đóng) lẫn `master` Kernel 6.18 (`mt76` + PPE HNAT mở, sẵn sàng cho Wi-Fi 7).

---

## 🧭 Chọn Nhanh Bản ROM Phù Hợp

- **Router Qualcomm Wi-Fi 7 IPQ95xx / IPQ53xx (Xiaomi BE7000/BE10000, GL.iNet Flint 3 GL-BE9300, JDCloud BE6500/ER2, Askey SBE1V1K, Linksys LN6001, 8devices Kiwi-DVK):**
  - Chọn nhánh **`qualcommbe-wifi7`** (Kernel 6.18 + **Qualcomm PPE Hardware Offload** + `ath12k` Wi-Fi 7 `backports-7.2`, hỗ trợ cả `Không PassWall` và `Có PassWall 2`).
- **Router Qualcomm IPQ60xx / IPQ807x (JDC AX6600, Swaiot S10-SKY, Xiaomi AX3600/AX6/AX9000...):**
  - Chọn nhánh **`qualcomm-nss-25.12`** (Kernel 6.12 + **Full-NSS 12.5**, nhẹ CPU, NAT/PPPoE tốc độ cao, hỗ trợ cả biến thể `Không PassWall` và `Có PassWall 2`). *(Hai nhánh `master` / `master-passwall` build ma trận Filogic + MT7621 + IPQ40xx R619AC + x86-64).*
- **Router MediaTek Filogic (ASUS TUF-AX4200/AX6000, Viettel NR3053, Cudy, Xiaomi AX3000T/AX6000...):**
  - Muốn **`mt_wifi` + HNAT/WED** (sóng Wi-Fi khỏe từ driver hãng MediaTek + HNAT/WED phần cứng) 👉 chọn **`filogic-wed-25.12`** (Kernel 6.12).
  - Muốn **`mt76` + PPE HNAT/WED / MT7988 / Wi-Fi 7 / Kernel 6.18** 👉 chọn **`master`** hoặc **`master-passwall`**.

## ⚠️ Quy Tắc Flash An Toàn
1. **Không tích *Keep settings*** khi chuyển giữa bản **Full-NSS** ↔ **Không NSS**, giữa **`mt_wifi`** ↔ **`mt76`**, hoặc giữa các thế hệ Kernel (`6.12` ↔ `6.18`).
2. Kiểm tra mã toàn vẹn **`sha256sums`** kèm trong Release trước khi nạp firmware.
3. Tên file chuẩn hóa sẵn theo cấu trúc: `Doanduy-<PhiênBản>-<PassWall|NoPassWall>-<target>-<model>-<sysupgrade|factory>.<bin|itb|ubi|img.gz>`.
