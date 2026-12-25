#ifndef __DISABLE_MTK_WED_ON_SDK_KERNEL_H
#define __DISABLE_MTK_WED_ON_SDK_KERNEL_H

/*
 * SDK patch 999-wed-10 alters struct mtk_wed_device/ops in mtk_wed.h.
 * GCC processes all -D/-U flags before -include headers, so -U on the
 * command line can be undone by autoconf.h/kconfig.h. Undefining here
 * via -include AFTER backport/autoconf.h and backport/backport.h ensures
 * mt76, mt76-connac, and mt7996e compile cleanly in non-WED mode.
 */
#undef CONFIG_NET_MEDIATEK_SOC_WED
#undef CONFIG_NET_MEDIATEK_SOC_WED_MODULE

#endif
