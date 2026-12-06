include $(TOPDIR)/rules.mk

PKG_NAME:=router-data
PKG_VERSION:=1
PKG_RELEASE:=1
PKG_LICENSE:=MIT

include $(INCLUDE_DIR)/package.mk

define Package/router-data
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=Home/AGC automatic SSD data partition
  DEPENDS:=+python3-light +sgdisk +sfdisk +partx-utils +blkid +e2fsprogs +resize2fs +block-mount +flock
endef

define Build/Compile
endef

define Package/router-data/install
	$(INSTALL_DIR) $(1)/usr/sbin $(1)/etc/init.d
	$(INSTALL_BIN) ./files/usr/sbin/router-data $(1)/usr/sbin/router-data
	$(INSTALL_BIN) ./files/etc/init.d/router-data $(1)/etc/init.d/router-data
endef

$(eval $(call BuildPackage,router-data))
