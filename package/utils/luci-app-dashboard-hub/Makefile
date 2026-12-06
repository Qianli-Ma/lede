include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-dashboard-hub
PKG_VERSION:=2026.10.25
PKG_RELEASE:=5
PKG_LICENSE:=GPL-3.0-only MIT
PKG_BUILD_DEPENDS:=python3/host
PKGARCH:=all

include $(INCLUDE_DIR)/package.mk

define Download/metacubexd
  FILE:=dashboard-metacubexd-28a9589f6239bbafc24e87bbf5e5b4997fe42e59.zip
  URL:=https://github.com/MetaCubeX/metacubexd/archive
  URL_FILE:=28a9589f6239bbafc24e87bbf5e5b4997fe42e59.zip
  HASH:=de2bf0500702b7dea8cfb254358c3871727540993fcaf56e4f909c8493f6eb6f
endef
$(eval $(call Download,metacubexd))

define Download/yacd
  FILE:=dashboard-yacd-4a759007e8887da47d599f88274faa9810feadcc.zip
  URL:=https://github.com/MetaCubeX/Yacd-meta/archive
  URL_FILE:=4a759007e8887da47d599f88274faa9810feadcc.zip
  HASH:=7ef005e420832b804a71e7970d62dde95b26cda59759d6751048bf5b6c4454f3
endef
$(eval $(call Download,yacd))

define Download/razord
  FILE:=dashboard-razord-197d540ef7c0a4842b812e2af86d1c2d76233be3.zip
  URL:=https://github.com/MetaCubeX/Razord-meta/archive
  URL_FILE:=197d540ef7c0a4842b812e2af86d1c2d76233be3.zip
  HASH:=c45d6d1c82cb9ad12d474704300b03cf5b8b91687321895905a8e99e714619a5
endef
$(eval $(call Download,razord))

define Download/zashboard
  FILE:=dashboard-zashboard-v3.29.1.zip
  URL:=https://github.com/Zephyruso/zashboard/releases/download/v3.29.1
  URL_FILE:=dist.zip
  HASH:=4f16cce229e223bd07b5a3daccfbfb8bf349d7335572d412959284ab6c9bab50
endef
$(eval $(call Download,zashboard))

define Package/luci-app-dashboard-hub
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  PKGARCH:=all
  TITLE:=Four pinned Mihomo dashboards for Home and AGC
  DEPENDS:=+luci-base +usign +jsonfilter
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)/root
	$(STAGING_DIR_HOSTPKG)/bin/python3 $(CURDIR)/prepare.py --cache $(DL_DIR) --output $(PKG_BUILD_DIR)/root
	$(CP) ./files/. $(PKG_BUILD_DIR)/root/
	chmod 755 $(PKG_BUILD_DIR)/root/etc/uci-defaults/99zzz-dashboard-hub
endef

define Build/Compile
endef

define Package/luci-app-dashboard-hub/install
	$(CP) $(PKG_BUILD_DIR)/root/. $(1)/
endef

define Package/luci-app-dashboard-hub/postinst
#!/bin/sh
[ -n "$$IPKG_INSTROOT" ] && exit 0
/etc/uci-defaults/99zzz-dashboard-hub && rm -f /etc/uci-defaults/99zzz-dashboard-hub
rm -f /tmp/luci-indexcache*
exit 0
endef

$(eval $(call BuildPackage,luci-app-dashboard-hub))
