include $(TOPDIR)/rules.mk

LUCI_TITLE:=LuCI support for TurboACC (K6.18 Flow Offload / PPE / WED / BBR)
LUCI_DEPENDS:=+luci-base +kmod-nft-offload +kmod-tcp-bbr
LUCI_PKGARCH:=all
PKG_VERSION:=1.0
PKG_RELEASE:=1

include $(TOPDIR)/feeds/luci/luci.mk

# call BuildPackage - OpenWrt buildroot signature
