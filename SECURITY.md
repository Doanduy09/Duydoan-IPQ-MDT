# Security Policy — DoanDuy ImmortalWrt & Wi-Fi 7 Firmware (`Duydoan-IPQ-MDT`)

## Phạm Vi Hỗ Trợ
- **6 nhánh được duy trì:** `master` (SNAPSHOT K6.18), `master-passwall`, `filogic-wed-25.12` (K6.12 `mt_wifi` + HNAT/WED), `qualcomm-nss-25.12` (K6.12 Full-NSS 12.5), `qualcommbe-wifi7` (K6.18 PPE + `ath12k`), và `rockchip` (ARMv8 K6.18).
- Mỗi nhánh có đặc thù kernel/driver riêng (`mt_wifi` đóng nguồn, Qualcomm NSS/PPE firmware blob, `ath12k` backports); chỉ hỗ trợ khắc phục lỗi cấu hình và kernel/driver trong phạm vi nhánh đó.

## Báo Lỗ Hổng & Sự Cố Nạp Ảnh
- **Lỗ hổng bảo mật riêng của bản build / script CI / gói tích hợp:** gửi báo cáo riêng tư qua [GitHub Security Advisories của Duydoan-IPQ-MDT](https://github.com/Doanduy09/Duydoan-IPQ-MDT/security/advisories/new).
- **Lỗi ROM, Wi-Fi, mất mạng hoặc nghi ngờ brick khi flash:** mở Issue bằng mẫu `Bug / Brick Report` kèm đầy đủ: tên model, revision phần cứng, release tag, biến thể (`PassWall`/`NoPassWall`), loại file (`.itb` / `factory` / `sysupgrade`), và trạng thái *Keep settings*.
- **Lỗ hổng lõi OpenWrt / Linux upstream:** có thể đối chiếu thêm tại [OpenWrt Security Documentation](https://openwrt.org/docs/guide-developer/security).
- **Cảnh báo:** Tuyệt đối không đăng công khai tài khoản PPPoE, PIN/PUK SIM, khóa cụm Mesh, mật khẩu Wi-Fi hay token Telegram vào Issue.
