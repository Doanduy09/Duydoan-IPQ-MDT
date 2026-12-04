# Duydoan ImmortalWrt Firmware Suite (`25.12` Kernel 6.12 Full-NSS / HNAT-WED • `SNAPSHOT` Kernel 6.18)

Hệ thống biên dịch tự động Multi-Target cho router **Qualcomm IPQ60xx / IPQ807x** và **MediaTek Filogic (MT7981 / MT7986 / MT7987 / MT7988)**, tích hợp sẵn trình quay số 5G & Nhà Thông Minh `luci-app-doanduy-modem`, LuCI Argon Tiếng Việt, nhận diện đồng nhất `DOANDUY` (`DOANDUY_2.4G` / `DOANDUY_5G` / `DOANDUY_6G`).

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

## 🗂️ Bảng Ánh Xạ 5 Nhánh Chiến Lược ↔ 7 Kịch Bản & Lịch Build Tự Động Hàng Đêm (ICT / GMT+7)

> **Lịch cron đặt trên nhánh mặc định `master`:** 2 tác vụ hệ thống (`00:07` Auto-Clean, `00:17` Sync) chạy trước 28 phút; 5 pipeline build chính giãn cách đều **40–45 phút** (`00:45`, `01:25`, `02:05`, `02:45`, `03:30`) để không bao giờ đụng trần 20 job đồng thời của GitHub Actions và hoàn tất sạch trước 05:30 sáng mỗi ngày:

| STT | Lịch Tự Động (ICT) | Cron (UTC) | Nhánh Nguồn | Nền Tảng & Kernel | Tăng Tốc Phần Cứng | Dòng Máy Build | PassWall | Kịch Bản GitHub Actions |
| :-: | :-: | :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **00:07** | `7 17 * * *` | *(Hệ thống)* | Auto-Clean | Giữ 1 release/nhóm & cache mới nhất, bảo vệ run đang chạy | — | — | `Auto-Clean & Release Purge` |
| **2** | **00:17** | `17 17 * * *` | `master`, `master-passwall`, `rockchip` | Sync Upstream | Đồng bộ `immortalwrt:master` (bảo toàn config & DTS DOANDUY) | — | — | `Sync Upstream ImmortalWrt (master->SNAPSHOT)` |
| **3** | **00:45** | `45 17 * * *` | **`master`** *(default)* | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic** (`NR3053`, `32X6`, TUF-AX6000, AX3000T...) + **Ramips MT7621** (**Xiaomi 3G**, **Xiaomi 3 Pro**, **Viettel vAP-120WD**) + **x86-64** | ❌ `[Không PassWall]` | `[master] Build Filogic + MT7621 (Xiaomi 3G/3Pro, Viettel) + x86-64 (K6.18) [Không PassWall]` |
| **4** | **01:25** | `25 18 * * *` | **`filogic-wed-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **`mt_wifi` + HNAT/WED** (`kmod-mediatek_hnat` + `warp`) | **MediaTek Filogic:** `MT7981` (**Viettel NR3053**, **Viettel 32X6**, 98 máy) + `MT7986` (25 máy) | ⚙️ `false` / `true` / `both` | `[filogic-wed-25.12] Build MediaTek MT7981 + MT7986 (Kernel 6.12 \| mt_wifi + HNAT/WED)` |
| **5** | **02:05** | `5 19 * * *` | **`qualcomm-nss-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **Full-NSS 12.5** (`NSS-LibWrt` + `sqm-scripts-nss`) | **Qualcomm IPQ:** `IPQ60xx` (AX6600...) + `IPQ807x` (`ALL_PROFILES`) | ⚙️ `false` / `true` / `both` | `[qualcomm-nss-25.12] Build Qualcomm IPQ60xx + IPQ807x (Kernel 6.12 \| Full-NSS 12.5)` |
| **6** | **02:45** | `45 19 * * *` | **`master-passwall`** | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic** (`NR3053`, `32X6`, ...) + **Ramips MT7621** (**Xiaomi 3G**, **Xiaomi 3 Pro**) + **x86-64** | ✅ `[Có PassWall 2]` (`sing-box`, `nftables`, `chinadns-ng`, `geoview`, `Tiếng Việt`) | `[master-passwall] Build Filogic + MT7621 (Xiaomi 3G/3Pro) + x86-64 (K6.18) [Có PassWall]` |
| **7** | **03:30** | `30 20 * * *` | **`rockchip`** | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | Mainline NFTables Flow Offload + BBR | **Rockchip ARMv8:** `NanoPi R2S..R6S`, `R66S/R68S`, `T68M`, `OPi5+` | ⚙️ `false` / `true` / `both` | `[rockchip] Build Rockchip ARMv8 (R2S..R6S, R66S/R68S, T68M, OPi5+) (K6.18)` |

