#!/bin/sh
# Check and fix only safe mkfs accounting/padding issues before signing an image.
set -eu
image=$1
checker=$2
status=0
"$checker" -pf "$image" || status=$?
case "$status" in 0|1) ;; *) echo "ext4 image failed preen check: $status" >&2; exit "$status";; esac
"$checker" -fn "$image"
