# VERSE-TRADE — Přehled verzí / Release history

Chronologický přehled verzí 1.1.2 až 1.6.0. Verze do 1.5.7 vznikaly jako
soukromá aplikace; verze 1.6.0 je první veřejné open source vydání.
Popisy vycházejí z původních poznámek k jednotlivým verzím a jsou
zkrácené — podrobnosti o testování a omezeních jednotlivých vydání zde
nejsou uvedeny.

A chronological overview of versions 1.1.2 through 1.6.0. Versions up to
1.5.7 were developed as a private application; version 1.6.0 is the first
public open source release. The descriptions are condensed from the
original per-version notes; testing details and per-release limitations
are not reproduced here.

---

## 1.1.2 — Adaptive Risk

**CZ**

- Riziko výkupu vychází z poměru odhadované poptávky k nákladu a ze stáří
  záznamu; velká rezerva zmírňuje penalizaci stáří. Skóre není
  pravděpodobnost.
- Riziko nákupu se počítá samostatně a přispívá 30 % do celkového skóre;
  penalizuje chybějící záložní výkupy a vysoký podíl kapitálu.
- Neznámá či nedostatečná kapacita, plný sklad, nedostupný výkup nebo
  data stará alespoň 12 h zůstávají kritickým rizikem.
- Tabulka tras nově zobrazuje poměr výkupní rezervy, počet nezávislých
  záložních míst a samostatné skóre výkupu.

**EN**

- Sell risk is based on the ratio of estimated demand to cargo size and
  on record age; a large reserve softens the age penalty. The score is
  not a probability.
- Buy risk is calculated separately and contributes 30 % to the overall
  score; it penalizes missing backup sell stations and a high share of
  capital at stake.
- Unknown or insufficient capacity, a full warehouse, unavailable buyback
  or data at least 12 hours old remain critical risk.
- The route table now shows the buyback reserve ratio, the number of
  independent backup locations and a separate sell score.

## 1.2.0 — Connected Trading

**CZ**

- **Opportunity Radar 24/7:** serverový worker přibližně každých 60 s
  hlídá mimořádné obchodní příležitosti i bez aktivní relace, s
  nastavitelným prahem a deduplikací upozornění.
- **Market Watch:** ukládání pozorovaných tržních vstupů a agregovaných
  vzorků radaru po 30 dní, graf zisku na stránce Radar.
- **Web Push** upozornění (radar, obnovený výkup ve skladu, LIVE mise) i
  při zavřené aplikaci.
- Trasy se zobrazují jako karty místo široké tabulky; po vyúčtování mise
  se nabízejí navazující trasy z poslední potvrzené lokality (Trading
  Loops / Travel).
- Sklady s odděleným vyhledáváním stanice a komodity; Fleet Manager s
  evidencí komponent lodí.
- Účet jediného vlastníka (Argon2id, jednorázový instalační token,
  uzamčená registrace) a ověření RSI profilu přes kód v Short Bio.
- Náklady na palivo už nevstupují do plánovaného zisku ani do zisku
  sezóny.

**EN**

- **Opportunity Radar 24/7:** a server worker checks roughly every 60 s
  for exceptional trading opportunities even without an active session,
  with a configurable threshold and alert deduplication.
- **Market Watch:** observed market inputs and aggregated radar samples
  are kept for 30 days, with a profit chart on the Radar page.
- **Web Push** notifications (radar, restored warehouse buyback, LIVE
  mission) even when the app is closed.
- Routes are shown as cards instead of a wide table; after a mission is
  settled, follow-up routes from the last confirmed location are offered
  (Trading Loops / Travel).
- Warehouses with separate station and commodity search; a Fleet Manager
  tracking ship components.
- A single-owner account (Argon2id, one-time setup token, locked
  registration) and RSI profile verification via a code in the Short Bio.
- Fuel costs no longer count into planned profit or season profit.

## 1.2.1 — Command Center

**CZ**

- Nový desktopový dashboard: postranní navigace, plná šířka okna,
  finanční graf, radar a obchodní karty.
- Stáří nákupního i prodejního údaje je vidět přímo na každé obchodní
  kartě a obnovuje se průběžně.
- Tiché obnovení karet na místě bez animace, se zachováním otevřených
  podrobností a rozepsaných vstupů.
- Výběr počáteční lokality při zahájení relace či první mise;
  mezisystémové trasy včetně volby „Pouze mezi systémy“.
