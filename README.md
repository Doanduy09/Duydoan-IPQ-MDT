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

## 🗂️ Bảng Ánh Xạ Chuẩn 1-1: 4 Nhánh Chiến Lược ↔ 6 Kịch Bản GitHub Actions

| STT | Nhánh Mã Nguồn | Nền Tảng & Kernel | Tăng Tốc Phần Cứng | Dòng Máy Build | PassWall | Kịch Bản GitHub Actions |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **`qualcomm-nss-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **Full-NSS 12.5** (`NSS-LibWrt` + `sqm-scripts-nss`) | **Chỉ Qualcomm IPQ:** `IPQ60xx` + `IPQ807x` (`ALL_PROFILES`) | ⚙️ Chọn `false` / `true` / `both` | `[qualcomm-nss-25.12] Build Qualcomm IPQ60xx + IPQ807x (Kernel 6.12 \| Full-NSS 12.5)` |
| **2** | **`filogic-wed-25.12`** | **ImmortalWrt `25.12`** (`Kernel 6.12`, `apk`) | **`mt_wifi` + HNAT/WED** (`kmod-mediatek_hnat` + `warp`) | **Chỉ MediaTek Filogic:** `MT7981 AX3000` (97 máy) + `MT7986 AX6000` (25 máy) | ⚙️ Chọn `false` / `true` / `both` | `[filogic-wed-25.12] Build MediaTek MT7981 + MT7986 (Kernel 6.12 \| mt_wifi + HNAT/WED)` |
| **3** | **`master`** *(default)* | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** | `Filogic (MT7981/7986/7987/7988)` | ❌ `[Không PassWall]` | `[master] Build IPQ (Không NSS) + Filogic (PPE HNAT/WED) (K6.18) [Không PassWall]` |
| **4** | **`master-passwall`** | **ImmortalWrt `SNAPSHOT`** (`Kernel 6.18`, `apk`) | `mt76` + **PPE HNAT/WED** | `Filogic (MT7981/7986/7987/7988)` | ✅ `[Có PassWall 2]` (`sing-box`, `nftables`, `chinadns-ng`, `geoview`, `Tiếng Việt`) | `[master-passwall] Build IPQ (Không NSS) + Filogic (PPE HNAT/WED) (K6.18) [Có PassWall]` |
| **5** | *(Hệ thống)* | Dọn rác tự động `00:30` hằng ngày | Giữ 2 release đã phát hành mỗi nhóm chip và biến thể; giữ 1 cache mới nhất; bảo vệ run đang chạy | — | — | `Auto-Clean & Release Purge` |
| **6** | *(Hệ thống)* | Đồng bộ tự động `01:00` & `13:00` hằng ngày | `master` & `master-passwall` ← `immortalwrt:master` | — | — | `Sync Upstream ImmortalWrt (master->SNAPSHOT)` |

Khi chạy thủ công workflow Snapshot trên chính nhánh `master` hoặc `master-passwall`, ma trận hiện build MediaTek Filogic. Để build thủ công Qualcomm IPQ60xx/IPQ807x, dùng workflow trên `qualcomm-nss-25.12`.

> **Lưu ý kỹ thuật:** Bộ driver Qualcomm NSS 12.5 hiện mới nhất trên thế giới là **Kernel 6.12 (`qualcomm-nss-25.12`)**, chưa có bản port cho Kernel 6.18. Trong khi đó MediaTek Filogic có đầy đủ **HNAT + WED** trên cả `filogic-wed-25.12` (`mt_wifi` đóng) lẫn `master` Kernel 6.18 (`mt76` + PPE HNAT mở, sẵn sàng cho Wi-Fi 7).

---

## 🧭 Chọn Nhanh Bản ROM Phù Hợp

- **Router Qualcomm IPQ60xx / IPQ807x (JDC AX6600, Swaiot S10-SKY, Xiaomi AX3600/AX6/AX9000...):**
  - Muốn **Full-NSS 12.5** (nhẹ CPU, NAT/PPPoE tốc độ cao) 👉 chọn **`qualcomm-nss-25.12`** (Kernel 6.12).
  - Muốn **Kernel 6.18 mới nhất / không dùng NSS** 👉 chọn **`master`** hoặc **`master-passwall`**.
- **Router MediaTek Filogic (ASUS TUF-AX4200/AX6000, Viettel NR3053, Cudy, Xiaomi AX3000T/AX6000...):**
  - Muốn **`mt_wifi` + HNAT/WED** (sóng Wi-Fi khỏe từ driver hãng MediaTek + HNAT/WED phần cứng) 👉 chọn **`filogic-wed-25.12`** (Kernel 6.12).
  - Muốn **`mt76` + PPE HNAT/WED / MT7988 / Wi-Fi 7 / Kernel 6.18** 👉 chọn **`master`** hoặc **`master-passwall`**.

## ⚠️ Quy Tắc Flash An Toàn
1. **Không tích *Keep settings*** khi chuyển giữa bản **Full-NSS** ↔ **Không NSS**, giữa **`mt_wifi`** ↔ **`mt76`**, hoặc giữa các thế hệ Kernel (`6.12` ↔ `6.18`).
2. Kiểm tra mã toàn vẹn **`sha256sums`** kèm trong Release trước khi nạp firmware.
3. Tên file chuẩn hóa sẵn theo cấu trúc: `Doanduy-<PhiênBản>-<PassWall|NoPassWall>-<target>-<model>-<sysupgrade|factory>.bin`.
