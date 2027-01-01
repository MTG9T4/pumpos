#!/bin/bash
# Builds the PumpOS ISO. Needs root on Debian 13 (or a privileged debian:trixie container).
# usage: ./build.sh [work dir]      FAST=1 makes a bigger file in less time
set -euo pipefail
VERSION=${PUMPOS_VERSION:-1.2.2}
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-$HERE/work}
GEIST=https://github.com/vercel/geist-font/releases/download/v1.10.0/geist-font-v1.10.0.zip
GEIST_SHA=d1d0044f445342e257e83689207d38c0ebb027906b37f353d31ffb773af13232
ADW=https://github.com/lassekongo83/adw-gtk3/releases/download/v6.5/adw-gtk3v6.5.tar.xz
ADW_SHA=a81780fadfc432be0fc3d89c4ebb41aa28e4f032d42c36f9789c57dd10cfa41c

[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
if ! command -v lb >/dev/null || ! python3 -c 'import PIL' 2>/dev/null || ! command -v rsvg-convert >/dev/null; then
  apt-get update
  apt-get install -y --no-install-recommends live-build ca-certificates xorriso squashfs-tools mtools dosfstools librsvg2-bin \
    python3-pil fontconfig unzip xz-utils curl rsync cpio grub-common grub-efi-amd64-bin grub-pc-bin isolinux syslinux-common
fi

fetch() { # url sha file
  [ -f "$3" ] && echo "$2  $3" | sha256sum -c --quiet 2>/dev/null && return
  curl -fsSL "$1" -o "$3"
  echo "$2  $3" | sha256sum -c --quiet
}
mkdir -p "$WORK/dl" "$WORK/lb"
fetch "$GEIST" "$GEIST_SHA" "$WORK/dl/geist.zip"
fetch "$ADW" "$ADW_SHA" "$WORK/dl/adw.tar.xz"

echo "== files"
INC=$WORK/lb/config/includes.chroot_after_packages
rm -rf "$WORK/lb/config" "$WORK/geist" "$WORK/adw" "$WORK/grub"
mkdir -p "$INC" "$WORK/geist" "$WORK/adw" "$WORK/grub"
rsync -a "$HERE/config/includes/" "$INC/"
unzip -qo "$WORK/dl/geist.zip" -d "$WORK/geist"
tar -xf "$WORK/dl/adw.tar.xz" -C "$WORK/adw"
FONTS=$INC/usr/share/fonts/truetype/geist
mkdir -p "$FONTS"
find "$WORK/geist" -path '*ttf*' -name 'Geist*.ttf' ! -name '*\[*' ! -path '*webfont*' -exec cp {} "$FONTS/" \;
find "$WORK/geist" \( -iname 'OFL*' -o -iname 'LICENSE*' \) -exec cp {} "$FONTS/" \; 
mkdir -p "$HOME/.fonts" && ln -sfn "$FONTS" "$HOME/.fonts/pumpos-geist" && fc-cache -f

# theme = adw-gtk3 (LGPL) + our colours and shapes
T=$INC/usr/share/themes/PumpOS
cp -r "$WORK/adw/adw-gtk3-dark/gtk-3.0" "$T/"
for f in gtk.css gtk-dark.css; do
  [ -f "$T/gtk-3.0/$f" ] && printf '\n' | cat - "$T/colors.css" "$T/pump.css" >> "$T/gtk-3.0/$f"
done
cp "$HERE/LICENSES/adw-gtk3.txt" "$T/COPYING"
printf 'This theme is adw-gtk3 v6.5 by lassekongo83 (LGPL-2.1), from\n%s\nChanged for PumpOS: colors.css and pump.css are appended to gtk.css and gtk-dark.css.\n' "$ADW" > "$T/README"
[ -s "$FONTS/OFL.txt" ] || { echo "E: the font licence is missing"; exit 1; }
mkdir -p "$INC/usr/share/doc/pumpos"
cp "$HERE/LICENSE" "$HERE/THIRD-PARTY.md" "$INC/usr/share/doc/pumpos/"
printf '[Desktop Entry]\nType=X-GNOME-Metatheme\nName=PumpOS\n\n[X-GNOME-Metatheme]\nGtkTheme=PumpOS\nIconTheme=PumpOS\nCursorTheme=Bibata-Modern-Classic\n' > "$T/index.theme"

echo "== pictures"
python3 "$HERE/assets/generate.py" "$INC" "$WORK/grub" "$FONTS"
cp "$HERE/config/grub-theme.txt" "$WORK/grub/theme.txt"
mkdir -p "$INC/usr/share/grub/themes/pumpos"
cp "$WORK/grub/"* "$INC/usr/share/grub/themes/pumpos/"

echo "== image"
cd "$WORK/lb"
lb clean --chroot --binary --stage >/dev/null 2>&1 || true
if [ -n "${FAST:-}" ]; then LEVEL=3; else LEVEL=19; fi
export MKSQUASHFS_OPTIONS="-Xcompression-level $LEVEL"
lb config -d trixie --mode debian --architectures amd64 --archive-areas "main contrib non-free-firmware" \
  --mirror-bootstrap https://deb.debian.org/debian --mirror-binary https://deb.debian.org/debian \
  --security true --updates true --debian-installer none --apt-recommends false --apt-indices false \
  --bootloaders "grub-pc,grub-efi" --uefi-secure-boot enable --binary-images iso-hybrid --memtest none \
  --chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level $LEVEL \
  --linux-packages linux-image --linux-flavours amd64 --firmware-chroot false --firmware-binary false --cache-packages true \
  --iso-application PumpOS --iso-publisher "PumpOS" --iso-volume "PUMPOS" --image-name pumpos --checksums sha256 \
  --bootappend-live "boot=live components quiet splash loglevel=3 username=degen hostname=pumpos"
rsync -a "$HERE/config/package-lists/" config/package-lists/
install -m755 "$HERE/config/hooks/normal/"* config/hooks/normal/
sed -i "s/^VERSION=.*/VERSION=$VERSION/" config/hooks/normal/9000-pumpos.hook.chroot
B=config/bootloaders/grub-pc
mkdir -p "$B"
cp -r /usr/share/live/build/bootloaders/grub-pc/. "$B/"
rm -rf "$B/live-theme"; mkdir "$B/live-theme"
cp "$WORK/grub/"* "$B/live-theme/"
cp "$HERE/config/grub-live.cfg" "$B/grub.cfg"
cat > "$B/theme.cfg" <<'EOT'
set gfxmode=1920x1080,1280x720,1024x768,auto
for f in 18 20 40; do loadfont /boot/grub/live-theme/geist-$f.pf2; done
set color_normal=light-gray/black
set theme=/boot/grub/live-theme/theme.txt
export theme
EOT
sed -i '/play/d; s/gfxmode=800x600/gfxmode=1920x1080,1280x720,1024x768,auto/' "$B/config.cfg"
rm -f ./*.iso
set +e
lb build 2>&1 | tee "$WORK/build.log" | grep --line-buffered -E '^(P|E):|^E '
STATUS=${PIPESTATUS[0]}
set -e
ISO=$(ls pumpos*.iso 2>/dev/null || true)
if [ "$STATUS" != 0 ] || [ ! -f "$ISO" ]; then    # also catches more than one file
  echo "E: the build failed ($STATUS), see $WORK/build.log"; tail -30 "$WORK/build.log"; echo "E: no ISO"; exit 1
fi
NEW=$WORK/out.new    # complete or not at all
rm -rf "$NEW"; mkdir -p "$NEW"
mv "$ISO" "$NEW/PumpOS-$VERSION-amd64.iso"
cp chroot/usr/share/doc/pumpos/PACKAGES.txt "$NEW/PACKAGES.txt"
(cd "$NEW" && sha256sum "PumpOS-$VERSION-amd64.iso" PACKAGES.txt > SHA256SUMS)
rm -rf "$WORK/out"; mv "$NEW" "$WORK/out"
ls -lh "$WORK/out"