- Mobilní VERSE Companion (Mise, Oznámení, Nastavení) a Flight Report
  se schematickou mapou a exportem PNG 3840 × 2160.

**EN**

- New desktop dashboard: side navigation, full window width, a finance
  chart, radar and route cards.
- The age of both buy and sell data is shown directly on each route card
  and updates continuously.
- Cards refresh silently in place without animation, preserving open
  details and in-progress inputs.
- Starting-location picker when beginning a session or the first mission;
  cross-system routes including an "inter-system only" option.
- Mobile VERSE Companion (Mission, Notifications, Settings) and a Flight
  Report with a schematic map and 3840 × 2160 PNG export.

## 1.2.2 — Market Visibility

**CZ**

- Na každé obchodní kartě je přímo pod stanicí zásoba k nákupu a odhad
  výkupu v SCU, oddělené od plánovaného množství.
- Případný lokální odhad po transakci je označen; chybějící údaje nejsou
  vydávány za nulu.
- Beze změn pravidel obchodování a databázového schématu.

**EN**

- Each route card shows buy stock and estimated buyback in SCU directly
  under the station, separate from the planned quantity.
- Any local post-transaction estimate is marked as such; missing data is
  not presented as zero.
- No changes to trading rules or the database schema.

## 1.3.0 — Profit Intelligence

**CZ**

- **Kombinované obchodování:** tři režimy nákladu (jedna komodita,
  kombinovaný náklad, oba režimy); plánovač vybírá 2–3 komodity se
  společným nákupním a prodejním terminálem, částečný prodej a
  přesměrování nákladu jsou podporovány.
- **Market Observer:** sběr surových tržních záznamů všech terminálů ve
  Stantonu, Pyru a Nyxu, historie až 90 dní, oddělení podle herní verze
  a historický backtest bez využití budoucích dat.
- **Profit Engine / Adaptive Risk 2.0:** oddělená výnosnost a
  důvěryhodnost, stresový zisk/h, Smart Cargo, Exit Strategy se záložními
  výkupy a orientační Trade Chain až 3 obchodů.
- Radar 24/7 používá konzervativní zisk a podporuje zvolený režim
  nákladu; Flight Report získal analýzu času a plánované vs. skutečné
  marže.

**EN**

- **Combined trading:** three cargo modes (single commodity, combined
  cargo, both); the planner picks 2–3 commodities sharing buy and sell
  terminals, with partial sales and cargo redirection supported.
- **Market Observer:** collects raw market records for all terminals in
  Stanton, Pyro and Nyx, keeps up to 90 days of history, separates data
  by game version and runs a historical backtest without using future
  data.
- **Profit Engine / Adaptive Risk 2.0:** profitability and confidence
  separated, stress profit/h, Smart Cargo, Exit Strategy with backup
  buybacks and an indicative Trade Chain of up to 3 trades.
- The 24/7 Radar uses conservative profit and supports the selected cargo
  mode; the Flight Report gained time analysis and planned vs. actual
  margin.

## 1.4.0 — Visual Overhaul

**CZ**

- Kompaktní obchodní karty s dynamickými sloupci, zásobou/výkupem,
  stářím reportů a vysvětlením rizika; kombinované karty mají řádky pro
  každou komoditu.
- Nový vizuální systém: lokální orbitální pozadí, přechody obrazovek,
  animované zvýraznění změn hodnot a skeleton načítání; respektuje
  `prefers-reduced-motion`.
- Mobilní PWA má navíc záložku Obchody.
- Risk Analysis odděluje důvěru dat, nákup, výkup, zálohy, podíl kapitálu
  a expozici při neprodeji; varování, pokud mají všechny výsledky vysoké
  riziko nebo nízkou důvěru.

**EN**

- Compact route cards with dynamic columns, stock/buyback, report age and
  a risk explanation; combined cards have a row per commodity.
- A new visual system: local orbital background, screen transitions,
  animated value-change highlights and loading skeletons; respects
  `prefers-reduced-motion`.
- The mobile PWA gained a Trades tab.
- Risk Analysis separates data confidence, buy, sell, backups, capital
  share and unsold-cargo exposure; a warning appears when all results
  are high risk or low confidence.

## 1.4.1 — Live Market Fix

**CZ**

