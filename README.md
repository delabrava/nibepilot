<div align="center">

# NibePilot • F750

**Home Assistant-tillägg för Nibe F750 · Home Assistant add-on for the Nibe F750**

Följ, förstå och styr din F750 direkt i Home Assistant.

[![MIT License](https://img.shields.io/github/license/delabrava/nibepilot?style=flat-square)](LICENSE)
[![Senaste commit](https://img.shields.io/github/last-commit/delabrava/nibepilot?style=flat-square)](https://github.com/delabrava/nibepilot/commits/main)

</div>

> **En fork av [NibePilot](https://github.com/fpow1/nibepilot) av fpow1, anpassad för Nibe F750.** Originalet byggs för en F1245 (bergvärme). Den här versionen är rättad, förenklad och provad på en F750 (frånluftsvärmepump) som är ansluten via NibeGW. Andra pumpar fungerar som i originalet, men testas inte här. Utvecklingen görs med hjälp av AI.

<p align="center">
  <img src="screenshots/01_oversikt.png" alt="NibePilot • F750 – översikt" width="900">
</p>

## Vad gör den?

- **Visar hur pumpen jobbar:** flödesschema i realtid med frånluft och avluft (BT20/BT21), fram- och returledning, varmvatten, kompressorns frekvens, gradminuter, avfrostning och historik.
- **Styr kurvjusteringen efter innetemperaturen** lite i taget, och kan lägga varmvattnet efter hushållets vanor (VV-AI). Elpris och väder kan slås på men är avstängda från början.
- **Förklarar vad den gör:** rutan *Varför styr NibePilot så här?* visar vad som bidrar just nu, och beslutsloggen visar vad som ändrades och varför.
- **Visar energi och kostnad.**

Tillägget startar alltid i **Simulering** och skriver ingenting till pumpen förrän du själv slår på **Skarp drift**.

## Vad skiljer den från originalet?

Allt är beskrivet i detalj, med commits och tester, i [CHANGELOG-fork.md](CHANGELOG-fork.md).

- **Rätt givare på F750:** fram- och returledning läses från BT61/BT62 (`40047`/`40048`), som är de givare F750 faktiskt har.
- **Rätt cirkulationspump:** GP1 läses från `43181` i stället för `43437`.
- **Avfrostning:** en bricka i flödesschemat när pumpen avfrostar (`43066`), och en logg över när den senaste avfrostningen började och hur länge den höll på.
- **Export och import av inställningar** under *Utvecklaralternativ*, för att flytta inställningarna mellan en test- och en skarp installation.
- **Elpriset visas även när prisstyrningen är avstängd.**
- **Enklare gränssnitt:** en del funktioner är dolda, till exempel snabblägen, Bortaläge, elpatronvakt och Duschvakt. De finns kvar i koden men är inte aktuella för forkens behov just nu. Avancerade kurvinställningar och säkerhetsgränser ligger i hopfällbara rutor, och sidan är anpassad för mobilen.

Versionsnumret är originalets plus en fjärde siffra, till exempel `1.9.37.10`, så att Home Assistant ser varje ändring i forken.

## Säkerhet

Automatiken ändrar bara kurvjustering och varmvattenläge, högst 1 K per skrivning, och varje skrivning kontrolleras mot pumpen efteråt. Kurvlutning, stopptemperaturer, min/max framledning och gradminuter ändras aldrig automatiskt. Låt pumpen stå i driftläge **Auto** (meny 4.2). Ändras kurvjusteringen utanför tillägget medan det styr, pausar det i 45 minuter (eller tills värdet är tillbaka) och skickar en avisering i Home Assistant.

## Kom igång

1. Koppla in pumpen i Home Assistant med [Nibe Heat Pump](https://www.home-assistant.io/integrations/nibe_heatpump/) i läge NibeGW (till exempel med [ESPHome](https://github.com/elupus/esphome-nibe)), och slå på entiteterna. Listan finns i [manualen](docs/manual.md).
2. I Home Assistant: **Inställningar → Tillägg → Tilläggsbutik → ⋮ → Arkiv**, lägg till `https://github.com/delabrava/nibepilot`.
3. Installera och starta **NibePilot • F750** och slå på **Visa i sidopanelen**.
4. Följ startguiden: välj **F750**, anslutning **NibeGW** och elområde, och låt den hitta entiteterna.
5. Låt den gå i **Simulering** ett dygn och läs beslutsloggen. Ser det rätt ut kan du slå på **Skarp drift**.

Har du redan originalet installerat är det här ett separat tillägg. Exportera inställningarna i originalet och importera dem här, eller kör startguiden.

## Skärmdumpar

| | |
| :---: | :---: |
| <img src="screenshots/02_varmekurva.png" alt="Värmekurva och gränser" width="440"> | <img src="screenshots/03_inomhus.png" alt="Inomhusreglering" width="440"> |
| Värmekurva och gränser | Inomhusreglering |
| <img src="screenshots/04_varmvatten.png" alt="Varmvatten och VV-AI" width="440"> | <img src="screenshots/05_radgivare.png" alt="Rådgivare och besparing" width="440"> |
| Varmvatten och VV-AI | Rådgivare och besparing |

<p align="center">
  <img src="screenshots/06_oversikt_mobil.png" alt="Översikt i mobilen" width="300"><br>
  Översikten i mobilen
</p>

Skärmdumparna är tagna i demoläget (inbyggd pumpsimulator) med inställningarna från en riktig F750.

## Dokumentation

Manualen kommer från originalet och gäller alla pumpar. Den beskriver inte forkens ändringar, som finns i [CHANGELOG-fork.md](CHANGELOG-fork.md).

- [Manual: kom igång, entiteter och husets givare](docs/manual.md)
- [Anslutning: NibeGW, Modbus TCP och myUplink](docs/anslutning.md)
- [Modeller och register](docs/modellmatris.md)
- [Moduler och funktioner](docs/moduler.md)
- [Originalets versionshistorik](nibepilot/CHANGELOG.md)

## Tack

Hela grunden är [NibePilot](https://github.com/fpow1/nibepilot) av fpow1, under MIT-licens. Fel som finns även i originalet rapporteras där, på [GitHub Issues](https://github.com/fpow1/nibepilot/issues). Vill du stötta originalprojektet kan du [bjuda på en kaffe ☕](https://buymeacoffee.com/S9awGNtJrJ).

---

## English

**A fork of [NibePilot](https://github.com/fpow1/nibepilot) by fpow1, adapted for the Nibe F750.** The original is built for an F1245 (ground source). This version is fixed, simplified and tried on an F750 (exhaust air heat pump) connected through NibeGW. Other pumps work as in the original but are not tested here.

What the fork changes: supply and return from BT61/BT62 (`40047`/`40048`), circulation pump GP1 from `43181`, a defrost badge and defrost log (`43066`), settings export and import, the electricity price shown even with price control off, and a simpler, mobile-friendly UI where some features (away mode, aux heater guard and more) are hidden because they aren't relevant to the maintainer's needs right now. Details: [CHANGELOG-fork.md](CHANGELOG-fork.md) (Swedish).

Install: add `https://github.com/delabrava/nibepilot` as an add-on repository, install **NibePilot • F750**, open it from the sidebar and choose F750 and NibeGW in the setup wizard. It always starts in **Simulation** and writes nothing until you switch on **Active control**. The automation only changes curve offset and hot water mode, at most 1 K per write, verified afterwards.

## Utveckling / Development

Kör lokalt från mappen `nibepilot` med `python3 -m backend.main` (demoläge utan token). Tester körs från repo-roten: `python3 -m unittest discover -s tests`.
