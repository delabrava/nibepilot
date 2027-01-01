# Ändringslogg för forken delabrava/nibepilot

Den här filen beskriver vad forkens `main` lägger till jämfört med upstream
[fpow1/nibepilot](https://github.com/fpow1/nibepilot) `main` vid commit
`cc331e9` (NibePilot 1.9.27). Allt nedan är byggt för och provat på en
Nibe F750 som är ansluten via NibeGW.

Ändringarna är uppdelade i delar. De flesta delar har separata commits för
backend, UI och tester.

| Del | Version | Commits | Testfil | Tester |
|---|---|---|---|---|
| 1. F750: fram- och returledning från BT61/BT62 | 1.9.33.1 | `fd76f82`, `c34b0f3`, `895bb0c`, `3cc3c21` | `tests/test_f750_bt61_bt62.py` | 10 |
| 2. Export och import av inställningar | 1.9.33.1 | `f077555`, `45fd1af`, `5bc7c8b`, `6cee380` | `tests/test_config_import_export.py` | 17 |
| 3. Avfrostning (43066) | 1.9.33.1 | `57168e4`, `a7b0a57`, `5d2e1bf` | `tests/test_defrosting_time_43066.py` | 20 |
| 4. COP (experimentell) | 1.9.33.1 | `a3fa700`, `860f72a`, `65339ef` | `tests/test_cop_f750.py` | 22 |
| 5. F750: cirkulationspump GP1 från 43181 | 1.9.37.4 | `4c8fca5`, `a305ab7`, `f739d8e` | `tests/test_f750_gp1_43181.py` | 8 |
| 6. Elpriset visas utan prisstyrning | 1.9.37.5 | `1ecc977`, `1525119`, `7e15a9b` | `tests/test_price_display_without_control.py` | 7 |
| 7. Enklare gränssnitt | 1.9.37.2–1.9.37.12 | se avsnittet | – | – |
| 8. Namnbyte och projektinformation | 1.9.37.10–1.9.37.11 | `5438874`, `1e3c57c`, `d81bcfa`, `74e9f99`, `b395903` | – | – |
| 9. Snabbare sänkning vid kamin och sol, tempot utan elpris | 1.9.40.1 | `3a2513f`, `607eff3`, `bb0c3f5` | `tests/test_fork_warm_fast.py` | 5 |
| 10. Fler nyckelvärden i Översikten | 1.9.40.2 | `644e43c`, `4f2a04e` | `tests/test_kpi_compressor_airflow_heater.py` | 5 |
| 11. Pendlingsvakt utan låsning | 1.9.40.3 | se del 11 | `tests/test_hunting_freeze_switch.py` | 7 |
| 12. COP-kort i Översikten | 1.9.41.2 | se del 12 | `tests/test_cop_card.py` | 17 |
| 13. Luft-luftvärmepump: visa och logga | 1.9.41.3–1.9.41.5 | se del 13 | `tests/test_air_air_view.py` | 22 |
| 14. Väder och Elpris i simulering | 1.9.41.6–1.9.41.7 | `12450d3`, `bf6e2b0`, `353e1d3`, `86415db`, `33b44f2`, `4db866c` | `tests/test_fork_simulate_modules.py` | 16 |
| 15. Luft-luftvärmepump: förslag på börvärde | 1.9.56.2 | se del 15 | `tests/test_air_air_advice.py` | 19 |
| 16. Varmvatten: Ekonomi vid vila, duschdiagram för två veckor | 1.9.56.3 | se del 16 | `tests/test_fix_1963_minimise_economy.py`, `tests/test_fix_1957_vvai_two_weeks.py` | 6 |
| 17. Extra rumsgivare i historiken | 1.9.56.4 | se del 17 | `tests/test_extra_room_history.py` | 9 |

Köra testerna:

```sh
python -m pytest -q tests/test_f750_bt61_bt62.py tests/test_config_import_export.py tests/test_defrosting_time_43066.py tests/test_cop_f750.py tests/test_f750_gp1_43181.py tests/test_price_display_without_control.py tests/test_fork_warm_fast.py tests/test_kpi_compressor_airflow_heater.py tests/test_cop_card.py tests/test_air_air_view.py tests/test_fork_simulate_modules.py tests/test_air_air_advice.py tests/test_fix_1963_minimise_economy.py tests/test_fix_1957_vvai_two_weeks.py
```

`test_price_display_without_control.py::test_fork_version` kontrollerar
sedan 1.9.40.2 bara att versionen har fyra siffergrupper (forkens format).
Tidigare krävde testet exakt `1.9.37.5` och fallerade efter varje höjning.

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
| 1.9.37.2 | 2026-12-18 | Enklare gränssnitt: Översikten och fliken Värmekurva (del 7) |
| 1.9.37.3 | 2026-12-18 | Enklare gränssnitt: brickorna i Totala gränser borttagna (del 7) |
| 1.9.37.4 | 2026-12-18 | F750: GP1 från 43181 (del 5) |
| 1.9.37.5 | 2026-12-18 | Elpriset visas utan prisstyrning (del 6) |
| 1.9.37.6 | 2026-12-19 | Enklare gränssnitt: inställningar under Inomhus och Varmvatten (del 7) |
| 1.9.37.7 | 2026-12-19 | Enklare gränssnitt: statusbrickor vid värmekurvan, växelventilbricka (del 7) |
| 1.9.37.8 | 2026-12-19 | Enklare gränssnitt: hopfällbar "Varför styr NibePilot så här?" (del 7) |
| 1.9.37.9 | 2026-12-19 | Enklare gränssnitt: brickorna tillbaka i "Varför styr…" (del 7) |
| 1.9.37.10 | 2026-12-19 | Namnbyte till NibePilot • F750 (del 8) |
| 1.9.37.11 | 2026-12-19 | README, DOCS, betatext och skärmdumpar för forken (del 8) |
| 1.9.37.12 | 2026-12-19 | Enklare gränssnitt: Totala gränser under Avancerat, inomhusgrafen först (del 7) |
| 1.9.40.1 | 2026-12-20 | Synk med upstream 1.9.38–1.9.40 (`e684a54`): skrivvakt med hålltid och pendlingsvakt, timplan för elpris, tempo per pumptyp, ingen falsk "ändrad utanför NibePilot" efter omstart, GP1 43181 även i upstream. Dygnstaket 16 K höjs automatiskt till 40 K. Plus snabbare sänkning vid kamin och sol och tempot under Inomhus (del 9) |
| 1.9.40.2 | 2026-12-20 | Kompressorfrekvens, luftflöde och elpatron i Nyckelvärden (del 10) |
| 1.9.40.3 | 2026-12-20 | Brytare: pendlingsvakten låser eller bara meddelar (del 11) |
| 1.9.41.1 | 2026-12-20 | Synk med upstream 1.9.41 (`138e0db`): elprisets timplan jämför varje timme med priserna ±24 h runt den i stället för med kalenderdygnet, och beslutsloggen visar timpris och median. Påverkar bara prisstyrningen. Inga ändringar i forkens funktioner |
| 1.9.41.2 | 2026-12-20 | COP-kort i Översikten: luftsidan mot energiräknarna per timme, dygn och månad (del 12) |
| 1.9.41.3 | 2026-12-20 | Egen sida för luft-luftvärmepumpen: läge, börvärde och fläkt visas och loggas bredvid innegivaren, ingen styrning (del 13) |
| 1.9.41.4 | 2026-12-20 | Luft-luftvärmepumpens börvärde, egen givare, läge och fläkt finns med i *7d Rådata (CSV)* (del 13) |
| 1.9.41.5 | 2026-12-20 | Knappen *Rensa loggen* på luft-luftsidan tar bort loggade ändringar, till exempel efter manuella prov (del 13) |
| 1.9.41.6 | 2026-12-21 | Väder och Elpris kan köras i simulering: de räknas och visas men påverkar inte pumpen (del 14) |
| 1.9.41.7 | 2026-12-21 | Streckad simulerad linje i 36 h-graferna för Väder och Elpris (del 14) |
| 1.9.56.1 | 2026-12-23 | Synk med upstream 1.9.42–1.9.56 (`e7a6a21`): innegivaren tappas inte när värdet står still, sena svar från NibeGW räknas som bekräftade, pausen vid ändring utanför NibePilot blir 45 minuter i stället för 6 timmar, varning när pumpen slutar värma, säkrare varmvattenstopp, översikten i klarspråk, måltemperatur från HA och export av beslutsloggen. Forkens funktioner är kvar och dolda funktioner är fortfarande dolda |
| 1.9.56.2 | 2026-12-26 | Luft-luftvärmepumpen: NibePilot föreslår och loggar ett börvärde, ett steg i taget mot inomhusmålet, utan att styra (del 15) |
| 1.9.56.3 | 2026-12-26 | Två delar plockade från upstream 1.9.57 och 1.9.63: varmvattnet sätts på Ekonomi när VV-AI vilar, och duschdiagram för två veckor (del 16) |
| 1.9.56.4 | 2027-01-01 | Extra rumsgivare 1 och 2 sparas i historiken och rådata-CSV:n, visas i luft-luftsidans graf, och får egna namn (del 17) |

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

## 4. COP (experimentell)

> **Experimentell.** Värdena är teoretiska uppskattningar och inte jämförda
> mot någon mätning. Beräkningen kan ändras. F750 har flödesmätaren BF1
> (EP14), men den används inte i beräkningen ännu.

### Bakgrund

Upstream hade färdiga delar för att visa COP, men de var avstängda och
saknade register för frånluftspumpar. F730/F750 har inget register för
avgiven effekt i realtid, så COP måste räknas fram.

### Vad som ändrats

**Beräkning** (`a3fa700`, `cop.py`, `entity_specs.py`, `config_store.py`,
`ha_common.py`, `ha_telemetry.py`, `history_store.py`, `main.py`, `pump_models.py`)
- Sex nya valfria entiteter, bara läsning: kompressorns eleffekt (`43141`),
  luftflöde (`40050`), avgiven värme från kompressorn för värme (`44308`)
  och varmvatten (`44306`), och kompressorns elenergi totalt (`43144`) och
  för varmvatten (`43305`).
- *Momentan COP* från luftsidan bygger på en energibalans. Det pumpen
  avger som värme är den värme kompressorn tar ur frånluften plus den el
  kompressorn drar, eftersom elen också blir värme. COP är avgiven värme
  delat med el.

  Värmen ur luften räknas som luftflöde × hur mycket luften kyls av
  (frånluft BT20 minus avluft BT21) × luftens värmekapacitet per
  kubikmeter. En kubikmeter luft väger ungefär 1,2 kg, och det går åt
  ungefär 1,005 kJ för att ändra 1 kg luft en grad. Det blir 1,2 kJ per
  kubikmeter och grad. Flödet anges per timme, så man delar med 3 600
  sekunder och får ungefär 0,000335 kW per m³/h och grad. NibePilot
  använder 0,000365, alltså cirka 9 % mer. Konstanten kommer från
  Eltipsarens formel P = L × (Tf − Ta) × 0,000365, se
  [Beräkna verkningsgrad hos en frånluftsvärmepump](https://eltipsaren.se/sv/description/berakna-verkningsgrad-hos-en-franluftsvarmepump).

  *Exempel:* Luftflödet är 180 m³/h, frånluften 22 °C och avluften 3 °C,
  och kompressorn drar 0,60 kW.
  - Värme ur luften: 180 × 19 × 0,000365 ≈ 1,25 kW.
  - Avgiven värme: 1,25 + 0,60 = 1,85 kW.
  - COP: 1,85 / 0,60 ≈ 3,1.

  Kondens ingår inte i beräkningen. När fukten i frånluften fälls ut på
  förångaren avges extra värme som inte syns i temperaturen, så COP blir
  snarare för lågt än för högt. Värdet döljs eller markeras under
  avfrostning och de första 10 minuterna efter en kompressorstart, när
  temperaturerna inte har stabiliserats.
- *Energi-COP* över tid bygger på pumpens egna energiräknare. Pumpen
  summerar själv hur mycket värme kompressorn har levererat och hur mycket
  el den har dragit, och räknarna ökar hela tiden. NibePilot läser fyra av
  dem:
  - *Värmemängd, kompressor, värme*: värme som kompressorn gett till
    uppvärmningen.
  - *Värmemängd, kompressor, varmvatten*: värme som kompressorn gett till
    varmvattnet.
  - *Kompressorns energi totalt*: kompressorns el för både värme och
    varmvatten.
  - *Kompressorns energi varmvatten*: den del av elen som gått till
    varmvattnet.

  Vid varje avläsning sparas räknarnas ställning. *COP senaste 24 h* tar
  varje räknares nyaste värde minus dess värde för 24 timmar sedan. *COP
  per period* (7, 30, 180 och 365 dagar) summerar en skillnad per dag,
  alltså dagens högsta ställning minus föregående dags högsta, så att
  ingen energi tappas över midnatt. En dag räknas bara om alla fyra
  räknare har värden, och en räknare som har gått bakåt gör att dagen
  hoppas över.

  Ur skillnaderna räknas tre värden:
  - Uppvärmning: värme till uppvärmning / (el totalt − el till varmvatten)
  - Varmvatten: värme till varmvatten / el till varmvatten
  - Totalt: (värme till uppvärmning + värme till varmvatten) / el totalt

  *Exempel* för ett dygn: Räknarna har ökat med 30 kWh värme till
  uppvärmning och 6 kWh till varmvatten. Kompressorn har dragit 11 kWh el,
  varav 2,5 kWh till varmvatten.
  - Uppvärmning: 30 / (11 − 2,5) = 30 / 8,5 ≈ 3,5
  - Varmvatten: 6 / 2,5 = 2,4
  - Totalt: 36 / 11 ≈ 3,3

  Det är kompressorns COP. Elen för fläktar, cirkulationspump och elpatron
  ingår inte, och inte heller värmen från elpatronen, så hela systemets
  COP blir något lägre. Hur pumpen mäter värmemängden har vi inte
  bekräftat. COP visas inte när elen i perioden är under 0,05 kWh.
- Räknarna sparas i historiken så att perioder kan räknas i efterhand.
  Ingenting här styr pumpen.

**UI** (`860f72a`, `schematic.js`, `app.js`, `energy_view.js`, `forms.js`, `i18n.js`)
- Momentan COP under kompressorn i flödesdiagrammet, COP för senaste dygnet
  i diagrammets underrubrik och i nyckelvärdena, och COP per period i
  energikortet.

### Så testar du det

- Mappa entiteterna under *System & entiteter* och jämför med pumpens egna
  värden. Se värdena som en riktning, inte som en mätning.
- Testerna täcker formlerna, valideringen av entiteterna, telemetrin,
  historiken och texterna i UI:t.

---

## 5. F750: cirkulationspump GP1 från 43181

### Bakgrund

F730/F750 har en cirkulationspump, GP1, och dess hastighet ligger i
`43181` *Chargepump speed*. Upstream godkände bara `43437` för NibeGW. Det
registret är pumpen i EP14-modulen på andra modeller. En manuell mappning
till 43181 kasserades därför.

### Vad som ändrats

- **Backend** (`4c8fca5`): `43181` godkänns för `supply_pump_speed`, och
  auto-upptäckten för F750 med NibeGW letar efter 43181 först.
- **UI** (`a305ab7`): fältet heter "GP1 Cirkulationspump %" med registertips
  43181 när F750 är vald.
- **Tester** (`f739d8e`): validering, auto-upptäckt och UI-katalogen.

---

## 6. Elpriset visas utan prisstyrning

### Bakgrund

Rutan *Elpris nu* visade "—" så fort prisstyrningen var avstängd, vilket
den är från början. Kostnaderna i Översikten saknades av samma skäl.

### Vad som ändrats

- **Backend** (`1ecc977`): med prisstyrningen avstängd räknas ändå aktuellt
  pris, snitt, min, max och spridning, men justeringen blir 0 och
  prisnivån normal. Styrningen ändras alltså inte. VV-AI läser bara
  prisnivån när prisstyrningen är på.
- **UI** (`1525119`): prisnivån döljs i *Elpris nu* när prisstyrningen är
  av, så att det bara står priset.
- **Tester** (`7e15a9b`): priset visas, styrningen är oförändrad.
- Kostnader räknas bara för nya rader i historiken. Äldre rader fylls inte i.

---

## 7. Enklare gränssnitt

### Bakgrund

En del funktioner är dolda i gränssnittet eftersom de inte är aktuella för
forkens behov just nu. Funktionerna och inställningarna finns kvar i
backend och i konfigurationen, så en gammal inställning som är påslagen
verkar fortfarande. Bara UI:t är ändrat.

### Vad som ändrats

| Version | Commit | Ändring |
|---|---|---|
| 1.9.37.2 | `9596ef5` | Snabblägena borttagna från Översikten. Kortet *Driftläge & Bortaläge* borttaget från fliken Värmekurva, så Bortaläge har inget UI längre. Kurvdiagrammet först, reglagen i en hopfällbar ruta *Avancerade kurv- och värmeinställningar*. Säkerhetskortet hopfällt, utan reglaget för extern styrning och utan elpatronvakten |
| 1.9.37.3 | `c3434cf` | Brickorna i kortet *Totala gränser* borttagna |
| 1.9.37.6 | `a10c295` | Under Inomhus döljs sänkningen vid bortaläge och vädringsskyddet. Under Varmvatten döljs Duschvakt Auto-Lyx och knappen Extra varmvatten (API:t finns kvar) |
| 1.9.37.7 | `e255ca6` | Statusbrickor till höger om kurvdiagrammet på bred skärm, ett klick öppnar de avancerade inställningarna. Växelventilbrickan visar Värme, Vatten eller Vila |
| 1.9.37.8 | `d7df18f` | *Varför styr NibePilot så här?* är hopfällbar med en sammanfattningsrad, plus en ruta per modul (Inomhus, Väder, Elpris, Varmvatten med flera) som visar på/av, bidrag och skäl |
| 1.9.37.9 | `157faa8` | Brickorna för kurvbidraget flyttade tillbaka in i *Varför styr…*, ovanför förklaringen |
| 1.9.37.12 | `5194492` | *Totala gränser* ligger i *Avancerade kurv- och värmeinställningar* i stället för i ett eget kort. Under Inomhus kommer diagrammet före inställningarna |

Gränssnittet är anpassat för mobilen först.

---

## 8. Namnbyte och projektinformation

- **1.9.37.10** (`5438874`, `1e3c57c`): tillägget heter *NibePilot • F750*
  i tilläggsbutiken, sidomenyn, sidans titel och rubriken. Bara namn som
  visas är ändrade. Slug `nibepilot`, mappnamn, entiteter
  (`sensor.nibepilot_*`) och exportformatet är oförändrade, så
  uppdateringar, historik och automationer fungerar som förut.
- **1.9.37.11** (`d81bcfa`, `74e9f99`, `b395903`): ny beskrivning och `url`
  i `config.yaml`, `repository.json` pekar på forken, betarutan beskriver
  forken, README och DOCS är omskrivna för forken och skärmdumparna är
  tagna med en riktig F750-konfiguration i demoläget.

---

## 9. Snabbare sänkning vid kamin och sol, tempot utan elpris

### Bakgrund

Upstream 1.9.39 införde *Styrningens tempo*. På *Auto* får frånluft, och
därmed F750, nivån *Försiktig*: innegivaren snittas över 60 min (förut
15 min) och ett nytt mål godtas tidigast 75 min efter det förra. Det gör
regleringen lugnare, men när det blir varmt av kamin eller sol kommer
sänkningen sent. Valet låg dessutom under Elpris och syntes bara med
prisstyrningen på, trots att det gäller all kurvjustering.

### Vad som ändrats

- **Backend** (`3a2513f`, `controller.py`, `config_store.py`): ny
  inställning `indoor.warm_fast_enabled` (standard på). När
  15-minuterssnittet är högre än tempots snitt och ligger över målet
  utanför dödzonen räknas inne-termen på 15-minuterssnittet, och en
  sänkning går förbi hålltiden, på samma sätt som upstreams undantag för
  kallt hus. Var gränsen går styrs som förut av förstärkning och dödzon
  (0,55 ÷ förstärkning med hela kurvsteg: 1,0 ger 0,55 °C, 1,1 ger
  0,50 °C). Höjningar följer tempot. Beslutsloggen visar
  "Varmt hus: snitt 15 min … → snabb sänkning tillåten".
- **UI** (`607eff3`, `forms.js`, `i18n.js`): *Styrningens tempo* ligger
  under *Inomhus → Avancerad finjustering*, tillsammans med valet
  *Snabbare sänkning när det är för varmt inne*. ?-rutan har ett
  räkneexempel med förstärkning 1,0 och 1,1.
- **Tester** (`bb0c3f5`): `tests/test_fork_warm_fast.py`. I
  `test_fix_1939_governor.py` stängs undantaget av i upstreams
  hålltidstester.

### Synken med upstream 1.9.40 (`e684a54`)

Konflikter som lösts: GP1-tabellerna (forkens format behålls, F730 får
43181 som i upstream), dolda elpatronvaktsreglage (förblir dolda,
kelvintaket får upstreams standard 40 K), pumpschemat (upstreams utedelsruta
och forkens COP-rad båda kvar), titlar och version.

---

## 10. Fler nyckelvärden i Översikten

Version 1.9.40.2 (`644e43c` UI, `4f2a04e` tester). Bara gränssnittet är
ändrat: alla givare fanns redan i backend.

Kortet *Nyckelvärden & 24h drift* har tre nya brickor direkt efter
*Pumphastighet*:

| Bricka | Värde | Rad under |
|---|---|---|
| Kompressorfrekvens | 43136, Hz | Kompressorns eleffekt in (43141, kW), eller *Står still* |
| Luftflöde | 40050 (BS1), m³/h | Frånluft BT20 → avluft BT21 |
| Tillsats elpatron | 43084, kW | Elpatronens energi senaste 24 h, eller *Av* / *I drift* |

En bricka visas bara när givaren är kopplad och har ett värde, så på
andra pumpar syns ingen tom bricka.

`tests/test_kpi_compressor_airflow_heater.py` kör den riktiga
`renderKpis()` under Node med en enkel DOM och kontrollerar värden,
ordning, texterna för stillastående och avslaget läge, att brickorna döljs
utan givare och att texterna finns på svenska och engelska. Testerna med
Node hoppas över om Node saknas.

---

## 11. Pendlingsvakt utan låsning

Version 1.9.40.3.

### Bakgrund

Pendlingsvakten från upstream 1.9.39 låser kurvjusteringen på
grundförskjutningen i 6 h när den vänder fler gånger än tempot tillåter
(Försiktig 3, Normal 4, Aktiv 5) utan att något planerat skäl ändrats
(elpris, borta, effekttopp, sol, grund). Riktningsbyten som bara drivs av
innetemperatur eller väder räknas som oförklarade. För den som bara
använder inomhusreglering kan låsningen ge en svacka i komforten.

### Vad som ändrats

- Ny inställning `safety.hunting_freeze_enabled`, standard `true` (som
  upstream).
- `false`: vakten räknar som förut men låser inte. Den loggar i
  beslutsloggen och skickar en HA-notis (bara i Skarp drift) högst en gång
  per 6 h-fönster. Notisen säger att NibePilot fortsätter styra och när
  nästa notis tidigast kan komma. Säkerhetsvakterna påverkas inte.
- Brytaren *Pendlingsvakten låser kurvjusteringen* ligger under
  Inomhusreglering → Avancerad finjustering.

`tests/test_hunting_freeze_switch.py` kontrollerar standardvärdet, att
låsningen fungerar som förut när brytaren är på, att styrningen följer
varje önskad ändring när den är av, att notisen kommer en gång per
fönster och igen efter fönstret, att säkerhetsvakter fortfarande går
igenom och texten i logg och HA-notis.

---

## 12. COP-kort i Översikten

Version 1.9.41.2. COP är fortfarande experimentellt, se del 4.

### Bakgrund

COP per period låg som brickor i kortet *Energi och kostnad* och visade
bara energiräknarna. Luftsidans COP fanns bara som ett ögonblicksvärde i
flödesdiagrammet, så de två sätten att räkna gick inte att jämföra över
tid.

### Vad som ändrats

**Beräkning** (`cop.py`, `history_store.py`, `main.py`)
- Luftsidan summeras nu över tid. Vid varje avläsning (ungefär varje
  minut) läggs värmen ur luften och kompressorns el, gånger tiden sedan
  förra avläsningen, till timmens summor. Ett glapp på mer än 10 minuter
  räknas inte. Under avfrostning räknas elen men ingen värme ur luften,
  som i pumpens egna räknare. En periods COP är (värme ur luften + el) /
  el, alltså inte ett medel av ögonblicksvärden.
- Energiräknarna ger staplar per timme ur de sparade avläsningarna (de
  senaste 8 dygnen) och per dygn och månad ur dygnstabellen.
- `/api/cop/history?period=24h|week|month|year` ger båda värdena per
  stapel och för hela perioden: 24 timmar, 7 dygn, 30 dygn eller 12
  månader, den pågående sist.

**UI** (`index.html`, `cop_view.js`, `energy_view.js`, `app.js`,
`styles.css`, `i18n.js`)
- Nytt kort *COP* direkt under *Energi och kostnad*, märkt
  *Experimentell* med en förklarande rad.
- Flikarna 24h, Vecka, Månad och År. Två rutor visar hela periodens COP
  för luftsidan och energiräknarna, hur stor skillnaden är i procent och
  energiräknarnas delning på värme och varmvatten.
- Stapeldiagram med ett stapelpar per timme, dygn eller månad. Peka på
  en stapel för värme och el i kWh.
- ?-knappar för diagrammet, luftsidan och energiräknarna med texterna
  från del 4: teori, konstanten och dess källa, och exemplen.
- COP-brickorna i *Energi och kostnad* är borttagna. Kortet döljs om
  varken luftsidan eller energiräknarna är mappade.

`tests/test_cop_card.py` kontrollerar summeringen av luftsidan (glapp,
avfrostning, saknade värden), timstaplarna ur räknarna, periodernas form,
API:t, totalerna i kortet och att texterna finns på svenska och engelska.

---

## 13. Luft-luftvärmepump: visa och logga

Version 1.9.41.3. Första steget mot samstyrning med en luft-luftvärmepump.
NibePilot läser bara, den skriver aldrig till luft-luftvärmepumpen.

### Bakgrund

En luft-luftvärmepump stöttar huset, men dess egen termostat sitter i
innedelen och reglerar dåligt. Därför styrs den idag av egna automationer
i Home Assistant som höjer eller sänker dess börvärde efter innetemperaturen.
F750 och luft-luftvärmepumpen jobbar då mot samma hus utan att veta om
varandra. Innan NibePilot får styra den behöver vi se hur de samspelar:
hur ofta börvärdet ändras, hur innetemperaturen rör sig och vad
NibePilots kurvjustering gör samtidigt.

### Vad som ändrats

**Backend** (`config_store.py`, `entity_specs.py`, `ha_telemetry.py`,
`ha_demo.py`, `history_store.py`, `main.py`)
- Ny valfri entitet *Luft-luftvärmepump* (`air_air_climate`), bara
  `climate.*`, bara läsning.
- Vid varje avläsning läses läge, börvärde, fläktläge och enhetens egen
  temperaturgivare. De sparas i historiken bredvid innegivaren.
- Varje ändring av läge, börvärde eller fläktläge skrivs i
  beslutsloggen med innetemperaturen just då, till exempel
  "Luft-luft: börvärde 18 → 20 °C (inne 20.6 °C)". Första avläsningen
  efter en omstart loggas inte, och en tillfälligt otillgänglig enhet ger
  ingen rad.
- Ny valfri entitet *Luft-luft: tysta timmar* (`air_air_quiet_entity`,
  till exempel en `input_boolean` som en egen automation slår på nattetid),
  bara läsning.
- `/api/air_air/log` ger de senaste 50 ändringarna.
- Från 1.9.41.4 finns kolumnerna `aa_setpoint`, `aa_current_temp`,
  `aa_mode` och `aa_fan_mode` med i *7d Rådata (CSV)*.
- I demoläget följer ett påhittat börvärde innetemperaturen när
  entiteten är vald.

**UI** (`index.html`, `air_air_view.js`, `app.js`, `forms.js`,
`entity_picker.js`, `diagnostics_view.js`, `charts.js`, `i18n.js`)
- Ny sida *Luft-luftvärmepump* i sidomenyn under *Styrning & Reglering*,
  direkt efter *Inomhusreglering*.
- Brickor: inne (BT50) och mål, läge, börvärde, fläkt, enhetens egen
  givare och antal börvärdesändringar senaste 24 timmarna. Brickan
  *Tysta timmar* (På/Av) visas när den entiteten är vald.
- Graf *Samspel med F750* i tre delar: innetemperatur mot mål,
  luft-luftvärmepumpens börvärde och NibePilots kurvjustering, på samma
  tidsaxel. Peka i grafen för alla värden vid en tidpunkt.
- Lista över loggade ändringar. Ändringarna syns också under filtret
  *Styrning* i *Diagnostik & Logg*.
- Från 1.9.41.5 tar knappen *Rensa loggen* bort alla loggade ändringar
  för luft-luftvärmepumpen efter en bekräftelse. Övriga loggrader och
  historiken i grafen påverkas inte.
- Entiteten väljs under *System & Entiteter → Husets givare*. Utan vald
  entitet visar sidan var den väljs.

`tests/test_air_air_view.py` kontrollerar avläsningen av climate-entiteten,
att bara `climate.*` godtas, lagringen i historiken, loggningen av
ändringar, API:t, att sidan ligger i styrningsgruppen, texterna på
svenska och engelska och räkningen av ändringar.

---

## 14. Väder och Elpris i simulering

Version 1.9.41.6. Gör det möjligt att prova väder- och elprisstyrningen
innan de får styra pumpen, medan resten av NibePilot styr på riktigt.

- Under *Aktivera väderprognosstyrning* och *Aktivera elprisstyrning*
  finns brytaren *Endast simulering (påverkar inte pumpen)*. Den visas
  bara när modulen är på och slås av när modulen stängs av.
- I simulering räknar modulen som vanligt (prognos, timplan,
  prisnivåer), men pumpen styrs exakt som när modulen är avstängd. Det
  gäller kurvjusteringen, snabbstart av gradminuter, varmvattenstrategin
  *Elprisnivåer* och 36 h-schemat. Effektvakten och VV-AI:s eget prisval
  under Varmvatten påverkas inte, precis som när modulen är avstängd.
- Det modulen skulle ha gett visas i orange: statusmärket
  (*Simulering • −0,6 K*), rutorna *Väder* och *Kurvjustering från
  elpris* (*Simulering – skrivs inte till pumpen*) och en streckad bricka
  i *Varför styr NibePilot så här?* som inte räknas in i *Kurva S1*.
- Sensorerna i Home Assistant, beslutsloggen och sammanfattningen visar
  bara det som verkligen styr pumpen.
- Från 1.9.41.7 visar 36 h-graferna en streckad orange linje i
  simulering. I *Väderprognos 36 h* är det väderdelen timme för timme. I
  *Framåtplanering 36 h* är det hela kurvjusteringen om de simulerade
  modulerna hade styrt (grund + inne + väder + pris, avrundat till
  pumpens steg). Den heldragna linjen visar fortfarande det som skrivs.

`tests/test_fork_simulate_modules.py` kontrollerar att simulering styr
identiskt med Av, att den visar samma bidrag som skarp styrning, att
brytaren nollställs med modulen och att texterna finns på båda språken.

---

## 15. Luft-luftvärmepump: förslag på börvärde

Version 1.9.56.2. Steg 2 av samstyrningen. NibePilot föreslår ett
börvärde och loggar det, men skriver fortfarande aldrig till
luft-luftvärmepumpen.

### Bakgrund

Luft-luftvärmepumpen har bättre COP än F750 i milt väder och ska därför
ta grundlasten, med F750 som reserv. Fem dygn med data (20–25 december,
0 till +4 °C ute) visade att F750 redan stod still på grundjusteringen
nästan hela tiden och att HA-automationerna slog mellan börvärde 18 och 20
8–22 gånger per dygn. Inne låg det i snitt på 20,8 °C mot målet 21,0. Ett
prov med börvärdet låst på 19 (25–26 december, +3 till +7 °C) visade att
pumpen går på dellast utan att slå av och på, men att rummet då hamnar på
21,3 °C i snitt. Rummet ligger alltså ungefär 2–2,5 °C över börvärdet, och
vid milt väder ligger målet 21,0 mellan 18 och 19.

### Vad som ändrats

**Backend** (`engine/air_air_advisor.py`, `main.py`, `config_store.py`,
`ha_telemetry.py`, `history_store.py`)
- Nytt avsnitt `air_air` i inställningarna: förslag på/av, avvikelse
  (0,15 °C), minsta tid mellan ändringar (30 min), lägsta och högsta
  börvärde (18 och 21 °C), startvärde (19 °C), tillägg under tysta timmar
  (1 °C) och steg upp när F750 kör elpatron (på).
- Regeln, varje cykel: BT50:s 15-minutersmedel minst 0,15 °C under målet
  ger ett steg upp, minst 0,15 °C över ett steg ner, annars samma. Minst
  30 minuter mellan ändringar, räknat också från när någon annan ändrat
  pumpens börvärde. Under tysta timmar ligger förslaget ett steg högre.
  Kör F750 elpatron och det är under målet blir det ett steg upp direkt,
  en gång per gång elpatronen startar.
- Förslaget hålls inom ett steg från det pumpen faktiskt står på. Så länge
  HA-automationerna styr pumpen visar förslaget därför nästa drag härifrån
  och drar inte iväg mot max eller min.
- Stegstorlek och gränser läses också från climate-entiteten
  (`target_temp_step`, `min_temp`, `max_temp`).
- Förslaget sparas i historiken (`aa_suggested`, även i *7d Rådata (CSV)*)
  och varje ändring loggas, till exempel "Förslag luft-luft: börvärde
  19 → 18 °C (för varmt, medel 21.20 °C, mål 21.0 °C)". *Rensa loggen*
  rensar både ändringar och förslag.

**UI** (`index.html`, `air_air_view.js`, `forms.js`,
`diagnostics_view.js`, `i18n.js`)
- Brickan *Förslag* med börvärdet NibePilot skulle sätta och varför, orange
  när det skiljer sig från pumpens börvärde.
- Förslaget som streckad linje i grafens börvärdesdel och i grafens
  pekruta.
- Kortet *Förslag på börvärde (steg 2)* med inställningarna och en ?-text
  som förklarar regeln.

Provkört mot Eriks data (20–26 december): 4–12 loggade förslag per dygn,
mot 8–22 omslag per dygn från automationerna.

`tests/test_air_air_advice.py` kontrollerar standardvärdena, stegen upp
och ner, hålltiden, gränserna, halva grader, tysta timmar, elpatronregeln,
att förslaget inte drar iväg, loggtexten, lagringen och loggens API.

---

## 16. Varmvatten: Ekonomi vid vila och duschdiagram för två veckor

Version 1.9.56.3. Två utvalda delar från upstream. Resten av upstream
1.9.57–1.9.63 är inte med.

### Ekonomi när varmvattnet vilar (upstream 1.9.63, `efbc3bb`)

När VV-AI vilar skriver NibePilot period 0, men pumpen laddar ändå
när tanken går under starttemperaturen för sitt varmvattenläge.
Tidigare lämnades läget orört. Hade komfortgolvet eller en planerad
laddning nyss satt Normal eller Lyx låg det kvar, och pumpen laddade redan
vid det lägets högre starttemperatur.

Nu skrivs Ekonomi tillsammans med period 0 varje gång varmvattnet vilar,
oavsett om det är VV-AI, elpriset eller bortaläget som vill det. Står läget
redan på Ekonomi skrivs inget. När vilan är slut skrivs det läge som då
gäller. Det är inget garanterat stopp: pumpen laddar fortfarande under
starttemperaturen för Ekonomi.

Ändringen är i `ha_controls.py`. Upstreams namnbyte från *Stopp* till
*Minimera (period 0)* (1.9.60) är inte med.

### Duschdiagram för två veckor (upstream 1.9.57 del E, `6dfa3f4`)

Med *VV-AI Inlärningscykel* på 2 veckor visar dagkorten och veckografen
både denna vecka och den andra veckan, med samma skala. Timmar som inte är
inlärda än är grå och märkta *Inte inlärt än*. Vid årsskiftet 2026/2027 är
både v. 53 och v. 1 udda, och då visas de jämna veckorna från v. 52.

Med cykeln på 1 vecka visas en vecka, som förut. Diagrammet ändrar inte
styrningen.

Ändringarna är i `engine/vv_ai.py`, `app.js`, `charts.js`, `styles.css` och
`i18n.js`. Övriga delar av 1.9.57 (F–K) är inte med.

---

## 17. Extra rumsgivare i historiken

Version 1.9.56.4.

### Bakgrund

Huset har två zoner: radiatordelen, där luft-luftvärmepumpen och
innegivaren sitter, och golvvärmedelen. Inför samstyrningen i steg 3
behövs temperaturen i båda zonerna över flera dygn. De extra rumsgivarna
lästes bara av i stunden och sparades inte.

### Vad som ändrats

- **Historik:** extra rumsgivare 1 och 2 sparas varje minut, precis som
  innegivaren. Givare som inte är valda sparas som tomma.
- **Rådata (CSV):** exporten för 7 dygn har två nya kolumner,
  `extra_room_1` och `extra_room_2`.
- **Luft-luftsidan:** de valda extra givarna visas som egna brickor och
  som egna linjer i grafens inne-panel, bredvid innegivaren. Verktygstipset
  visar också deras värden.
- **Egna namn:** under *Husprofil* finns två nya fält där givarna kan
  döpas, till exempel *Golvvärmedel*. Namnet syns på luft-luftsidan och i
  listan över entiteter.

Ändringen styr ingenting. Ändringarna är i `history_store.py`,
`air_air_view.js`, `forms.js` och `i18n.js`.

---

## Inte gjort ännu

- Inget av detta är skickat som pull request till upstream.
- Import av en inställningsfil från före 1.9.55 tar tillbaka den gamla
  pausen på 6 timmar.
- COP med flödesmätaren BF1 (EP14) och en jämförelse mellan de tre
  sätten att räkna COP.
- Samstyrning med luft-luftvärmepumpen, steg 3: NibePilot sätter
  börvärdet själv (egen på/av-brytare), tysta timmar som schema, och en
  utetemperaturgräns där F750 tar över. Gränsen kräver data från kallare
  väder.
- Simulerade värden för Väder och Elpris i historiken, för att kunna
  jämföra över flera dygn i efterhand.