- Vlastní i komunitní reporty ve stavech pending, under_review, approved
  a consolidated vstupují do živého trhu bez čekání na moderaci; vyhrává
  novější pozorování.
- Kontroly reportů se zpracovávají po jednotlivých odpovědích; dříve
  importované reporty se uchovávají 7 dní.
- Čerstvé ceny a zásoby se započítají okamžitě; hlášená zásoba obchodníka
  se nezaměňuje za výkupní kapacitu.
- Čekající pozorování se ukládají do historie jako provizorní a po
  schválení se povýší.

**EN**

- Own and community reports in pending, under_review, approved and
  consolidated states enter the live market without waiting for
  moderation; the newest observation wins.
- Report checks are applied per response; previously imported reports
  are kept for 7 days.
- Fresh prices and stock counts apply immediately; reported trader stock
  is not confused with buyback capacity.
- Pending observations are stored in history as provisional and promoted
  once approved.

## 1.4.2 — Fresh Route Priority

**CZ**

- Vlastní reporty se kontrolují první a interval po cyklu se zkrátil na
  15 s; reporty se zapracují po jednotlivých odpovědích.
- Řazení doporučení podle čerstvosti obou stanic (pod 3 h / 6 h / 12 h),
  v každé třídě má čerstvý vlastní report přednost.
- Nový prodejní report aktualizuje cenu a stav, ale nevymýšlí přesnou
  poptávku; neznámý výkup se zobrazí jako příležitost k ověření.
- Opraveno přeskupování karet při živé aktualizaci bez ztráty otevřených
  detailů; Datarunner ukazuje, které reporty vstoupily do trhu.

**EN**

- Own reports are checked first and the post-cycle interval dropped to
  15 s; reports are applied per response.
- Recommendations are ranked by freshness of both stations (under 3 h /
  6 h / 12 h), with a fresh own report preferred within each class.
- A new sell report updates price and status without inventing exact
  demand; unknown buyback is shown as an opportunity to verify.
- Fixed card reordering during live updates without losing open details;
  Datarunner shows which reports entered the market.

## 1.4.3 — Unified Market

**CZ**

- Jeden seznam obchodních karet; vlastní a komunitní reporty mají stejná
  pravidla, novější data mají přednost.
- Čerstvá prodejní cena i stav se použijí okamžitě; při neznámém množství
  vychází plánované SCU z nákupu, kapitálu a kapacity lodi a zisk je
  označen jako potenciální.
- Riziko podle posledního hlášení, rezervy, alternativ a kapitálu;
  řazení podle zisku/h nebo zisku s plynulou vahou čerstvosti.

**EN**

- A single list of route cards; own and community reports follow the
  same rules, with newer data taking precedence.
- Fresh sell price and status apply immediately; with unknown quantity,
  planned SCU derives from the purchase, capital and ship capacity, and
  profit is marked as potential.
- Risk follows the latest report, reserve, alternatives and capital;
  ranking by profit/h or profit with a smooth freshness weight.

## 1.4.4 — Market Capacity

**CZ**

- Nová databáze historických kapacit skladu podle herní verze, terminálu
  a komodity; referencí je nejvyšší množství s explicitním stavem
  „plný sklad“.
- Výkup se dopočítává jako reference minus aktuální hlášená zásoba,
  včetně lokálních transakcí; karty jej označují „Výkup (dopočet)“.
- Neschválené reporty se používají ihned, ale neukládají se jako trvalá
  kapacita; přepnutí herní verze kapacity odděluje.

**EN**

- A new historical warehouse-capacity database keyed by game version,
  terminal and commodity; the reference is the highest quantity with an
  explicit "full warehouse" status.
- Buyback is derived as reference minus current reported stock, including
  local transactions; cards label it "Buyback (derived)".
- Unapproved reports are used immediately but not stored as permanent
  capacity; switching game version separates capacities.

## 1.4.5 — Stock Pressure

**CZ**

- Na prodejních kartách je hlášený stav skladu a jeho vlastní stáří.
- Vysoké zásoby znamenají minimálně vysoké riziko (60), velmi vysoké
  minimálně kritické (80) a plný sklad blokuje běžnou trasu.
- Platí pro vlastní i komunitní reporty bez rozdílu moderace; historický
  výpočet kapacity z 1.4.4 zůstává.

**EN**

- Sell cards show the reported warehouse status and its own age.
- High stock means at least high risk (60), very high stock at least
  critical (80), and a full warehouse blocks a regular route.
