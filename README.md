# PumpOS

A desktop operating system for people who live on pump.fun. You boot it from a USB stick, try it, and install it if you like it.

![The PumpOS desktop](docs/desktop.png)

PumpOS is a fan project. It is not made, endorsed or reviewed by pump.fun. All artwork here was drawn for this project.

## What it does that a normal desktop doesn't

**Copy a CA in any app.** Telegram, Discord, X, a text file. The coin opens in the corner with its market cap and its checks: can the dev mint more, can they freeze wallets, what the top 10 wallets hold, what the dev holds, how many other coins they made.

![A copied contract address opens the coin](docs/copied-ca.png)

The panel also shows the last hour's chart, how far the coin is along the bonding curve, and what you hold of it. If other coins use the same ticker, it says whether you copied the main one or what might be a vamp.

**Your bags, and an alarm.** Paste a public wallet address in the Bags tab. You see what each coin is worth now. If a coin you hold or watch loses 40% of the money in its pool, or half its price, within three minutes, an alert stays on screen until you close it. PumpOS checks every 10 seconds, so a faster rug can still beat it.

**Fresh launches.** PumpOS watches every launch and the Fresh tab lists only the ones people are buying, with their age and place on the curve.

**Bonding alerts.** A notification when a coin bonds, with a button that opens it. The last ones stay in the Bonded tab.

**One key to the coin.** Press Super+B and the last coin you copied opens on pump.fun. On computers with 6 GB of memory or more, the browser waits minimized from login. That took a coin page from 1.7 to 0.4 seconds in our test.

**A watchlist that talks.** Press Watch on any coin. You get a notification each time it moves 25%, and one more at a market cap you choose.

**Callout cards.** Press Super+C after copying a CA. Type your line, and PumpOS draws a card with the live numbers and copies it, ready to paste on the coin page. It saves the market cap of your first call, so the next card shows how many x it did. `pump calls` lists them all, good and bad.

![A callout card](docs/callout.png)

**Coins as apps.** Press Pin and the coin gets its own icon on the desktop and in the app grid.

**Coin art from the right-click menu.** Any picture becomes a 1000x1000 coin image or a 1500x500 banner.

**One search box.** Press Super. Type an app, a ticker or a CA.

The top bar is pump.fun's own menu, with live coins under it. Firefox opens on pump.fun, and so does every new tab.

## It speaks trenches

![The More menu](docs/more.png)

| PumpOS says | It means |
|---|---|
| Runners, Fresh | trending coins, new launches people are buying |
| Might be a vamp | a busier coin has the same ticker |
| Ape page | the coin's page on pump.fun. Nothing is bought until you buy it there |
| Is getting jeeted | the price is falling fast |
| Might be a rug | the money is leaving the pool |
| Fade | stop watching a coin |
| AFK, Jeet out, Touch grass | lock, log out, shut down |

The safety checks, the wallet warnings and the installer stay in plain words.

## In the terminal

```
pump runners         coins people are aping this hour
pump dyor <CA>       price, market cap and safety checks
pump vamps <ticker>  every coin using that ticker, busiest first
pump bags <address>  what a public wallet address holds
pump calls           your callouts: bangers and rekts
pump get <app>       install software
pump jeet <app>      remove software
pump cook            update the whole system
```

## Keys

| Key | Opens |
|---|---|
| Super (the Windows key) | Search |
| Super+A | Apps |
| Super+C | Callout card for the last CA you copied |
| Super+B | The last coin you copied, on pump.fun |
| Super+Left, Super+Right | Snap a window to half the screen |
| Super+T | Terminal |
| Super+E | Files |

## Try it

1. Download the ISO from [Releases](../../releases) and compare its SHA-256 with `SHA256SUMS`.
2. Write it to a USB stick of 4 GB or more with [balenaEtcher](https://etcher.balena.io) or [Rufus](https://rufus.ie). This erases the stick.
3. Restart the computer from the stick. Nothing on your disk changes until you run **Install PumpOS**.

It needs a 64-bit Intel or AMD processor and 4 GB of memory. 8 GB is better if you keep many tabs open. Secure Boot can stay on. It doesn't run on Apple Silicon Macs or phones. The live user is `degen` and its password is `live`.

In a virtual machine, give it 4 GB of memory and 2 processors.

## Your wallet

PumpOS has no wallet and never asks for a seed phrase or a private key. The Bags tab takes a public address, which can only be looked at. If you paste a private key there by mistake, PumpOS refuses it and doesn't save it. If a window in PumpOS asks for one, it is fake. Install your wallet extension yourself, from its official page.

For real trading, install PumpOS and tick **Encrypt system**. The live stick forgets everything when you turn it off, and its password is public.

The firewall is on and lets nothing in. Debian's security updates install themselves.

## What leaves your computer

There is no account and no tracking. The shell calls these public services:

| Service | What it gets | When |
|---|---|---|
| GeckoTerminal | nothing about you, or a coin address | every minute for the ticker, and for a coin's chart |
| DexScreener | coin addresses or your search word | when you copy, search, watch or hold a coin |
| Solana's public RPC | the wallet address you add | every 45 seconds, only if you add one |
| RugCheck | a coin address | when a coin opens |
| PumpPortal | nothing about you | stays connected, for launches and bonding alerts |

Like any website, they see your IP address. PumpOS reads copied text on your computer and sends it only when it holds exactly one Solana address. A wallet address you copy looks the same as a coin address, so it is looked up too. Private keys are longer and never match. You can turn all of this off in the **More** menu.

The checks are facts about a coin, not advice. A coin can pass them all and still go to zero.

## Build it yourself

On Debian 13, as root:

```
./build.sh
```

Anywhere with Docker:

```
docker run --rm --privileged -v "$PWD":/src -w /src debian:trixie ./build.sh /src/work
```

The ISO lands in `work/out`. `FAST=1` builds sooner and makes a bigger file.

| Path | What |
|---|---|
| `config/includes/usr/bin/pump-shell` | top bar, ticker, search, app grid, coin card |
| `config/includes/usr/lib/pumpos/trader.py` | copied CAs, watchlist, bonding, callouts, pins |
| `config/includes/usr/lib/pumpos/pumpfeed.py` | coin data |
| `assets/generate.py` | draws every picture |
| `config/hooks` | turns Debian into PumpOS |

## Under it

[Debian 13](https://www.debian.org), with its kernel, drivers and security updates unchanged. The desktop is Xfce with our own shell on top. The theme starts from [adw-gtk3](https://github.com/lassekongo83/adw-gtk3). The font is [Geist](https://github.com/vercel/geist-font).

## License

The code in this repository is [MIT](LICENSE). The ISO also contains unmodified Debian packages, and each keeps its own license (see `/usr/share/doc` in the system). Their source code is at [deb.debian.org](https://deb.debian.org/debian) and [snapshot.debian.org](https://snapshot.debian.org). pump.fun, Debian and Firefox are trademarks of their owners.
