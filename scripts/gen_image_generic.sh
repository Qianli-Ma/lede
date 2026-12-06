#!/bin/sh
# Copyright (C) 2006-2012 OpenWrt.org
set -e -x
if [ $# -lt 5 ] || [ $# -gt 7 ]; then
    echo "SYNTAX: $0 <file> <kernel size> <kernel directory> <rootfs size> <rootfs image> [<align>] [<logical-sector-size>]"
    exit 1
fi

OUTPUT="$1"
KERNELSIZE="$2"
KERNELDIR="$3"
ROOTFSSIZE="$4"
ROOTFSIMAGE="$5"
ALIGN="$6"
LOGICAL_SECTOR_SIZE="${7:-512}"

if [ "$LOGICAL_SECTOR_SIZE" -lt 512 ] || [ $((LOGICAL_SECTOR_SIZE % 512)) -ne 0 ]; then
    echo "Invalid logical sector size: $LOGICAL_SECTOR_SIZE"
    exit 1
fi

rm -f "$OUTPUT"

head=16
sect=63
KERNELPART="${KERNELSIZE}m"
[ -n "$KERNEL_OFFSET" ] && KERNELPART="${KERNELPART}@${KERNEL_OFFSET}k"

# create partition table
if [ -n "$GUID" ] && [ -n "$PURE_GPT" ]; then
    set $(ptgen -o "$OUTPUT" -h $head -s $sect -g -D -t "${KERNELPARTTYPE:-83}" -p "$KERNELPART" -t "${ROOTFSPARTTYPE:-83}" -p "${ROOTFSSIZE}m" ${ALIGN:+-l $ALIGN} -G "$GUID")
    GPT_DISK_SIZE=$((($3 + $4 + 1023) / 1024 + ${GPT_PADDING_KB:-1024}))
    set $(ptgen -o "$OUTPUT" -h $head -s $sect -g -D -d "$GPT_DISK_SIZE" -t "${KERNELPARTTYPE:-83}" -p "$KERNELPART" -t "${ROOTFSPARTTYPE:-83}" -p "${ROOTFSSIZE}m" ${ALIGN:+-l $ALIGN} -G "$GUID")
else
    set $(ptgen -o "$OUTPUT" -h $head -s $sect ${GUID:+-g} -t "${KERNELPARTTYPE:-83}" -p "$KERNELPART" -t "${ROOTFSPARTTYPE:-83}" -p "${ROOTFSSIZE}m" ${ALIGN:+-l $ALIGN} ${SIGNATURE:+-S 0x$SIGNATURE} ${GUID:+-G $GUID})
fi

KERNELOFFSET="$(($1 / 512))"
KERNELSIZE="$2"
ROOTFSOFFSET="$(($3 / 512))"
ROOTFSSIZE="$(($4 / 512))"
ROOTFSOFFSET_ALT="$((ROOTFSOFFSET * (LOGICAL_SECTOR_SIZE / 512)))"

copy_rootfs() {
    COPY_ROOT_OFFSET="$1"
    COPY_ROOT_BLOCK_SECTORS=1
    if [ "$((COPY_ROOT_OFFSET % 128))" -eq 0 ] && [ "$((ROOTFSSIZE % 128))" -eq 0 ]; then
        COPY_ROOT_BLOCK_SECTORS=128
    fi
    # ptgen has just created a fresh image; its root region contains no data.
    # Keep zero-filled space sparse for the non-overlapping 512-byte layout.
    if [ "$LOGICAL_SECTOR_SIZE" -eq 512 ]; then
        if [ -n "$PADDING" ]; then
            COPY_ROOT_END="$(((COPY_ROOT_OFFSET + ROOTFSSIZE) * 512))"
            COPY_OUTPUT_SIZE="$(stat -c%s "$OUTPUT")"
            [ "$COPY_OUTPUT_SIZE" -ge "$COPY_ROOT_END" ] || truncate -s "$COPY_ROOT_END" "$OUTPUT"
        fi
        dd if="$ROOTFSIMAGE" of="$OUTPUT" bs="$((512 * COPY_ROOT_BLOCK_SECTORS))" seek="$((COPY_ROOT_OFFSET / COPY_ROOT_BLOCK_SECTORS))" conv=notrunc,sparse
    else
        [ -n "$PADDING" ] && dd if=/dev/zero of="$OUTPUT" bs="$((512 * COPY_ROOT_BLOCK_SECTORS))" seek="$((COPY_ROOT_OFFSET / COPY_ROOT_BLOCK_SECTORS))" conv=notrunc count="$((ROOTFSSIZE / COPY_ROOT_BLOCK_SECTORS))"
        dd if="$ROOTFSIMAGE" of="$OUTPUT" bs="$((512 * COPY_ROOT_BLOCK_SECTORS))" seek="$((COPY_ROOT_OFFSET / COPY_ROOT_BLOCK_SECTORS))" conv=notrunc
    fi
}
copy_rootfs "$ROOTFSOFFSET"

if [ "$ROOTFSOFFSET_ALT" -ne "$ROOTFSOFFSET" ]; then
    copy_rootfs "$ROOTFSOFFSET_ALT"
fi

if [ -n "$KERNEL_IMAGE" ]; then
    KERNEL_IMAGE_SIZE=$(stat -c%s "$KERNEL_IMAGE")
    if [ "$KERNEL_IMAGE_SIZE" -gt "$KERNELSIZE" ]; then
        echo "Kernel image exceeds configured kernel partition size"
        exit 1
    fi
    dd if="$KERNEL_IMAGE" of="$OUTPUT" bs=512 seek="$KERNELOFFSET" conv=notrunc
elif [ -n "$GUID" ]; then
    [ -n "$PADDING" ] && dd if=/dev/zero of="$OUTPUT" bs=512 seek="$((ROOTFSOFFSET + ROOTFSSIZE))" conv=notrunc count="$sect"
    mkfs.fat ${FAT_TYPE:+-F "$FAT_TYPE"} -n kernel -C "$OUTPUT.kernel" -S 512 "$((KERNELSIZE / 1024))"
    mcopy -s -i "$OUTPUT.kernel" "$KERNELDIR"/* ::/
else
    make_ext4fs -J -L kernel -l "$KERNELSIZE" "$OUTPUT.kernel" "$KERNELDIR"
fi
if [ -z "$KERNEL_IMAGE" ]; then
    dd if="$OUTPUT.kernel" of="$OUTPUT" bs=512 seek="$KERNELOFFSET" conv=notrunc
    rm -f "$OUTPUT.kernel"
fi