> **Lưu ý thiết bị Viettel & Xiaomi MT7621:**
> - **Viettel SDMC NR3053** (`512MB RAM / 256MB NAND / 1W+3L`): `sdmc_mt3053` (U-Boot gốc `.bin`/`factory.ubi`) và `viettel_nr3053` (U-BootMod `.itb`) có trên `filogic-wed-25.12`, `master`, `master-passwall`.
> - **Viettel 32X6** (`256MB RAM / 128MB NAND / 1W+2L`): `viettel_32x6` (U-BootMod `.itb`) có trên `filogic-wed-25.12`, `master`, `master-passwall` — **TUYỆT ĐỐI KHÔNG flash chéo ảnh/FIP với NR3053**.
> - **Viettel vAP-120WD** (`MT7621AT`, `128MB RAM / 128MB NAND`): có trên `master` (`ramips-mt7621`, **Không PassWall** để tránh OOM trên RAM 128MB).
> - **Xiaomi Mi Router 3G** (`256MB RAM / 128MB NAND`) & **Xiaomi Mi Router 3 Pro** (`512MB RAM / 256MB NAND`): có trên cả `master` (`[Không PassWall]`) và `master-passwall` (`[Có PassWall 2]`).
> - **Ma trận phân loại thiết bị Viettel & Xiaomi MT7621 (nhóm build trực tiếp vs ONT/Mesh chạy Bridge Mode):** xem [`docs/VIETTEL_AND_XIAOMI_DEVICES.md`](docs/VIETTEL_AND_XIAOMI_DEVICES.md) và kho tra cứu chuyên sâu [`Doanduy09/viettel-router-hub`](https://github.com/Doanduy09/viettel-router-hub).

> **Lưu ý kỹ thuật:** Bộ driver Qualcomm NSS 12.5 hiện mới nhất trên thế giới là **Kernel 6.12 (`qualcomm-nss-25.12`)**, chưa có bản port cho Kernel 6.18. Trong khi đó MediaTek Filogic có đầy đủ **HNAT + WED** trên cả `filogic-wed-25.12` (`mt_wifi` đóng) lẫn `master` Kernel 6.18 (`mt76` + PPE HNAT mở, sẵn sàng cho Wi-Fi 7).

---

## 🧭 Chọn Nhanh Bản ROM Phù Hợp

- **Router Qualcomm IPQ60xx / IPQ807x (JDC AX6600, Swaiot S10-SKY, Xiaomi AX3600/AX6/AX9000...):**
  - Chọn nhánh **`qualcomm-nss-25.12`** (Kernel 6.12 + **Full-NSS 12.5**, nhẹ CPU, NAT/PPPoE tốc độ cao, hỗ trợ cả biến thể `Không PassWall` và `Có PassWall 2`). *(Hai nhánh `master` / `master-passwall` hiện build ma trận Filogic + MT7621 + x86-64).*
- **Router MediaTek Filogic (ASUS TUF-AX4200/AX6000, Viettel NR3053, Cudy, Xiaomi AX3000T/AX6000...):**
  - Muốn **`mt_wifi` + HNAT/WED** (sóng Wi-Fi khỏe từ driver hãng MediaTek + HNAT/WED phần cứng) 👉 chọn **`filogic-wed-25.12`** (Kernel 6.12).
  - Muốn **`mt76` + PPE HNAT/WED / MT7988 / Wi-Fi 7 / Kernel 6.18** 👉 chọn **`master`** hoặc **`master-passwall`**.

## ⚠️ Quy Tắc Flash An Toàn
1. **Không tích *Keep settings*** khi chuyển giữa bản **Full-NSS** ↔ **Không NSS**, giữa **`mt_wifi`** ↔ **`mt76`**, hoặc giữa các thế hệ Kernel (`6.12` ↔ `6.18`).
2. Kiểm tra mã toàn vẹn **`sha256sums`** kèm trong Release trước khi nạp firmware.
3. Tên file chuẩn hóa sẵn theo cấu trúc: `Doanduy-<PhiênBản>-<PassWall|NoPassWall>-<target>-<model>-<sysupgrade|factory>.<bin|itb|ubi|img.gz>`.