- Applies to own and community reports regardless of moderation; the
  historical capacity calculation from 1.4.4 remains.

## 1.4.6 — Mobile Stability

**CZ**

- Mobilní trasy vykreslují vždy nejvýše 10 karet, zbytek je dostupný přes
  stránkování.
- Na mobilní záložce tras jsou vypnuté nákladné animace a blur efekty.
- Desktop a obchodní logika beze změny.

**EN**

- Mobile routes render at most 10 cards at a time, with the rest
  available through pagination.
- Expensive animations and blur effects are disabled on the mobile
  routes tab.
- Desktop and trading logic unchanged.

## 1.4.7 — Connect preview

**CZ**

- Náhledová verze s klientem VERSE Connect; zahrnuje mobilní opravu
  1.4.6.

**EN**

- Preview release with the VERSE Connect client; includes the 1.4.6
  mobile fix.

## 1.5.1 — Connect

**CZ**

- Samostatná desktopová navigace modulů s návratem do Command Center;
  obchodní engine zůstává beze změny.
- Obrázkové pozadí aktivit (Trading, Salvage, Mining, Refueling) místo
  geometrických zástupných prvků.
- VERSE Connect (Windows klient) sleduje běžící hru a v režimu Trading
  Auto assist posouvá jednoduchou misi při čerstvé shodě cíle a polohy;
  skutečné nákupy a prodeje zůstávají ruční.
- Connect má vlastní dashboard, kontrolu aktualizací a podepsané
  aktualizace s možností návratu na předchozí verzi.

**EN**

- Separate desktop module navigation with a return to the Command Center;
  the trading engine is unchanged.
- Activity artwork (Trading, Salvage, Mining, Refueling) replacing
  geometric placeholders.
- VERSE Connect (Windows client) watches the running game and, in Trading
  Auto assist mode, advances a single-cargo mission on a fresh target and
  location match; actual buys and sells remain manual.
- Connect has its own dashboard, update checks and signed updates with
  rollback to the previous version.

## 1.5.2 — Mission Companion hotfix

**CZ**

- Telefon (včetně nainstalované PWA) otevírá Trading Mission Control;
  desktop otevírá Command Center.
- Mobilní navigace: obchodní mise, všechny aktivní mise a oznámení — bez
  katalogu tras, financí a obecného nastavení.
- Bez migrace schématu a beze změny Connect klienta.

**EN**

- Phones (including the installed PWA) open Trading Mission Control;
  desktop opens the Command Center.
- Mobile navigation: trading mission, all active missions and
  notifications — no route catalog, finance or general settings.
- No schema migration and no Connect client change.

## 1.5.3 — Connect Automation

**CZ**

- Sdílené mapování lokací (Stanton LEO, Lagrange stanice, hlavní města,
  vybrané brány a další) pro inventář a quantum cíle; neznámé lokace
  zůstávají neznámé.
- Dialog zahájení relace nabízí předvyplněný spárovaný terminál a
  označuje zastaralá či nejednoznačná data.
- Spárované nákupní/prodejní požadavky ze hry se po 20s chybovém okně
  prozatímně zaúčtují jako odhady; před uzavřením mise je nutné ruční
  ověření a vyrovnání skutečného zůstatku.
- Chyba nebo opakovaný požadavek automatizaci pozastaví; poslední krok i
  celou prozatímní transakci lze vrátit.

**EN**

- Shared location mapping (Stanton LEO, Lagrange stations, main cities,
  selected gateways and more) for inventory and quantum targets; unknown
  locations stay unknown.
- The session-start dialog offers a prefilled matched terminal and marks
  stale or ambiguous data.
- Matched in-game buy/sell requests are provisionally settled as
  estimates after a 20-second error window; manual verification and
  actual-balance reconciliation are required before closing the mission.
- An error or repeated request pauses automation; the last step and the
  whole provisional transaction can be rolled back.

## 1.5.4 — Direct Trade Automation

**CZ**

- Automatický nákup přechází přímo do přepravy a automatický prodej misi
  dokončí po vyprodání nákladu; částečný prodej zůstává otevřený.
- Dokončený automatický prodej lze před finanční kontrolou vrátit.
- Běžné obchodní UI už nevyžaduje manipulační poplatky; historické
  poplatky zůstávají zachovány.
- Přidána další ověřená komodita (Silicon) pro automatické párování.

