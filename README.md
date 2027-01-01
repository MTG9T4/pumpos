<div align="center">

<img src="docs/logo.svg" width="96" alt="The PumpOS logo: a power button with a capsule for its bar">

# PumpOS 1.2

### The first operating system built for pump.fun

Your computer was made for meetings. This one was made for the trenches.

<!-- FILM: once the repo is public, drop docs/pumpos-film.mp4 into the GitHub editor here to get a real player with sound -->
[![Five moments from the PumpOS film](docs/film.gif)](docs/pumpos-film.mp4?raw=true)

**[⬇ Download PumpOS](../../releases/latest)** &nbsp;·&nbsp; **[▶ Get the full film](docs/pumpos-film.mp4?raw=true)** (1:43, with sound, 9 MB)

Free. Open source. Boots from a USB stick in front of whatever you run now.

</div>

## CA

```
8sXX2spQsTpHcVtMPSSDAgQDq9gd5CZBRtCYGkGxpump
```

**[The PumpOS coin on pump.fun](https://pump.fun/coin/8sXX2spQsTpHcVtMPSSDAgQDq9gd5CZBRtCYGkGxpump)**. This is the only one. Any other "PumpOS" CA is a vamp. PumpOS stays free with or without the coin.

## Why switch

You copy a CA. Windows does nothing. You open a tab, paste it, wait, open a second tab to check the dev, and by then the candle is gone.

**On PumpOS you copy it and you already know.** The coin pops up in the corner with its market cap, its chart and its checks. You haven't opened anything.

![A copied contract address opens the coin](docs/copied-ca.png)

| On a normal computer | On PumpOS |
|---|---|
| Copy a CA, open three tabs, paste it three times | Copy a CA. Done |
| Flip through six tabs to see which one moved | The three biggest moves sit still next to the ticker |
| Scroll back through chat to find that CA | Super, then F2. Your last looks and your notes |
| Find out it was a vamp after you aped | It says "Might be a vamp" and shows you the busier one |
| Check your bags when you remember | Your bags are on the desktop, and a fast dump sets off an alarm |
| Hear about a bond from someone else's callout | A notification when it bonds |
| Screenshot, crop, type, post | Super+C makes the callout card |
| A new tab shows you the news | A new tab shows you pump.fun |

## What you get

### DYOR in one copy

Copy a CA in Telegram, Discord, X or a text file. Can the dev mint more? Can they freeze wallets? What do the top 10 wallets hold, and what does the dev hold? It's on your screen, with the last hour's chart, the bonding curve and what you hold of it. If a check has no data, it says Unknown instead of looking safe.

Keep the panel open. You get a new quote every 10 seconds, with the price, pool or curve, and buys and sells in the last five minutes. Those are trades. One wallet can make plenty. The checks run again every 45 seconds. If the dev went from 8% to 1%, both numbers stay up while the panel is open.

The times say when the answers came in. The sites can be behind. After 25 seconds without a quote the panel says Unknown. A failed check does too. The chart and the vamp check are from when you opened it. The chart site refuses after a few quick coins, so a chart can turn up a little later. The curve is an estimate for SOL pairs.

Someone sends a cheaper copy of a running coin? Caught.

![A copied vamp is flagged, with the busier coin next to it](docs/vamp.png)

### Didn't I see this one already?

Press Super, then F2 for **Seen**. Pick a coin with the arrows and Enter. Or paste a message with one CA into search. The panel shows how long ago you first saw that CA and the price move since then, if it's still the same pool. Two coins with the same ticker get two records.

Hit **Note**, type why you care and press Enter. To delete it, hit **Clear**, then **Save**. Notes stay on this computer, separate from callouts. There's room for 100, 120 characters each. Never put keys or seed phrases there.

Seen remembers the last 40 coins you opened and got a pool for. Turning off Live prices or ending the session clears that list. Notes stick around. A first look isn't a buy.

### Which tab just dumped?

**Moves** sits next to Runners. It shows the three biggest price moves either way across Watch, Bags and the last eight coins you opened in the past five minutes. Click one, or press Super, then F3 for up to eight. PumpOS can't see your browser tabs.

![Moves next to the ticker, and the full list](docs/moves.png)

Each move says how many seconds it covers, up to 65. It needs two prices from the same pool. Long gaps and old prices drop out. Hover for the CA and quote age. Watch shows the same short move when it has one, otherwise the hour. Search results are a snapshot. Press the function key again to refresh the list.

### An alarm for your bags

Paste a public wallet address and your bags sit on the desktop with live prices. If a coin you hold or watch drops 30% in 30 seconds, an alert stays up. It can still ring again if the price halves or the pool loses 40% in three minutes. Just looking at a coin doesn't turn on alarms.

It's a second pair of eyes, not a shield: [what the alarm can and can't do](#what-the-alarm-can-and-cant-do).

### Fresh launches and live bonds

PumpOS listens to pump.fun launches all day. The Fresh tab shows up to eight getting traded, with their age and how far they are on the curve.

Click **Bonded**, or press Super, then F4 for the last 20. For three minutes the percentage is the move from the first price PumpOS saw in that PumpSwap pool. The first price can come well after the bond. The two ages are the first and latest quotes. If the quote gets old or the pool changes, you get the first cap with its age and the move says Unknown.

Bond pings are ten seconds apart. A queued ping needs a quote no more than five seconds old. PumpOS skips missing quotes, coins already below half the estimated bonding cap in SOL (below $10K without a SOL quote), and coins down half from the first price. Bursts can crowd out pings. A coin can still crash after you hear one.

### Callouts that look like callouts

Copy a CA, press Super+C, type one line. You get a card with the numbers and the time the quote came in, copied and ready to paste on the coin page. If you took more than 25 seconds, it gets a fresh quote first. PumpOS saves the market cap of your first call, so your next card shows how many x it did.

![A callout card](docs/callout.png)

### One key to the coin

Super+B opens the last coin you copied on pump.fun. The browser is already waiting: in our test the coin page took 0.4 seconds instead of 1.7. That needs 6 GB of memory or more.

### Coins as apps

Press Pin and the coin gets its own icon on your desktop. Press Watch and you get a ping each time it moves 25%, or when it reaches the market cap you choose.

### It speaks trenches

![The More menu](docs/more.png)

Jeet out to log out. Touch grass to shut down. `pump gm` in the terminal.

| PumpOS says | It means |
|---|---|
| Runners, Fresh | trending coins, new launches people are buying |
| Might be a vamp | a busier coin has the same ticker. The busier one is usually the original, not always |
| Ape page | the coin's page on pump.fun. Nothing is bought until you buy it there |
| Is getting jeeted | the price is falling fast |
| Might be a rug | the money is leaving the pool |
| Fade | stop watching a coin |
| AFK, Jeet out, Touch grass | lock, log out, shut down |

The safety checks, the wallet warnings and the installer stay in plain words.

### And a terminal that knows what a runner is

![The pump command](docs/terminal.png)

```
pump runners         coins people are aping this hour
pump dyor <CA>       price, market cap and safety checks
pump vamps <ticker>  coins using that ticker, busiest first
pump bags <address>  what a public wallet address holds
pump calls           your callouts: bangers and rekts
pump get <app>       install software
pump jeet <app>      remove software
pump cook            update the whole system
```

It also makes coin art: right-click any picture for a 1000x1000 coin image or a 1500x500 banner.

## It's still a real computer

![The PumpOS desktop](docs/desktop.png)

Under the green is [Debian 13](https://www.debian.org), one of the oldest and most trusted Linux systems. Firefox, files, documents, video and thousands of free apps all work. Security updates install themselves. You can encrypt it with one tick.

- **No wallet, no keys.** PumpOS never asks for a seed phrase or a private key. It can look at a public address. It can't touch it.
- **No account, no tracking by us.** [Everything that leaves your computer](#what-leaves-your-computer) is in one table, and one switch turns the live data off.
- **Trying it changes nothing.** It runs from the USB stick. Your disk stays as it is until you choose to install.
- **All the code is here.** Read it, build it yourself, change it.

## Keys

| Key | Opens |
|---|---|
| Super (the Windows key) | Search |
| In search, F2 / F3 / F4 | Seen / Moves / Bonded. Arrows to pick, Enter to open |
| In a coin panel opened from search | Tab to a button, Space to press it, Esc to close |
| Super+A | Apps |
| Super+C | Callout card for the last CA you copied |
| Super+B | The last coin you copied, on pump.fun |
| Super+Left, Super+Right | Snap a window to half the screen |
| Super+T | Terminal |
| Super+E | Files |

## Try it

1. Download the ISO from [Releases](../../releases/latest) and compare its SHA-256 with `SHA256SUMS`.
2. Write it to a USB stick of 4 GB or more with [balenaEtcher](https://etcher.balena.io) or [Rufus](https://rufus.ie). This erases the stick.
3. Restart the computer from the stick. Nothing on your disk changes until you run **Install PumpOS**.

If Debian is already on the computer, give PumpOS its own disk or back up first. They share one boot folder, and PumpOS replaces what is in it, after making a copy.

It needs a 64-bit Intel or AMD processor and 4 GB of memory. 8 GB is better if you keep many tabs open. Secure Boot can stay on. It doesn't run on Apple Silicon Macs or phones. The live user is `degen` and its password is `live`.

In a virtual machine, give it 4 GB of memory and 2 processors.

## What the alarm can and can't do

It asks for prices every 10 seconds and needs the internet and DexScreener to answer, so a fast rug can beat it. Bags have to show up in the wallet check first. That runs every 45 seconds and looks for bags worth $1 or more with trading volume and at least $500 in the pool. The pool alarm needs a pool that held at least $1,000. Each coin rings at most once per ten minutes for each kind of drop. With more than 150 coins, they take turns. A move between polls can be missed.

Callout records are only on your computer, so a card is your word, not proof.

## Your wallet

PumpOS has no wallet and never asks for a seed phrase or a private key. If a window in PumpOS asks for one, it is fake. Install your wallet extension yourself, from its official page.

If you paste a private key or seed phrase into search or Bags by mistake, PumpOS tries to catch it: it clears the box and doesn't send or save it. It knows the usual forms, such as 64-byte keys, key files and phrases of 12 words or more. It can't catch everything. A bare 32-byte seed looks exactly like a public address, for example. So never paste secrets anywhere.

For real trading, install PumpOS and tick **Encrypt system**. The live stick forgets everything when you turn it off, and its password is public.

With **Encrypt system**, everything is encrypted except the small boot partition, which holds no personal files and no key.

The firewall refuses connections that come from outside. Debian's security updates install themselves. PumpOS's own shell does not update itself yet, so watch the releases page.

## What leaves your computer

There is no account and no tracking by us. PumpOS calls these public services:

| Service | What it gets | When |
|---|---|---|
| GeckoTerminal | coin pool addresses for charts | trending pools every minute, chart on open |
| DexScreener | copied and opened CAs, tickers for vamp checks, words you search for, watched coins, wallet holdings and coins in your calls | on lookup, on a card refresh, on `pump calls`, every 45 seconds for Bags and every 10 seconds for Watch and bag alarms |
| DexScreener | open coin, last eight opened in five minutes and up to 20 recent bonds for three minutes | one shared batch every 10 seconds while there's anything to check |
| DexScreener | new launches and migrations from PumpPortal | up to 90 launches every 20 seconds, up to five tries to find a new pool and one more lookup if a queued ping needs a fresh quote |
| Solana's public RPC | public addresses you add or look up | every 45 seconds for saved addresses and when you run `pump bags` |
| RugCheck | a coin address | when a coin opens and every 45 seconds while its panel stays open |
| PumpPortal | nothing about you | stays connected, for launches and bonding alerts |
| Picture servers of GeckoTerminal, CoinGecko and DexScreener | which coin pictures you load | when a coin is shown |
| pump.fun | what any website sees | when Firefox opens, which is at login on computers with 6 GB of memory or more |
| Debian | which packages you install or update | daily, and when you install software |

Like any website, they see your IP address. Together, DexScreener and the RPC could work out which coins belong to one person.

**Typing in the search box stays on your computer.** Words go to DexScreener only when you press Enter on "Search coins for ...".

PumpOS reads copied text on your computer and sends it only when it holds exactly one Solana address. A wallet address you copy looks the same as a coin address, so it is looked up too.

**More**, then **Live prices**, turns off coin requests in the desktop and the `pump` command. Firefox and Debian's updates still work. Requests already sent can finish. **Sniff copied CAs** and **Browser locked in** turn off those parts alone. Your public addresses, watchlist, calls and private notes are stored in `~/.config/pumpos`, readable only by you. Delete that folder to forget them.

The checks are facts about a coin, not advice. A coin can pass them all and still go to zero.

## Build it yourself

On Debian 13, as root:

```
bash build.sh
```

Anywhere with Docker:

```
docker run --rm --privileged -v "$PWD":/src -w /src debian:trixie bash build.sh /src/work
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

## Not official, not advice

PumpOS is an independent fan project. It is not affiliated with, sponsored by or endorsed by pump.fun, Debian or Mozilla. The PumpOS artwork was drawn for this project. Coins are risky and most go to zero. Nothing here is financial advice, and PumpOS is free with or without a coin.

## License

The code in this repository is [MIT](LICENSE). The ISO also contains Debian packages, a theme, icons and a font under their own licences. [THIRD-PARTY.md](THIRD-PARTY.md) lists them, what we changed, and where their source code is.
