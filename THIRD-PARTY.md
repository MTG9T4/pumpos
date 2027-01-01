# What PumpOS is made of

The code in this repository is MIT. The ISO also contains the work of others, under their own licences.

| Part | Licence | Changed? |
|---|---|---|
| [Debian 13](https://www.debian.org) packages, the kernel included | each package's own, in `/usr/share/doc/<package>/copyright` | No |
| [adw-gtk3](https://github.com/lassekongo83/adw-gtk3) v6.5, the window theme | LGPL-2.1 | Yes: our `colors.css` and `pump.css` are added at the end of its CSS |
| [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme), the icons | GPL-3.0 | Yes: two greens in the folder icons, by the `sed` line in `config/hooks/normal/9000-pumpos.hook.chroot` |
| [Geist](https://github.com/vercel/geist-font) v1.10.0, the font | SIL OFL 1.1 | No |
| [Firefox ESR](https://www.mozilla.org/firefox/), as packaged by Debian | MPL-2.0 | No: only settings and a style sheet are added |

## Source code

`PACKAGES.txt`, next to each ISO on the releases page, lists every Debian package in it with its exact version and the source package it was built from. For each one:

- `apt-get source <package>=<version>` on any Debian or PumpOS system, or
- [snapshot.debian.org](https://snapshot.debian.org), which keeps every version Debian has published.

The modified parts: [adw-gtk3 v6.5 source](https://github.com/lassekongo83/adw-gtk3/tree/v6.5) plus our two CSS files, and Debian's `papirus-icon-theme` source package plus our `sed` line. The font's source is in the [Geist repository](https://github.com/vercel/geist-font/tree/v1.10.0). If any source is ever missing there, open an issue and we provide it for at least three years after that ISO's release.

## Names

PumpOS is an independent remix of Debian. It is not affiliated with, sponsored by or endorsed by pump.fun, Debian or Mozilla. Their names and marks belong to them. Coin names and pictures in the screenshots belong to their makers.
