include $(TOPDIR)/rules.mk
include $(INCLUDE_DIR)/kernel.mk

PKG_NAME:=rtl8852cu
PKG_VERSION:=20240510
PKG_RELEASE:=1
PKG_SOURCE_VERSION:=d7f25fe451430bd1f202676821730b35dcd531d2
PKG_SOURCE:=$(PKG_NAME)-$(PKG_SOURCE_VERSION).tar.gz
PKG_SOURCE_URL:=https://codeload.github.com/ajax936/rtl8852cu/tar.gz/
PKG_SOURCE_URL_FILE:=$(PKG_SOURCE_VERSION)
PKG_HASH:=e96c355aefad0e15896be73b57d9433166f17dc114b26420dfa9f9420328ef81
PKG_BUILD_DIR:=$(KERNEL_BUILD_DIR)/$(PKG_NAME)-$(PKG_SOURCE_VERSION)
PKG_LICENSE:=GPL-2.0-only
PKG_LICENSE_FILES:=LICENSE
PKG_BUILD_PARALLEL:=1
STAMP_CONFIGURED_DEPENDS:=$(STAGING_DIR)/usr/include/mac80211-backport/backport/autoconf.h

include $(INCLUDE_DIR)/package.mk

define KernelPackage/rtl8852cu
  SUBMENU:=Wireless Drivers
  TITLE:=Realtek RTL8832CU/RTL8852CU USB Wi-Fi driver
  URL:=https://github.com/ajax936/rtl8852cu
  DEPENDS:=+kmod-usb-core +kmod-cfg80211 +@DRIVER_11N_SUPPORT +@DRIVER_11AC_SUPPORT +@DRIVER_11AX_SUPPORT
  FILES:=$(PKG_BUILD_DIR)/8852cu.ko
  AUTOLOAD:=$(call AutoProbe,8852cu)
endef

NOSTDINC_FLAGS:= \
  $(KERNEL_NOSTDINC_FLAGS) \
  -I$(PKG_BUILD_DIR)/include \
  -I$(STAGING_DIR)/usr/include/mac80211-backport/uapi \
  -I$(STAGING_DIR)/usr/include/mac80211-backport \
  -I$(STAGING_DIR)/usr/include/mac80211/uapi \
  -I$(STAGING_DIR)/usr/include/mac80211 \
  -include backport/autoconf.h \
  -include backport/backport.h

define Build/Prepare
	$(call Build/Prepare/Default)
	rm -f $(PKG_BUILD_DIR)/include/linux/wireless.h
endef

define Build/Compile
	+$(MAKE) $(PKG_JOBS) -C "$(LINUX_DIR)" \
		$(KERNEL_MAKE_FLAGS) \
		M="$(PKG_BUILD_DIR)" \
		DRV_PATH="$(PKG_BUILD_DIR)" \
		NOSTDINC_FLAGS="$(NOSTDINC_FLAGS)" \
		CONFIG_RTL8852CU=m \
		CONFIG_PLATFORM_AUTODETECT=n \
		CONFIG_PLATFORM_I386_PC=y \
		USER_EXTRA_CFLAGS="-DRTW_CFG80211_VERSION_CODE=0x061227" \
		CONFIG_RTW_DEBUG=n \
		CONFIG_RTW_LOG_LEVEL=0 \
		modules
endef

$(eval $(call KernelPackage,rtl8852cu))
