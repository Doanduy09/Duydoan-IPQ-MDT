# Ma Trận Thiết Bị Viettel & Xiaomi MT7621 Trên `Duydoan-IPQ-MDT`

Tài liệu này phân loại các dòng thiết bị Viettel phổ biến tại Việt Nam cùng bộ đôi **Xiaomi Mi Router 3G / 3 Pro** thành hai nhóm rõ ràng: **Nhóm A (biên dịch tự động trực tiếp trong `Duydoan-IPQ-MDT`)** và **Nhóm B (ONT quang GPON/XGS-PON & Mesh ngoài phạm vi pipeline này, khuyến nghị chạy Bridge Mode hoặc AP phụ sau router chính)**.

> Kho tra cứu thông số phần cứng, bảng phân vùng MTD, hướng dẫn unlock và 33 kho cộng đồng: [`Doanduy09/viettel-router-hub`](https://github.com/Doanduy09/viettel-router-hub)

---

## 1. Nhóm A — Thiết Bị Biên Dịch Trực Tiếp Trên `Duydoan-IPQ-MDT`

Tất cả thiết bị bên dưới đều có DTS thật, tích hợp sẵn `luci-app-doanduy-modem`, LuCI Argon Tiếng Việt, nhận diện `DOANDUY` và chạy theo lịch build đêm hàng ngày:

| Thiết bị | Target / SoC | RAM / Flash | Profile Build | Nhánh Hỗ Trợ | PassWall 2 | Ảnh Cài Mới / Nâng Cấp & Lưu Ý An Toàn |
| :--- | :--- | :--- | :--- | :--- | :-: | :--- |
| **Viettel / SDMC NR3053 (U-Boot gốc)** | `mediatek/filogic`<br>MT7981B (AX3000) | 512 MB / 256 MB SPI-NAND (1W+3L) | `sdmc_mt3053` | `filogic-wed-25.12` (K6.12)<br>`master` (K6.18)<br>`master-passwall` (K6.18) | ✅ | **Cài mới (chỉ có trên bản `NoPassWall` vì cần initramfs):** `-sdmc_mt3053-factory.ubi` (bootstrap trên layout phân vùng gốc).<br>**Nâng cấp từ OpenWrt (mọi biến thể kể cả `PassWall`):** `-sdmc_mt3053-squashfs-sysupgrade.bin`. **KHÔNG flash chéo với 32X6.** |
| **Viettel / SDMC NR3053 (U-BootMod)** | `mediatek/filogic`<br>MT7981B (AX3000) | 512 MB / 256 MB SPI-NAND (1W+3L) | `viettel_nr3053` | `filogic-wed-25.12` (K6.12)<br>`master` (K6.18)<br>`master-passwall` (K6.18) | ✅ | **Nâng cấp/nạp qua U-BootMod riêng của NR3053:** `-viettel_nr3053-squashfs-sysupgrade.itb` (`ci-prepare.sh` không đính kèm `preloader.bin`/`bl31-uboot.fip`; lấy bộ nạp U-BootMod lần đầu từ các kho cộng đồng NR3053 trong `viettel-router-hub`). |
| **Viettel 32X6 (`vAP-32X6V1` / `H32X6`)** | `mediatek/filogic`<br>MT7981B (AX3000) | 256 MB / 128 MB SPI-NAND (1W+2L) | `viettel_32x6` | `filogic-wed-25.12` (K6.12)<br>`master` (K6.18)<br>`master-passwall` (K6.18) | ✅ | **Bắt buộc cài đặt sẵn layout U-BootMod riêng của 32X6** (xem quy trình & nguồn `preloader.bin`/`bl31-uboot.fip` 32X6 tại [`viettel-32x6.md`](https://github.com/Doanduy09/viettel-router-hub/blob/main/docs/devices/viettel-32x6.md); `Duydoan-IPQ-MDT` xuất trực tiếp `-viettel_32x6-squashfs-sysupgrade.itb`). **TUYỆT ĐỐI KHÔNG dùng FIP hoặc ảnh 256MB của NR3053 (hard brick).** |
| **Viettel vAP-120WD (Home WiFi 5)** | `ramips/mt7621`<br>MT7621AT (AC1200) | 128 MB / 128 MB Parallel NAND (1W+2L) | `viettel_vap-120wd` | `master` (K6.18) | ❌ *(Cố ý bỏ PassWall2 để tránh OOM RAM 128MB)* | **Cài mới:** `-viettel_vap-120wd-squashfs-factory.bin` • **Nâng cấp:** `-squashfs-sysupgrade.bin`. Bắt buộc backup phân vùng `u-boot` và `factory` trước khi nạp. |
| **Xiaomi Mi Router 3G (v1 NAND)** | `ramips/mt7621`<br>MT7621A (AC1200 + USB 3.0) | 256 MB / 128 MB Parallel NAND (1W+2L) | `xiaomi_mi-router-3g` | `master` (K6.18)<br>`master-passwall` (K6.18) | ✅ | **Cài mới từ stock/SSH:** nạp cặp ảnh tách `-squashfs-kernel1.bin` + `-squashfs-rootfs0.bin` • **Nâng cấp từ OpenWrt:** `-squashfs-sysupgrade.bin`. **KHÔNG dùng cho bản 3G v2 (16MB NOR).** |
| **Xiaomi Mi Router 3 Pro** | `ramips/mt7621`<br>MT7621A (AC2600 + USB 3.0) | 512 MB / 256 MB Parallel NAND (1W+3L) | `xiaomi_mi-router-3-pro` | `master` (K6.18)<br>`master-passwall` (K6.18) | ✅ | **Cài mới từ stock/SSH:** tách nạp `-factory.bin` theo phân vùng `kernel1` / `rootfs0` và chuyển boot slot theo [hướng dẫn OpenWrt R3P](https://github.com/openwrt/openwrt/commit/d0090339117031d1994d139240bb30cb39b73060) • **Nâng cấp từ OpenWrt:** `-squashfs-sysupgrade.bin`. |

---

## 2. Nhóm B — Các Dòng ONT Quang & Mesh Ngoài Phạm Vi Pipeline `Duydoan-IPQ-MDT`

Các dòng thiết bị bên dưới **không nằm trong pipeline build tự động `Duydoan-IPQ-MDT`** vì sử dụng SoC đóng nguồn (HiSilicon/Realtek/Sanechips/EcoNet) hoặc thiếu driver quang GPON/XGS-PON OMCI cho kết nối OLT nhà mạng. Một số model có port cộng đồng độc lập (chỉ dùng Ethernet/Wi-Fi, **không hoạt động đường quang GPON** — ghi chú rõ từng dòng bên dưới):

| Hãng | Các Dòng Thiết Bị Viettel | Thế Hệ Wi-Fi | Trạng Thái OpenWrt & Đường Quang | Kiến Trúc Khuyến Nghị |
| :--- | :--- | :--- | :--- | :--- |
| **ZTE** | `F8705` (ONT XGS-PON) & `H6705` (Mesh) | Wi-Fi 7 (BE3600) | Không có driver XGS-PON OMCI & Wi-Fi 7 nguồn mở | Đặt `F8705` làm **Bridge Mode** (xuất cổng 2.5G) → quay PPPoE trên router `Duydoan-IPQ-MDT` |
| **ZTE** | `F6600P` / `F6601P` / `F6600M` | Wi-Fi 6 (AX3000) | Không có driver quang GPON OMCI nguồn mở | Chạy **Bridge Mode** → quay PPPoE trên router `Duydoan-IPQ-MDT` |
| **ZTE** | `H3601P` / `HV3601P` / `H3600` | Wi-Fi 6 (AX3000) | Bản `H3601P V9` (Sanechips ZX279128S) có port độc lập [`wmemcmp/h3601p`](https://github.com/wmemcmp/h3601p); các lô khác thay đổi SoC | Dùng làm AP/Bridge kéo dây sau router chính (không thuộc pipeline MTK/IPQ) |
| **ZTE** | `F670Y` / `F671Y` / `F670L` & `F608` / `F600W` | Wi-Fi 5 / Wi-Fi 4 | Không có driver quang GPON OMCI nguồn mở | Chạy **Bridge Mode** → router `Duydoan-IPQ-MDT` |
| **ZTE** | `H196A` | Wi-Fi 5 (AC1200) | Đa số lô dùng Realtek RTL8197F đóng nguồn | Dùng firmware gốc làm AP/Mesh phụ kéo dây |
| **SDMC / Viettel** | `NPE3036GV` & `vGP-42X6V1` | Wi-Fi 6 (AX3000) | `NPE3036GV` đóng nguồn; `vGP-42X6V1` có port thử nghiệm EcoNet [`realldz/econet-42x6-openwrt`](https://github.com/realldz/econet-42x6-openwrt) (chạy Ethernet/Wi-Fi, **mất đường quang GPON**) | Giữ firmware gốc chạy **Bridge Mode** để bảo toàn đường quang — **KHÔNG flash ảnh NR3053** |
| **Huawei** | `HG8145X6` / `X6-10` / `X6-12` | Wi-Fi 6 (AX3000) | SoC HiSilicon GPON đóng nguồn | Chạy **Bridge Mode** + giám sát quang chỉ-đọc (`ontwatch`) |
| **Huawei** | `HG8145V5` / `WA8021V5` / `HG8045A5` / `HG8245H` / `HG8245W5` | Wi-Fi 5 / Wi-Fi 4 | SoC HiSilicon GPON/Mesh đóng nguồn | **Bridge Mode** (ONT) hoặc AP phụ kéo dây (`WA8021V5`) |
| **Viettel OEM** | `vG-421WD` / `vG-421WD-V2` | Wi-Fi 5 (AC1200) | Không có driver quang GPON OMCI nguồn mở | Mở khóa tắt TR-069 / chạy **Bridge Mode** |
| **DASAN (DZS)** | `H646GM-V` / `H640W` / `H646W` / `H640DW` / `H646EW` / `H660GM` & `W520ce` | Wi-Fi 5 / Wi-Fi 4 | SoC GPON DZS đóng nguồn | **Bridge Mode** + giám sát chỉ-đọc (`viettel-dasan-exporter`) |
| **Nokia** | `G-240W-C` / `G-240W-F` / `G-140W-H` | Wi-Fi 5 | Stack quang OMCI Nokia đóng nguồn | Chạy **Bridge Mode** → router `Duydoan-IPQ-MDT` |
| **TP-Link Aginet** | `HX220` / `HX510` / `EX220` (16MB NOR VN) | Wi-Fi 6 | Aginet EasyMesh khóa chữ ký; `EX220` VN 16MB NOR ≠ RU MTS 128MB NAND | Dùng chế độ AP/EasyMesh kéo dây sau router chính |

### 2.1. Các Dòng Thiết Bị VNPT, FPT, Xiaomi Wi-Fi 7 & CPE 5G Chưa Có OpenWrt Nguồn Mở Upstream

Bảng dưới đây giải thích rõ lý do kỹ thuật vì sao một số model nhà mạng VNPT / FPT hoặc các mẫu Xiaomi / CPE đóng nguồn **chưa thể biên dịch ROM OpenWrt / ImmortalWrt chính thống**, để người dùng tránh flash nhầm ảnh của model gần tên:

| Hãng / Nhà Mạng | Model Thiết Bị | SoC / Nền Tảng Phần Cứng | Lý Do Chưa Hỗ Trợ Trong `Duydoan-IPQ-MDT` | Khuyến Nghị Triển Khai Thực Tế |
| :--- | :--- | :--- | :--- | :--- |
| **VNPT Technology** | `iGate EW12S` / `EW12ST` / `EW12SX` / `EW12CG`<br>`iGate EW30SX` / `EW302S`<br>`iGate GW040-H` / `GW240-H` | Qualcomm / EcoNet / Realtek PON & Mesh đóng khóa bootloader nhà mạng | Chưa có DTS/bootloader mở trên upstream OpenWrt và không có driver quang GPON OMCI nguồn mở cho `GW040-H`/`GW240-H` | Đặt `GW040-H` / `GW240-H` chạy **Bridge Mode**; dùng `EW12S` / `EW30SX` làm node AP phụ kéo dây LAN sau router chính `Duydoan-IPQ-MDT` |
| **FPT Telecom** | `AX3000CV2` / `AX3000C` / `AX3000HV2`<br>`AC1200Z` / `G-97RG6W` | SoC GPON ONT / Mesh nhà mạng đóng nguồn (ZTE / Realtek / EcoNet) | Thiếu mã nguồn GPL kernel, khóa chữ ký firmware ISP và không có stack quang GPON OMCI nguồn mở | Chuyển ONT FPT sang **Bridge Mode** → quay PPPoE trên router MediaTek Filogic / Qualcomm IPQ của `Duydoan-IPQ-MDT` |
| **Xiaomi / Redmi** | `Xiaomi BE3600` / `BE3600 2.5G`<br>`Redmi BE5000`<br>`Xiaomi BE6500 Pro` | `IPQ5312` (`BE3600`, RAM 256MB)<br>Airoha `AN7581` (`BE5000`)<br>`IPQ5322` (`BE6500 Pro`) | `BE5000` dùng SoC Airoha `AN7581` chưa có driver `mt76` mainline; `BE3600` & `BE6500 Pro` chưa có DTS/calibration `ath12k` mở trên upstream LEDE/OpenWrt | Nếu cần Wi-Fi 7 chạy ROM `Duydoan-IPQ-MDT` (`qualcommbe-wifi7`), hãy chọn **`Xiaomi BE6500` (bản thường)**, **`BE7000`**, **`BE10000`**, **`GL.iNet Flint 3`** hoặc **`JDCloud BE6500`** |
| **Zyxel** | `NR7302` (5G Outdoor CPE) | Qualcomm `SDX62` / `SDX65` tích hợp trực tiếp (carrier Linux / RGOS) | Chạy thẳng trên SoC baseband đóng nguồn Qualcomm `SDX`, không có kiến trúc Host Router SoC tách rời cho OpenWrt | Giữ firmware gốc `NR7302` ở chế độ **IP Passthrough / Bridge** cấp WAN cho router `Duydoan-IPQ-MDT` *(lưu ý: mẫu `Zyxel NR7101` dùng `MT7621AT` + M.2 5G rời thì **CÓ** hỗ trợ trực tiếp trên nhánh `master`)* |

---

## 3. Quy Tắc Kiểm Tra Toàn Vẹn & Flash An Toàn

1. Luôn đối chiếu mã băm trong tệp `sha256sums` đi kèm GitHub Release trước khi nạp firmware (CI đã tự băm kiểm chứng lại toàn bộ tệp phát hành so với `sha256sums` và đối chiếu chéo mọi ảnh firmware liệt kê trong `profiles.json` ngay trước khi upload).
2. **Không chọn *Keep settings*** khi chuyển đổi giữa nhánh `filogic-wed-25.12` (Kernel 6.12 `mt_wifi`) ↔ `master` / `master-passwall` (Kernel 6.18 `mt76`).
3. Với **NR3053** & **32X6**, bắt buộc sao lưu `BL2`, `FIP` và `Factory`; với **vAP-120WD**, bắt buộc sao lưu `u-boot` và `factory` (chứa hiệu chuẩn sóng Wi-Fi RF & địa chỉ MAC gốc) ra máy tính trước khi flash lần đầu.
