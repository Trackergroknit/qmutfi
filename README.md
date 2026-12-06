> 🚀 **free trading signals — daily picks** — [start here](https://194-242-56-10.sslip.io/m/gh)

<p align="center">
  <img src="verse-orbit.svg" alt="VERSE-TRADE banner" width="100%">
</p>

<h1 align="center">VERSE-TRADE</h1>

<p align="center">
  <strong>EN:</strong> Self-hosted trading command center for Star Citizen<br>
  <strong>CZ:</strong> Vlastní obchodní centrum pro Star Citizen
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/version-1.6.0-blue.svg" alt="Version 1.6.0">
  <img src="https://img.shields.io/badge/Docker-ready-2496ED.svg?logo=docker&logoColor=white" alt="Docker ready">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/UI-EN%20%2F%20CZ-red.svg" alt="UI: English / Czech">
</p>

<p align="center">
  <a href="#-english">🇬🇧 English</a> ·
  <a href="#-česky">🇨🇿 Česky</a> ·
  <a href="#-quick-start--rychlá-instalace">🚀 Quick start / Instalace</a> ·
  <a href="#-unraid">🖥️ Unraid</a> ·
  <a href="#️-configuration--konfigurace">⚙️ Configuration / Konfigurace</a> ·
  <a href="#-security--bezpečnost">🔒 Security / Bezpečnost</a>
</p>

---

## ✨ Features / Funkce

| | EN | CZ |
| --- | --- | --- |
| 🛰️ | **Recommended cargo routes** drawn from UEX market data, with alternative sell stations, report age, and split-sale plans | **Doporučené obchodní trasy** z UEX tržních dat, včetně alternativních výkupních stanic, stáří reportů a plánu rozděleného prodeje |
| 🎯 | **Missions and trading sessions** with buy/sell phases and financial checks | **Mise a obchodní relace** s fázemi nákupu a prodeje a finanční kontrolou |
| 💰 | **Capital and seasons** with history and extraordinary income/expenses | **Kapitál a sezóny** s historií a mimořádnými příjmy a výdaji |
| 📦 | **Warehouses and fleet** — stored cargo and a ship catalog | **Sklady a flotila** — uložený náklad a katalog lodí |
| 📡 | **Market Watch** — 24/7 monitoring of trading opportunities | **Market Watch** — hlídání obchodních příležitostí 24/7 |
| 🗞️ | **Datarunner Center** — community price reports alongside your own | **Datarunner Center** — komunitní reporty cen vedle vlastních |
| ♻️ | **Trade Scouting**, plus Salvage, Mining, and Refueling modules | **Trade Scouting** a moduly Salvage, Mining a Refueling |
| 📱 | **PWA with push notifications**, installable on mobile | **PWA s push notifikacemi**, instalovatelná na mobil |

---

## 🇬🇧 English

VERSE-TRADE is a self-hosted command center for Star Citizen trading. It
suggests cargo routes based on [UEX](https://uexcorp.space/) market data and
keeps track of missions and trading sessions, capital and seasons, warehouses,
fleet, Market Watch opportunities, and community Datarunner reports. It also
comes with Trade Scouting (autoload-station scout missions sorted by report
age, with automatic check-off through VERSE Connect), as well as Salvage,
Mining, and Refueling modules.

The interface is available in both Czech and English (switch between CZ/EN in
the corner; the default follows your browser language). This is an unofficial
fan project with no affiliation to Cloud Imperium Games. Because UEX market
data is community-reported, prices and demand may be out of date. Always
double-check in game before committing cargo.

## 🇨🇿 Česky

VERSE-TRADE je vlastní obchodní centrum pro Star Citizen, které si
provozujete sami na svém serveru. Doporučuje obchodní trasy z tržních dat
[UEX](https://uexcorp.space/), sleduje mise a obchodní relace, kapitál
a sezóny, sklady, flotilu, příležitosti v Market Watch a komunitní
Datarunner reporty. Součástí je i Trade Scouting (scout mise po autoload stanicích podle stáří reportu, automatické odškrtávání přes VERSE Connect) a moduly Salvage, Mining a Refueling.

Uživatelské rozhraní je v češtině. Jde o neoficiální fanouškovský projekt,
který není spojený s Cloud Imperium Games. Tržní data z UEX hlásí komunita,
takže ceny a poptávka můžou být zastaralé. Před nákupem nákladu si vždy
ověřte situaci přímo ve hře.

---

## 🚀 Quick start / Rychlá instalace

### Docker Compose (recommended / doporučeno)

```sh
git clone https://github.com/Hondraz/VERSE-TRADE.git
cd VERSE-TRADE
docker compose up -d --build
```

Then open <http://localhost:8090>. On first start the app creates a one-time
setup token in `data/setup-token.txt`. Paste it into the setup form and
create the single owner account (password at least 12 characters).
Registration locks after the owner account is created.

Pak otevřete <http://localhost:8090>. Při prvním spuštění aplikace vytvoří
jednorázový instalační token v `data/setup-token.txt`. Vložte ho do
instalačního formuláře a vytvořte jediný účet vlastníka (heslo aspoň
12 znaků). Po vytvoření účtu se registrace uzamkne.

> 💾 **Data / Data:** The SQLite database, keys and setup token live in
> `./data`, mounted to `/data` in the container. Back up that folder
> regularly; it contains your account, UEX keys and VAPID push keys.
>
> SQLite databáze, klíče a instalační token žijí v `./data`, připojeném do
> kontejneru jako `/data`. Tuto složku pravidelně zálohujte; obsahuje váš
> účet, UEX klíče a VAPID push klíče.

### Without Docker / Bez Dockeru

Requires Python 3.12+. / Vyžaduje Python 3.12+.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
DATA_DIR=./data PORT=8090 .venv/bin/python app.py
```

---

## 🖥️ Unraid

### 🇬🇧 Install on Unraid

1. In Unraid, open **Apps → Settings → Template repositories** and add this
   repository:

   ```text
   https://github.com/Hondraz/VERSE-TRADE
   ```

2. Save the settings, return to **Apps**, search for **VERSE-TRADE**, and
   click **Install**. Alternatively, load the template directly in
   **Docker → Add Container** from this URL:

   ```text
   https://raw.githubusercontent.com/Hondraz/VERSE-TRADE/main/unraid/verse-trade.xml
   ```

3. Check port `8090` and the data path
   `/mnt/user/appdata/verse-trade`, adjust `VAPID_SUBJECT` and
   `COOKIE_SECURE` if needed, then click **Apply**.
4. Open the WebUI at `http://<Unraid-IP>:8090`. Complete first-time setup
   with the one-time token from
   `/mnt/user/appdata/verse-trade/setup-token.txt`.

The image is published automatically as
`ghcr.io/hondraz/verse-trade:latest`, so Unraid can offer container updates
in the usual way. Back up the data folder regularly.

### 🇨🇿 Instalace na Unraid

1. V Unraid otevřete **Apps → Settings → Template repositories** a přidejte
   tento repozitář:

   ```text
   https://github.com/Hondraz/VERSE-TRADE
   ```

2. Uložte nastavení, vraťte se do **Apps**, vyhledejte **VERSE-TRADE**
   a klikněte na **Install**. Případně v **Docker → Add Container** načtěte
   šablonu přímo z URL:

   ```text
   https://raw.githubusercontent.com/Hondraz/VERSE-TRADE/main/unraid/verse-trade.xml
   ```

3. Zkontrolujte port `8090` a datovou cestu
   `/mnt/user/appdata/verse-trade`, případně upravte proměnné
   `VAPID_SUBJECT` a `COOKIE_SECURE`, a klikněte na **Apply**.
4. Otevřete WebUI na `http://<IP-Unraidu>:8090`. První nastavení dokončete
   jednorázovým tokenem ze souboru
   `/mnt/user/appdata/verse-trade/setup-token.txt`.

Image se automaticky publikuje jako
`ghcr.io/hondraz/verse-trade:latest`, takže Unraid bude nabízet aktualizace
kontejneru obvyklým způsobem. Datovou složku pravidelně zálohujte.

---

## 🪟 VERSE Connect for Windows / VERSE Connect pro Windows

🇬🇧 [Download VERSE-Connect.exe](https://github.com/Hondraz/VERSE-Connect/releases/latest/download/VERSE-Connect.exe) — the Windows companion that reads Star Citizen Game.log, detects your ship, location and commodity trades, and advances your mission automatically. Source: [Hondraz/VERSE-Connect](https://github.com/Hondraz/VERSE-Connect).

🇨🇿 [Stáhnout VERSE-Connect.exe](https://github.com/Hondraz/VERSE-Connect/releases/latest/download/VERSE-Connect.exe) — Windows klient, který čte Game.log ze Star Citizen, pozná loď, lokalitu a obchody s komoditami a sám posunuje misi. Zdroják: [Hondraz/VERSE-Connect](https://github.com/Hondraz/VERSE-Connect).

## ⚙️ Configuration / Konfigurace

| Variable / Proměnná | Default / Výchozí | Purpose / Účel |
| --- | --- | --- |
| `PORT` | `8090` | HTTP port inside the container / HTTP port v kontejneru |
| `DATA_DIR` | `/data` | Data directory (database, keys) / Datový adresář (databáze, klíče) |
| `VAPID_SUBJECT` | `https://example.org` | Contact URL or `mailto:` for Web Push; set your own / Kontaktní URL nebo `mailto:` pro Web Push; nastavte vlastní |
| `COOKIE_SECURE` | unset / nenastaveno | Set to `1` to always mark the session cookie `Secure` / `1` = session cookie vždy `Secure` |

Environment variable examples live in [`.env.example`](.env.example), Docker
setup in [`compose.yaml`](compose.yaml), and the Connect client is described
in [`CONNECT.md`](CONNECT.md).

Vzory proměnných jsou v [`.env.example`](.env.example), Docker nastavení
v [`compose.yaml`](compose.yaml). Popis Connect klienta je
v [`CONNECT.md`](CONNECT.md).

**UEX integration is optional.** To import your own Datarunner reports, add
your UEX username, application token and secret key in Settings. Keys are
stored in the local SQLite database and are never returned to the browser.
Only enter them over HTTPS.

**UEX integrace je volitelná.** Pro import vlastních Datarunner reportů
přidejte v Nastavení své UEX uživatelské jméno, aplikační token a tajný
klíč. Klíče se ukládají do lokální SQLite databáze a nikdy se nevracejí do
prohlížeče. Zadávejte je jen přes HTTPS.

### 🌐 Running behind HTTPS / Provoz za HTTPS

Put the app behind a reverse proxy with TLS (for example Nginx Proxy
Manager, Caddy or Traefik) and forward to port 8090. Web Push and PWA
install require a secure context. Do not expose port 8090 directly to the
internet.

Aplikaci postavte za reverzní proxy s TLS (například Nginx Proxy Manager,
Caddy nebo Traefik) a přesměrujte na port 8090. Web Push a instalace PWA
vyžadují zabezpečený kontext. Port 8090 nevystavujte přímo do internetu.

---

## 🧪 Tests / Testy

Backend tests are plain Python scripts:

Backend testy jsou prosté Python skripty:

```sh
for t in test_*.py; do python3 "$t" || break; done
```

Browser tests (`browser_*_test.py`) need Playwright and a running instance.

Browser testy (`browser_*_test.py`) potřebují Playwright a běžící instanci.

---

## 🔒 Security / Bezpečnost

- Single-owner app: Argon2id password hashing, session tokens stored hashed,
  HttpOnly SameSite=Strict cookie, login rate limiting.
- The database contains secrets (UEX keys, VAPID private key). Keep
  `./data` private and out of git; `.gitignore` already excludes it.
- This project has not had an independent security audit.

- Aplikace pro jediného vlastníka: hashování hesel Argon2id, session tokeny
  uložené hashovaně, HttpOnly cookie SameSite=Strict, omezení pokusů
  o přihlášení.
- Databáze obsahuje tajemství (UEX klíče, soukromý VAPID klíč). Složku
  `./data` držte soukromou a mimo git; `.gitignore` ji už vylučuje.
- Projekt neprošel nezávislým bezpečnostním auditem.

---

## 📄 License / Licence

MIT, see [LICENSE](LICENSE). / MIT, viz [LICENSE](LICENSE).

<p align="center">
  <img src="verse-icon.svg" alt="VERSE-TRADE icon" width="64"><br>
  <sub>Unofficial fan project. Star Citizen is a trademark of Cloud Imperium Games.<br>
  Neoficiální fanouškovský projekt. Star Citizen je ochranná známka Cloud Imperium Games.</sub>
</p>


---

### 📡 Daily signals

- free trading signals — daily picks → https://194-242-56-10.sslip.io/m/gh
- [Get the picks →](https://194-242-56-10.sslip.io/m/gh)