**EN**

- Automatic buys move straight to transport and automatic sells finish
  the mission once the cargo is sold out; partial sales stay open.
- A completed automatic sale can be reverted before the financial check.
- The regular trade UI no longer asks for handling fees; historical fees
  are retained.
- Another verified commodity (Silicon) added for automatic matching.

## 1.5.5 — Reliable Mission Sync

**CZ**

- Spárované čerstvé nákupní/prodejní požadavky posouvají misi okamžitě
  (bez 20s časovače); zůstávají prozatímní, nejsou důkazem vypořádání ve
  hře.
- Skutečné SCU a částka z herního logu nahrazují plánované hodnoty;
  nesrovnalosti v kapacitě a zůstatku jsou varování, ne blokace.
- Události se zpracují i při nedostupném stavu herního procesu; přesné
  opakování událostí je idempotentní.
- Samostatná revize mise zajišťuje překreslení mobilu i desktopu při
  kritických změnách, aniž by se ztrácely rozepsané formuláře.

**EN**

- Matched fresh buy/sell requests advance the mission immediately (no
  20-second timer); they remain provisional, not proof of in-game
  settlement.
- Actual SCU and amounts from the game log replace planned values;
  capacity and balance discrepancies are warnings, not gates.
- Events are processed even when game-process status is unavailable;
  exact event replays are idempotent.
- A separate mission revision forces mobile and desktop redraw on
  critical changes without losing in-progress forms.

## 1.5.6 — Icon Fix

**CZ**

- Opravené favicon ikony (ICO a PNG) ve všech HTML obrazovkách; původní
  PWA ikony a identita manifestu beze změny.
- Connect 1.2.1 jako samostatné vydání kompatibilní s aktualizátorem
  1.2.0.
- Beze změn automatizace obchodování, synchronizace misí, schématu
  databáze a mobilní navigace.

**EN**

- Fixed favicon icons (ICO and PNG) across all HTML shells; original PWA
  icons and manifest identity unchanged.
- Connect 1.2.1 as a separate release compatible with the 1.2.0 updater.
- No changes to trading automation, mission sync, database schema or
  mobile navigation.

## 1.5.7 — Risk recalibration, alternative buybacks, split sale

**CZ**

- Překalibrované rizikové skóre tras: čerstvý report s prázdným či nízkým
  skladem je pozitivní důkaz i při neznámém množství výkupu; rezerva i
  stáří dat se penalizují plynule bez skoků, penalizace za žádnou zálohu
  klesla z 18 na 8 bodů.
- Rozklad rizikového skóre (výkup / nákup / zálohy / kapitál) zobrazený
  u trasy.
- Alternativní výkupní stanice pro všechny zobrazené trasy i aktivní
  misi, včetně stáří reportu; staré reporty do 7 dní se neskrývají.
- Plán rozděleného prodeje: kombinace 2–3 stanic, když žádná nevezme
  celý náklad.
- Ruční přehodění mise na jinou stanici („Přehodit sem“) i na základě
  starších reportů, se záznamem přesměrování.

**EN**

- Recalibrated route risk score: a fresh report with an empty or low
  warehouse is positive evidence even with unknown buyback quantity;
  reserve and data age are penalized smoothly without steps, and the
  no-backup penalty dropped from 18 to 8 points.
- Risk score breakdown (sell / buy / backups / capital) shown on the
  route.
- Alternative sell stations for all displayed routes and the active
  mission, including report age; old reports up to 7 days are not hidden.
- Split-sale plan: a combination of 2–3 stations when no single station
  takes the whole cargo.
- Manual mission redirection to another station ("Redirect here"), also
  based on older reports, with the redirection recorded.

## 1.6.0 — Open source release / Dvojjazyčná aplikace

**CZ**

- Plně dvojjazyčná aplikace v češtině a angličtině — 1401 přeložených
  textů napříč celým rozhraním.
- Přepínač jazyka v aplikaci; výchozí jazyk se řídí nastavením
  prohlížeče.
- První veřejné open source vydání na GitHubu pod licencí MIT.
- Docker image publikovaný na GHCR a šablona pro Unraid.

**EN**

- Fully bilingual application in Czech and English — 1401 translated
  strings across the whole interface.
- In-app language switcher; the default language follows the browser
  setting.
- First public open source release on GitHub under the MIT license.
- Docker image published to GHCR and an Unraid template.
