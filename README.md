# Duydoan ImmortalWrt & Wi-Fi 7 Firmware Suite (`25.12` Kernel 6.12 Full-NSS / HNAT-WED • `SNAPSHOT` & `QualcommBE` Kernel 6.18)

## Tìm ROM và tùy chỉnh LuCI · Firmware and LuCI

**[Firmware Finder](https://doanduy09.github.io/Duydoan-IPQ-MDT/)** · **[LuCI Customizer](https://doanduy09.github.io/Duydoan-IPQ-MDT/luci-builder/)** · [Danh mục trực tiếp / Live index](https://doanduy09.github.io/Duydoan-IPQ-MDT/data/devices.json)

Ngày 02/01/2027, Finder tổng hợp **47 nhóm ROM chính thức** trên **7 nhánh nguồn** (kèm **ZTE ZWRT ZX279133/ZX279132 K7.3**, **Airoha EN7523**, **Filogic MT7987 HNAT**, **Qualcomm IPQ50xx Full-NSS**). Một model có thể có nhiều cấu hình phân vùng. Xem số liệu cập nhật trực tiếp ngay trên Finder.

1. Chọn **VI** hoặc **EN**. Trình duyệt ghi nhớ lựa chọn cho cả hai trang. Tìm model, kiểm tra phiên bản phần cứng, loại bộ nhớ và layout U-Boot trước khi tải.
2. Mở **Tùy chọn LuCI** từ đúng hồ sơ thiết bị. Chọn nhánh firmware nếu có nhiều lựa chọn. Các liên kết mặc định và nhãn PassWall 2 phụ thuộc vào nhánh đang chọn. Với **Viettel vAP-120WD**, chỉ phát hành bản Thuần (`master`, No-PassWall) để bảo toàn RAM 128 MB tránh OOM.
3. Chọn gói, kiểm tra IP LAN và hostname, rồi bấm **Build ROM**. Mặc định yêu cầu đi qua dịch vụ chuyển tiếp (relay). Nếu đã lưu token, trình duyệt gửi yêu cầu trực tiếp tới GitHub Actions. Dung lượng gói chỉ là ước tính. Lịch sử có thể gồm nhiều nhánh, hãy đối chiếu thông tin bản build và SHA-256 trước khi nạp.

### English quick start

Choose **EN** on either page. Find your exact hardware revision and U-Boot partition layout. Follow the device-specific installation instructions in Finder. The portal indexes **31 official firmware groups** across **6 source branches** (including **Airoha EN7523**, **Filogic MT7987 HNAT**, and **Qualcomm IPQ50xx Full-NSS**).

Open **Customize LuCI** from the matching profile. Choose a firmware branch where available, select packages and review the optional LAN IP and hostname. **Build ROM** uses the relay by default or GitHub Actions directly with a saved token. Package sizes are estimates. History can include several branches. Verify the build details and SHA-256 before flashing. For Viettel vAP-120WD, only the standard build (`master`, No-PassWall) is published to avoid OOM on 128 MB RAM. The portal indexes **47 official firmware groups** across **7 source branches** (including **ZTE ZWRT 65 boards** = 54 ZX279133 + 11 ZX279132).

> - Chỉ cần gõ tên thiết bị (VD: `AX3000T`, `NR3053`, `32X6`, `TUF-AX6000`, `BE7000`, `Flint 3`, `AX6600`, `Cudy P5`, `Chateau 5G`, `E8450`, `MX5500`, `WG3526`, `EN7523`, `R4S`, `R619AC`, `x86`) để hiện **tất cả phiên bản Thuần / PassWall 2, Kernel 6.12 / 6.18, toàn bộ tệp `sysupgrade` / `factory` / `initramfs` và mã `SHA-256`**.
> - Truy cập nhanh trên GitHub: **[📌 Mục Lục 31 Nhóm ROM](https://github.com/Doanduy09/Duydoan-IPQ-MDT/releases/tag/ota-manifest)** · **[📦 Tất Cả Releases](https://github.com/Doanduy09/Duydoan-IPQ-MDT/releases)** · **[⚙️ GitHub Actions (3 Tầng Gọn Gàng)](https://github.com/Doanduy09/Duydoan-IPQ-MDT/actions)**

Hệ thống biên dịch tự động Multi-Target trên **6 nhánh nguồn / 31 nhóm ROM** (số hồ sơ có tệp tải thay đổi theo từng đợt phát hành): **Qualcomm Wi-Fi 7 IPQ95xx / IPQ53xx (12 hồ sơ: Xiaomi BE7000/BE7000 Pro/BE10000/BE10000 Pro/BE6500, GL.iNet Flint 3 GL-BE9300 & GL-BE6500, JDCloud BE6500/ER2, Askey SBE1V1K, Linksys LN6001, 8devices Kiwi-DVK)**, **Qualcomm Full-NSS 12.5 (`qualcomm-nss-25.12`, 103 hồ sơ: IPQ50xx Full-NSS 16 máy gồm Linksys MX2000/MX5500/MX6200/MR2000/MR5500/SPNMX56, GL-B3000, Xiaomi AX6000/Redmi AX5400... + IPQ60xx/IPQ807x gồm MikroTik Chateau 5G R17 AX, ASUS RT-AX89X B1/B2, Netgear Orbi RBK850/750/350, JDC AX6600, Xiaomi AX3600/AX9000...)**, **Qualcomm IPQ50xx (`master`, 32 hồ sơ: Cudy P5 5G, Xiaomi CR8806/8808/8809/Redmi AX3000...)**, **Qualcomm IPQ40xx (76 hồ sơ: Linksys WHW/MR/EA, ZTE MF28x, GL.iNet B1300/S1300, Orbi RBK50/40, P&W R619AC)**, **MediaTek Filogic (`filogic-wed-25.12`: 205 hồ sơ gồm 133 MT7981 + 53 MT7986 + 19 MT7987: NR3053, 32X6, TUF-AX4200/AX6000, ZX7981PD/PG, FZS 5GCPE-P3, CMCC XR30...; `master`: 42 hồ sơ / `master-passwall`: 37 hồ sơ gồm OpenWrt One, MT7988/Wi-Fi 7...)**, **MediaTek MT7622 (26 hồ sơ: Linksys E8450 / Belkin RT3200, Ruijie/Reyee AX3200, Redmi AX6S, BPi-R64, UniFi 6 LR)**, **Ramips MT7621 (141 hồ sơ: ZBT-WG3526/WG1602/WG1608, MoFi 5500 5G, ASUS 4G-AX56, H3C TX180x, Xiaomi 3G/3 Pro, Zyxel NR7101, Viettel vAP-120WD...)**, **Airoha EN7523 (`master`: `airoha_en7523-ax3000-router`)**, **Rockchip ARMv8 (71 bo mạch)** và **x86-64 (1)**, tích hợp sẵn trình quay số 5G, Auto-Mesh Đa Chip & Nhà Thông Minh `luci-app-doanduy-modem`, BCP38, ZRAM, Ramoops/Pstore, LuCI Argon Tiếng Việt và nhận diện đồng nhất `DOANDUY`.

## Build thử trình quay số DoanDuy

Các build tự động dùng commit modem đã ghim trong `scripts/ci-prepare.sh`.
Để kiểm tra phiên bản modem mới trên một đích ROM, chạy workflow thủ công với
`modem_revision` là SHA đầy đủ từ kho modem và `release=false`. Kết quả xuất
trong GitHub Actions để thử trên thiết bị trước khi đổi commit mặc định.

Mỗi bộ ROM được kiểm tra theo target và phiên bản modem trong manifest. Bản
dành cho MT7986 trên nhánh `filogic-wed-25.12` (có ASUS TUF-AX6000) phải chứa ảnh sysupgrade
của model này. Tệp `modem-source.json` ghi commit ROM, commit modem và phiên bản
gói đã dùng để build.

---

## 🗂️ Bảng Ánh Xạ 7 Nhánh Chiến Lược ↔ 23 Workflows GitHub Actions (3 Tầng Gọn Gàng)

> **Kiến trúc Single Orchestrator (chống trùng lịch & vượt trần 20 job):** GitHub Actions [`.github/workflows/nightly-orchestrator.yml`](.github/workflows/nightly-orchestrator.yml) chạy tự động hằng đêm lúc **`23:37 ICT`** (`37 16 * * *` UTC) đóng gói tối đa **18/20 job song song** + **Trial-Before-Push** (chỉ đẩy cập nhật nhánh sau khi biên dịch thử thành công), kèm [`Auto-Clean.yml`](.github/workflows/Auto-Clean.yml) giữ **2 bản mới nhất mỗi nhóm** (1 bản hiện tại + 1 bản `⏪ [Rollback]`) và tự động cập nhật **[Công Cụ Tìm Kiếm Thiết Bị](https://doanduy09.github.io/Duydoan-IPQ-MDT/)**.

| Tầng | STT | Nhánh Nguồn | Nền Tảng & Kernel | Tăng Tốc Phần Cứng | Dòng Máy Build / Chức Năng | PassWall | Kịch Bản GitHub Actions |
| :-: | :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1 · Build** | **01** | **`filogic-wed-25.12`** | **ImmortalWrt `25.12`** (`K6.12`, `apk`) | **`mt_wifi` + HNAT/WED** | **MediaTek Filogic (205 hồ sơ):** `MT7981` (133: `NR3053`, `32X6`, `ZX7981PD/PG`, `XR30`...) + `MT7986` (53: `TUF-AX4200/AX6000`, `WSR-6000AX8`...) + `MT7987` (19: HNAT) | ⚙️ `false` / `true` / `both` | `[1-Build] 01 - Filogic 25.12 (MT7981 + MT7986 + MT7987 \| K6.12 HNAT/WED)` |
| **1 · Build** | **02** | **`qualcomm-nss-25.12`** | **ImmortalWrt `25.12`** (`K6.12`, `apk`) | **Full-NSS 12.5** (`NSS-LibWrt`) | **Qualcomm IPQ Full-NSS (103 hồ sơ):** `IPQ50xx` (16: `Linksys MX/MR`, `GL-B3000`, `Xiaomi AX6000`, `Redmi AX5400`...) + `IPQ60xx` (`Chateau 5G R17 AX`, `JDC AX6600`, `Orbi RBK350`...) + `IPQ807x` (`RT-AX89X B1/B2`, `Orbi RBK850/750`, `AX3600/AX9000`...) | ⚙️ `false` / `true` / `both` | `[1-Build] 02 - Qualcomm NSS 25.12 (IPQ50xx + IPQ60xx + IPQ807x \| K6.12 Full-NSS)` |
| **1 · Build** | **03** | **`qualcommbe-wifi7`** | **OpenWrt / LEDE Wi-Fi 7** (`K6.18`, `opkg`) | **Qualcomm PPE + `ath12k`** | **Qualcomm Wi-Fi 7 (12 Thuần / 9 PW2):** `IPQ95xx` (7: `BE7000/Pro`, `BE10000/Pro`, `SBE1V1K`, `LN6001`, `Kiwi`) + `IPQ53xx` (5: `Flint 3`, `GL-BE6500`, `Xiaomi BE6500`, `JDC BE6500/ER2`) | ⚙️ `false` / `true` / `both` | `[1-Build] 03 - Qualcomm Wi-Fi 7 (IPQ95xx + IPQ53xx \| K6.18 PPE)` |
| **1 · Build** | **04** | **`master`** *(default)* | **ImmortalWrt `SNAPSHOT`** (`K6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic (42)** + **MT7622 (26)** + **IPQ50xx (32)** + **MT7621 (141)** + **IPQ40xx (76)** + **Airoha EN7523 (1)** + **x86-64 (1)** | ❌ `[Bản Thuần]` | `[1-Build] 04 - Master No-PassWall (Filogic + MT7622 + IPQ50xx + MT7621 + IPQ40xx + EN7523 + x86 \| K6.18)` |
| **1 · Build** | **05** | **`master-passwall`** | **ImmortalWrt `SNAPSHOT`** (`K6.18`, `apk`) | `mt76` + **PPE HNAT/WED** + `bridger` | **Filogic (37)** + **MT7622 (10)** + **IPQ50xx (13)** + **MT7621 (68)** + **IPQ40xx (43)** + **x86-64 (1)** *(sau Flash Guard `>= 46 MiB` NOR/eMMC · `>= 52 MiB` UBI-NAND)* | ✅ `[PassWall 2]` | `[1-Build] 05 - Master PassWall2 (Filogic + MT7622 + IPQ50xx + MT7621 + IPQ40xx + x86 \| K6.18)` |
| **1 · Build** | **06** | **`rockchip`** | **ImmortalWrt `SNAPSHOT`** (`K6.18`, `apk`) | Mainline NFTables + BBR | **Rockchip ARMv8 (71 bo mạch):** `NanoPi R2S..R6S/R28S/R76S`, `OPi5+`, `Radxa`... | ⚙️ `false` / `true` / `both` | `[1-Build] 06 - Rockchip ARMv8 (71 Boards \| K6.18)` |
| **2 · System** | **01** | `master` | Lịch Build Đêm (`23:37 ICT`) | 18/20 Slot Orchestrator | Điều phối sync upstream, build 6 nhánh, kiểm đủ 31/31 nhóm ROM & gọi Auto-Clean | — | `[2-System] 01 - Lịch Build Tự Động Hằng Đêm (Nightly Orchestrator)` |
| **2 · System** | **02** | `master` | Sync Upstream | Trial-Before-Push | Đồng bộ `immortalwrt:master` cho `master`, `master-passwall`, `rockchip` (kèm preflight IB `package/download`) | — | `[2-System] 02 - Sync Upstream ImmortalWrt (SNAPSHOT K6.18)` |
| **2 · System** | **03** | `master` | Auto-Clean (`12:05 ICT`) | Dọn & Gắn Rollback | Giữ 2 release/nhóm (gắn `⏪ [Rollback]` bản cũ), dọn cache/artifact & cập nhật Portal | — | `[2-System] 03 - Auto-Clean & Release Purge` |
| **2 · System** | **04** | `master` | GitHub Pages Portal | Firmware Finder và LuCI Customizer | Tổng hợp `devices.json` từ 31 Release mới nhất & cập nhật mục lục `ota-manifest` | — | `[2-System] 04 - Firmware Finder & Device Portal (GitHub Pages)` |
| **2 · System** | **05** | `master` | Drift Watch (Chủ Nhật) | Security Audit | Theo dõi cập nhật bảo mật/upstream trên nhánh `25.12` / `LEDE` | — | `[2-System] 05 - Security & Upstream Drift Watch (25.12 / LEDE)` |
| **3 · Utility** | **01** | `master` | Fallback Publisher | Xuất bản bù | Tự động phát hành các artifact `release-fallback-*` chưa xuất bản | — | `[3-Utility] 01 - Publish Pending Fallback Releases` |
| **3 · Utility** | **02** | `master` | Modem Pin Sync | 6 Branches | Đồng bộ commit `luci-app-doanduy-modem` lên cả 6 nhánh (`refs/modem-trials/...`) | — | `[3-Utility] 02 - Bump Embedded Modem Suite Pin (6 Branches)` |
| **3 · Utility** | **03** | `master` | Issue Triage | Flash Safety Hint | Tự động phân loại chip và nhắc cảnh báo nạp ROM an toàn trên Issues | — | `[3-Utility] 03 - Auto-Triage Issue & Flash Safety Hint` |
| **3 · Utility** | **04** | `master` | Modem Source Build | Single-Profile | Biên dịch thử nghiệm từ mã nguồn với lựa chọn `doanduy` hoặc `none` (`modem-source.yml`) | ⚙️ `false` / `true` | `MDT modem selection` |

> **Lưu ý thiết bị Viettel, Xiaomi MT7621 & P&W R619AC (`ipq40xx`):**
> - **P&W R619AC (`qcom-ipq4019`)**: **`p2w_r619ac-128m`** có trên cả `master` (NoPassWall) và `master-passwall` (PassWall 2 Sing-Box) — **yêu cầu máy đã mod bảng phân vùng MIBIB 128MiB** (`qcom-ipq4019-r619ac-128m.dts`). Bản **`p2w_r619ac-64m`** chỉ build trên `master` (NoPassWall) để đảm bảo dung lượng overlay.
> - **Viettel SDMC NR3053** (`512MB RAM / 256MB NAND / 1W+3L`): `sdmc_mt3053` (U-Boot gốc `.bin`/`factory.ubi`) và `viettel_nr3053` (U-BootMod `.itb`) được phát hành trên nhánh **`filogic-wed-25.12`** (Kernel 6.12 `mt_wifi` + HNAT/WED, có cả Thuần và PassWall 2).
> - **Viettel 32X6** (`256MB RAM / 128MB NAND / 1W+2L`): `viettel_32x6` (U-BootMod `.itb`) được phát hành trên nhánh **`filogic-wed-25.12`** (có cả Thuần và PassWall 2) — **TUYỆT ĐỐI KHÔNG flash chéo ảnh/FIP với NR3053**.
> - **Viettel vAP-120WD** (`MT7621AT`, `128MB RAM / 128MB NAND`): chỉ build trên `master` (`ramips-mt7621`, **Không PassWall** để tránh OOM trên RAM 128MB).
> - **Zbtlink ZBT-WG3526 (`16M` & `32M`, `MT7621AT`, `512MB RAM`, khe Mini-PCIe + SIM 4G/5G)**: cả 2 biến thể `zbtlink_zbt-wg3526-16m` (`16MB SPI-NOR`, tối ưu gọn gói giữ `>1.2 MiB` overlay) và `zbtlink_zbt-wg3526-32m` (`32MB SPI-NOR`) đều có trên `master` (`ramips-mt7621`, **Không PassWall**).
> - **Xiaomi Mi Router 3G** (`256MB RAM / 128MB NAND`) & **Xiaomi Mi Router 3 Pro** (`512MB RAM / 256MB NAND`): có trên cả `master` (`[Không PassWall]`) và `master-passwall` (`[Có PassWall 2]`).
> - **Ma trận phân loại thiết bị Viettel & Xiaomi MT7621 (nhóm build trực tiếp vs ONT/Mesh chạy Bridge Mode):** xem [`docs/VIETTEL_AND_XIAOMI_DEVICES.md`](docs/VIETTEL_AND_XIAOMI_DEVICES.md) và kho tra cứu chuyên sâu [`Doanduy09/viettel-router-hub`](https://github.com/Doanduy09/viettel-router-hub).

> **Lưu ý kỹ thuật:** Bộ driver Qualcomm NSS 12.5 hiện mới nhất trên thế giới là **Kernel 6.12 (`qualcomm-nss-25.12`)**, chưa có bản port cho Kernel 6.18. Trong khi đó MediaTek Filogic có đầy đủ **HNAT + WED** trên `filogic-wed-25.12` (`mt_wifi` đóng, hỗ trợ MT7981/MT7986/MT7987) lẫn `master` Kernel 6.18 (`mt76` + PPE HNAT mở cho các dòng MT7988 / OpenWrt One / Wi-Fi 7).

---

## 🧭 Chọn Nhanh Bản ROM Phù Hợp

- **Router Qualcomm Wi-Fi 7 IPQ95xx / IPQ53xx (Xiaomi BE7000/BE10000, GL.iNet Flint 3 GL-BE9300, JDCloud BE6500/ER2, Askey SBE1V1K, Linksys LN6001, 8devices Kiwi-DVK):**
  - Chọn nhánh **`qualcommbe-wifi7`** (Kernel 6.18 + **Qualcomm PPE Hardware Offload** + `ath12k` Wi-Fi 7 `backports-7.2`, hỗ trợ cả `Không PassWall` và `Có PassWall 2`).
- **Router Qualcomm IPQ50xx Full-NSS / IPQ60xx / IPQ807x (Linksys MX2000/MX5500/MX6200, GL-B3000, Xiaomi AX6000/AX3600/AX9000, Redmi AX5400, JDC AX6600, Swaiot S10-SKY...):**
  - Chọn nhánh **`qualcomm-nss-25.12`** (Kernel 6.12 + **Full-NSS 12.5**, nhẹ CPU, NAT/PPPoE tốc độ cao, hỗ trợ cả biến thể `Không PassWall` và `Có PassWall 2`). *(Hai nhánh `master` / `master-passwall` build ma trận Filogic + MT7622 + IPQ50xx thường + MT7621 + IPQ40xx + Airoha EN7523 + x86-64).*
- **Router MediaTek Filogic (ASUS TUF-AX4200/AX6000, Viettel NR3053/32X6, Cudy, Xiaomi AX3000T/Redmi AX6000, MT7987...):**
  - Đa số máy **MT7981 / MT7986 / MT7987** cần **`mt_wifi` + HNAT/WED** 👉 chọn **`filogic-wed-25.12`** (Kernel 6.12).
  - Các dòng **MT7988 / OpenWrt One / `mt76` Kernel 6.18** 👉 chọn **`master`** hoặc **`master-passwall`**.

### 📊 Bảng Tra Cứu Nhanh 8 Dòng Router Phổ Biến

| Model Router | Nhánh / Kênh Khuyên Dùng | Profile ID (`Ctrl+F`) | Lưu Ý Flash Guard & Phân Vùng |
| :--- | :--- | :--- | :--- |
| **JDCloud AX6600 (`RE-CS-02`)** | `qualcomm-nss-25.12` (Full-NSS) | `jdcloud_re-cs-02` | Tắt *Keep settings* khi đổi từ non-NSS sang Full-NSS |
| **Viettel / SDMC NR3053** | `filogic-wed-25.12` (`mt_wifi` + HNAT/WED) | `sdmc_mt3053` *(U-Boot gốc)* / `viettel_nr3053` *(U-BootMod)* | `sdmc_mt3053` PassWall2 dùng `sysupgrade.bin` |
| **Viettel 32X6 (`256M/128M`)** | `filogic-wed-25.12` (`mt_wifi` + HNAT/WED) | `viettel_32x6` (`.itb`) | Phải cài U-BootMod 32X6; **không** nạp nhầm ảnh NR3053 |
| **ASUS TUF-AX4200 / AX6000** | `filogic-wed-25.12` (`MT7986`) | `asus_tuf-ax4200` / `asus_tuf-ax6000` | Không *Keep settings* khi đổi `mt76` ↔ `mt_wifi` |
| **Xiaomi BE7000 / BE6500 (`IPQ95xx` / `IPQ53xx`)** | `qualcommbe-wifi7` | `xiaomi_be7000` / `xiaomi_be6500` | Chỉ có bản **NoPassWall** (giới hạn 40 MiB SMEM) |
| **P&W R619AC (`IPQ40xx`)** | `master` / `master-passwall` | `p2w_r619ac-128m` / `p2w_r619ac-64m` | Bản `64m` chỉ có trên `master` (NoPassWall) |
| **Viettel vAP-120WD (`MT7621`)** | `master` *(chỉ NoPassWall)* | `viettel_vap-120wd` | Loại khỏi `master-passwall` để tránh OOM RAM 128MB |
| **NanoPi R4S / R6S (`Rockchip`)** | `rockchip` | `friendlyarm_nanopi-r4s` / `-r6s` | Giải nén `.img.gz` ghi thẻ/eMMC hoặc nâng cấp `.img.gz` |

## ⚠️ Quy Tắc Flash An Toàn
1. **Không tích *Keep settings*** khi chuyển giữa bản **Full-NSS** ↔ **Không NSS**, giữa **`mt_wifi`** ↔ **`mt76`**, hoặc giữa các thế hệ Kernel (`6.12` ↔ `6.18`).
2. Kiểm tra mã toàn vẹn **`sha256sums`** kèm trong Release trước khi nạp firmware.
3. Tên file chuẩn hóa sẵn theo cấu trúc: `Doanduy-<PhiênBản>-<PassWall|NoPassWall>-<target>-<model>-<sysupgrade|factory>.<bin|itb|ubi|img.gz>`.

## LuCI Builder và lịch sử ROM

- [Builder](https://doanduy09.github.io/Duydoan-IPQ-MDT/luci-builder/) lưu danh sách gói theo thiết bị và nhánh trên trình duyệt. Kiểm tra các cảnh báo về DNS, SMB và proxy trước khi gửi.
- Dung lượng dự kiến cộng kích thước sysupgrade Thuần với ước tính các gói. Phụ thuộc và độ nén có thể làm kết quả thay đổi. Giới hạn tham khảo lấy từ IMAGE_SIZE khai báo trực tiếp trong tệp .mk của Master. Khi thiếu dữ liệu, hãy kiểm tra tài liệu đúng phiên bản máy.
- ROM tùy chỉnh là bản thử nghiệm và được công khai. Issue của chủ kho cũng công khai IP và hostname nếu điền. Tránh đưa thông tin nhạy cảm vào bản build. Chỉ mục Catalog mới chỉ ghi cờ tùy chỉnh mạng. Dữ liệu cũ có thể thiếu nhánh hoặc mã lần chạy.
- [Trạng thái](https://doanduy09.github.io/Duydoan-IPQ-MDT/luci-builder/status.html) kiểm tra kết nối ngay trên trình duyệt. Nếu relay lỗi, kiểm tra GitHub Actions trước khi dùng CLI hoặc token để tránh gửi trùng. Đường dự phòng vẫn cần GitHub Actions.
- Nhãn Stable cần tiêu đề phát hành bắt đầu bằng [Stable] và không phải bản phát hành thử. Hardware Verified cần báo cáo thử thực tế gắn với SHA-256 của tệp. Luôn đối chiếu mã băm và đúng bố cục phân vùng trước khi nạp.

## Chọn trình quản lý modem

Trong [LuCI Builder](https://doanduy09.github.io/Duydoan-IPQ-MDT/luci-builder/), chọn thiết bị, nhánh và trình quản lý. DoanDuy giữ đường build nhanh hiện tại. Chọn không cài trình quản lý (`none`) hoặc build từ mã nguồn cho DoanDuy (`doanduy`) sẽ dùng workflow [MDT modem selection](https://github.com/Doanduy09/Duydoan-IPQ-MDT/actions/workflows/modem-source.yml).

- Dùng tài khoản có quyền chạy workflow trên master. Sao chép lệnh GitHub CLI trong Builder hoặc nhập đúng các trường vào Run workflow. Chạy `defconfig_only` trước để kiểm tra lựa chọn gói và giới hạn flash. Chọn `build` để biên dịch một thiết bị. Tải tệp kèm SHA256SUMS, manifest và build.json tại Artifacts trong 3 ngày. Không tự phát hành hay cập nhật OTA.
- Phiên bản mã nguồn được cố định theo 6 nhánh trong [modem_source.py](.github/scripts/modem_source.py). Chỉ các target master có tùy chọn `master-passwall`. Gói, IP LAN và hostname của ImageBuilder không áp dụng cho workflow này.
- Chế độ `none` không cài bộ Mesh, OTA, Multi-WAN và kiểm soát truy cập đi kèm gói DoanDuy, nhưng vẫn giữ các driver và công cụ mạng nền cần thiết cho thiết bị.
