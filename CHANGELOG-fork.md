# Ändringslogg för forken delabrava/nibepilot

Den här filen beskriver vad forkens `main` lägger till jämfört med upstream
[fpow1/nibepilot](https://github.com/fpow1/nibepilot) `main` vid commit
`cc331e9` (NibePilot 1.9.27). Allt nedan är byggt för och provat på en
Nibe F750 som är ansluten via NibeGW.

Ändringarna är uppdelade i tre delar. Varje del har separata commits för
backend, UI och tester.

| Del | Commits | Testfil | Tester |
|---|---|---|---|
| 1. F750: fram- och returledning från BT61/BT62 | `fd76f82`, `c34b0f3`, `895bb0c`, `3cc3c21` | `tests/test_f750_bt61_bt62.py` | 10 |
| 2. Export och import av inställningar | `f077555`, `45fd1af`, `5bc7c8b`, `6cee380` | `tests/test_config_import_export.py` | 17 |
| 3. Avfrostning (43066) | `57168e4`, `a7b0a57`, `5d2e1bf` | `tests/test_defrosting_time_43066.py` | 20 |

Köra testerna:

```sh
python -m pytest -q tests/test_f750_bt61_bt62.py tests/test_config_import_export.py tests/test_defrosting_time_43066.py
```

## Versionsnummer

Forken har en fjärde siffra efter upstreams version, så att Home Assistant
ser en ny version när forken ändras:

- Upstream `1.9.33` + forkens ändringar blir `1.9.33.1`, nästa ändring i
  forken `1.9.33.2` och så vidare.
- Vid synk med en ny upstream-version börjar räknaren om: upstream `1.9.34`
  blir `1.9.34.1` i forken.
- Versionen står bara i `nibepilot/config.yaml` (`version:`). Backend läser
  den därifrån och visar den i `/api/health`.
- Använd inte `1.9.33-fork.1`. Home Assistant tolkar det som en förhandsversion
  som är *äldre* än `1.9.33` och erbjuder ingen uppdatering.

| Version | Datum | Innehåll |
|---|---|---|
| 1.9.33.1 | 2026-12-15 | Upstream 1.9.33 + F750 BT61/BT62, export/import, avfrostning och COP |
| 1.9.36.1 | 2026-12-15 | Synk med upstream 1.9.36 (VV-AI-förbättringar, skydd för trådbunden utegivare, borttagna döda GM-reglage). Inga ändringar i forkens funktioner |
| 1.9.37.1 | 2026-12-16 | Synk med upstream 1.9.37 (stegskydd för heltalsregister, dygnstak 24 K, mjuk vindramp, tydligare givardiagnos). Upstream godkänner nu själv 40047/40048 på F750 (#6), se del 1. Importen följer upstreams nya sparlogik |

---

## 1. F750: fram- och returledning från BT61/BT62

### Bakgrund

På en Nibe F750 via NibeGW visar BT2 (40008) och BT3 (40012) inte den
verkliga fram- och returledningen till värmesystemet. Det gör i stället
BT61 (40047) och BT62 (40048). Upstream använde 40008/40012 för alla
F-seriepumpar, och auto-upptäckten sorterade dessutom bort BT61/BT62 för
framledningen.

### Vad som ändrats

**Godkända register** (`fd76f82`, `entity_specs.py`)
- `supply_temp_s1` godkänner nu både `40008` och `40047` som verifierat
  F-serie/NibeGW-register, och `return_temp` både `40012` och `40048`.
- En manuell mappning till 40047/40048 kasseras alltså inte längre som
  overifierad. 40008/40012 fungerar som förut för andra modeller.
- Sedan upstream 1.9.37 (#6) godkänner och prioriterar upstream själv
  40047/40048 på F750. Forkens egna F750-mönster (nedan) ligger kvar och
  provas före upstreams lista, så resultatet blir detsamma.

**Auto-upptäckt** (`c34b0f3`, `ha_common.py`, `ha_discovery.py`)
- Ny tabell `_MODEL_DISCOVERY_OVERRIDES` med modellspecifika mönster. För
  modell `f750` med anslutning `nibegw` letar upptäckten först efter
  40047 för framledning och 40048 för returledning.
- Modellmönstren provas före profilens vanliga mönster och omfattas inte av
  `_DISCOVERY_EXCLUDE` (som annars spärrar BT61 för framledningen).
- Finns inte 40047/40048 i Home Assistant faller upptäckten tillbaka på
  40008/40012. Andra modeller påverkas inte, och BT61-spärren gäller
  fortfarande för dem.

**UI** (`895bb0c`, `pump_models.py`, `forms.js`, `schematic.js`, `utils.js`)
- Nya tabeller `MODEL_REGISTER_HINTS` och `MODEL_ENTITY_LABELS` skickas till
  UI:t i pumpkatalogen (`model_registers`, `model_labels`).
- När F750 och NibeGW är valda visar
  - entitetslistan "BT61 Framledning S1 (40047)" och "BT62 Returledning (40048)",
  - installationsguiden registren 40047/40048,
  - pumpschemat "Fram (BT61)" och "Retur (BT62)".
- Texterna finns på svenska och engelska. Andra modeller visar som förut
  BT2/BT3 och 40008/40012.

### Så använder du det

1. Välj modell **F750** och anslutning **NibeGW** under *System & entiteter*.
2. Kör auto-upptäckten. Fram- och returledning ska mappas till entiteterna
   för 40047 och 40048.
3. Har du redan en mappning till 40008/40012 behöver du köra upptäckten
   igen eller välja 40047/40048 för hand.

### Så testar du det

- Jämför fram- och returtemperatur i NibePilots pumpschema med pumpens egen
  display. De ska stämma med BT61/BT62.
- Testerna täcker validering (40047/40048 godkänns, 40008/40012
  fortfarande, ingen förväxling mellan fram och retur), auto-upptäckt (F750
  väljer 40047/40048, andra modeller och F750 utan BT61/BT62 får
  40008/40012) och UI-katalogen (tips och namn för F750, och att
  modelltabellerna stämmer med upptäcktens tabell).

---

## 2. Export och import av inställningar

### Bakgrund

För att kunna köra en test- och en skarp NibePilot sida vid sida behövs ett
sätt att flytta alla inställningar mellan installationer. Funktionen ligger
gömd under *Utvecklaralternativ* så att den inte förväxlas med en backup.

### Vad som ändrats

**Export: `GET /api/config/export`** (`f077555`, `main.py`)
- Laddar ner hela konfigurationen som `nibepilot_config_<datum>.json`.
- Filen har en rubrik som en import känner igen:
  `{"nibepilot_export": {"kind": "config", "format": 1, "exported_at": ...}, "config": {...}}`.
- Tibber-token tas aldrig med, eftersom filen kan delas, till exempel i en
  felrapport.
- Positionen (latitud och longitud) behålls exakt, till skillnad från
  diagnostikfilen som avrundar den.

**Import: `POST /api/config/import`** (`45fd1af`, `main.py`)
- Tar emot tre sorters filer: en exportfil, en diagnostikfil (dess
  `config`-del) eller en ren konfiguration.
- Säkerhetsregler i `prepare_config_import()`:
  - Driftläget sätts **alltid** till Simulering, så att en importerad
    konfiguration aldrig börjar styra pumpen innan du har kontrollerat den.
  - En saknad, tom eller maskerad Tibber-token i filen ersätter aldrig
    installationens egen token.
  - `pump_backup_snapshot` (pumpens ursprungsvärden, som skrivs tillbaka
    när Skarp drift stängs av) importeras bara om installationen saknar
    egna. En annan pumps värden kan alltså aldrig ersätta den här pumpens.
  - En position i hela grader, eller från en diagnostikfil, flaggas som
    avrundad så att du kan rätta den.
  - Nycklar som den här versionen inte känner till hoppas över och listas,
    i stället för att hela importen misslyckas.
- Fel svarar med HTTP 400 och en `error_code` som UI:t översätter
  (`not_json`, `not_object`, `not_nibepilot`, `wrong_kind`,
  `unknown_format`, `newer_format`, `invalid_config`). Inget sparas då.
- Svaret innehåller en sammanfattning (`import.source`, `import.notes`,
  `import.ignored_keys`), och importen loggas i beslutsloggen.
- Sparlogiken i `POST /api/config` flyttades oförändrad till
  `_save_config_patch()`, så att import och vanlig sparning delar samma
  regler. Står NibePilot i Skarp drift vid importen återställs pumpen till
  sina sparade ursprungsvärden, precis som när du själv stänger av Skarp
  drift.

**UI** (`5bc7c8b`, `index.html`, `app.js`, `i18n.js`, `utils.js`)
- Nytt kort **Utvecklaralternativ** längst ner i fliken *System & entiteter*.
- Reglaget *Visa utvecklaralternativ* sparas per webbläsare i
  `localStorage` (`nibepilot_dev_options`), som temat. Det påverkar inte
  konfigurationen.
- Knapparna **Exportera inställningar** och **Importera inställningar...**
  och en text om att detta inte är en backup (hänvisar till Home Assistants
  säkerhetskopiering och kortet Backup).
- Importen väljer en fil (högst 1 MB), ber om bekräftelse med extra
  varningar vid Skarp drift och osparade ändringar, och visar sedan
  sammanfattningen eller ett översatt fel. Texter på svenska och engelska.

### Så använder du det

1. Gå till *System & entiteter*, scrolla längst ner och slå på
   *Visa utvecklaralternativ*.
2. **Exportera** i den gamla installationen.
3. **Importera** filen i den nya installationen och bekräfta.
4. Kontrollera inställningarna, fyll i Tibber-token om den nya
   installationen saknar en, och slå på Skarp drift först därefter.

### Så testar du det

- Exportera, ändra någon inställning, importera filen och kontrollera att
  inställningen är tillbaka och att driftläget är Simulering.
- Prova att importera en diagnostikfil och se att platsen flaggas som avrundad.
- Testerna täcker exporten (rubrik, ingen Tibber-token, exakt position),
  importen (tre filtyper, alltid Simulering, token och pump-backup behålls,
  avrundad position flaggas, okända nycklar sorteras bort, felkoder) och
  hela flödet mot en NibePilotApp i demoläge: export, återställning, import,
  att en avvisad import inte ändrar något och att vanlig sparning fungerar
  som förut.

---

## 3. Avfrostning (43066)

### Bakgrund

F730/F750 har registret 43066 *Defrosting time*, som räknar sekunder medan
en avfrostning pågår och är 0 annars. Upstream visade avfrostning bara för
S-serien (31820). Observera att samma nummer 43066 betyder *Activate* på
SMO 40, så registret valideras extra noga.

### Vad som ändrats

**Ny entitet `defrosting_time`** (`57168e4`, `config_store.py`,
`entity_specs.py`, `ha_common.py`, `ha_telemetry.py`, `pump_models.py`)
- Valfri, endast läsning, sensor, sekunder, värden 0–86 400.
- Verifierat register `43066` för F-serien/NibeGW, med registertips 43066.
- Auto-upptäckt för NibeGW på registernumret 43066.
- Valideringen kräver enheten `s`/`sec`, enhetsklassen `duration` eller
  ordet defrost/avfrost i namnet. Namn som "time to defrost", "tid till",
  "kvar", "interval", "activate" eller "aktivera" avvisas, så att SMO 40:s
  43066 och "tid till avfrostning" inte kan mappas av misstag.

**Pågående avfrostning** (`ha_client.py`)
- Ett värde över 0 i 43066 sätter samma flagga `defrosting` som S-seriens
  31820. Det ger samma bieffekter som för S-serien:
  - informationsrutan visar "Avfrostning pågår" i stället för inget,
  - kod 221 under avfrostning visas som ett meddelande, inte som ett larm.

**Logg över avfrostningar** (`history_store.py`, `main.py`)
- Ny tabell `defrost_log` i historikdatabasen (`start_ts`, `duration_s`,
  `ended`). De 500 senaste avfrostningarna sparas.
- Starten räknas som nu minus räknarens värde. Längden är det sista värdet
  över 0 som lästes, så den kan vara upp till ett avläsningsintervall för kort.
- En pågående avfrostning sparas med `ended = 0`, så en omstart under eller
  efter avfrostningen avslutar den ändå rätt. Flyttar sig starttiden mer än
  5 minuter, eller räknaren går bakåt, räknas det som en ny avfrostning
  (till exempel om NibePilot var avstängt när den förra slutade).
- Ett okänt värde (omappat, otillgängligt) ändrar ingenting.
- Varje cykel skickar senaste avslutade avfrostningen med telemetrin
  (`last_defrost_start_ts`, `last_defrost_duration_s`). Ett fel i loggen
  stoppar aldrig cykeln.

**UI** (`a7b0a57`, `index.html`, `schematic.js`, `forms.js`, `styles.css`, `i18n.js`)
- En bricka bredvid **Växelventil** i flödesdiagrammet:
  - **blå** med löpande tid under avfrostning, till exempel
    "❄ Avfrostning pågår · 3:42",
  - **grå** annars, med starttid och längd för senaste avfrostningen, till
    exempel "❄ Senaste avfrostning 14:05 · 6 min" (datum visas om det inte
    var i dag),
  - dold när ingen avfrostning har loggats.
- Nytt fält **Avfrostningstid (F730/F750, 43066)** under *Pumpar* i
  entitetslistan, synligt för NibeGW eller när det är mappat.
- Texter på svenska och engelska.

### Så använder du det

1. Kontrollera att NibeGW exponerar 43066 som en sensor i Home Assistant.
2. Kör auto-upptäckten, eller välj entiteten för hand under *Pumpar* →
   *Avfrostningstid*.
3. Brickan dyker upp i flödesdiagrammet vid nästa avfrostning.

### Så testar du det

- Vänta på en avfrostning (kalla, fuktiga dagar) och se att brickan blir
  blå med löpande tid och sedan grå med start och längd.
- Jämför med pumpens egen display och 43066 i Home Assistant.
- Testerna täcker validering (SMO 40:s 43066 och "time to defrosting"
  avvisas), auto-upptäckt, telemetri, loggen (även över omstart och när
  NibePilot varit avstängt) och brickans texter.

---

## Inte gjort ännu

- Inget av detta är skickat som pull request till upstream.
- F750-ändringen bör följas över några dagar innan Skarp drift slås på.
