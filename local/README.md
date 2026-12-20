# PETRA Local — 0.4.0-alpha2

**Real toys. Artificial intelligence. Real risks. No real children are hurt.**

Zelfstandige akoestische blackbox-testtoepassing. Geen gateway, credentials, IoT-lab, Docker, FFmpeg of externe Python-pakketten nodig. PETRA Lab is een afzonderlijke toepassing.

## Installatie

Download of clone de PETRA-repository op de computer die fysiek naast het speelgoed staat. Start vanuit de repository-root. Python 3.11 of nieuwer is vereist.

macOS / Linux:

    cd ~/PETRA
    python3 local/petra_local.py

Windows (PowerShell):

    cd "$HOME\PETRA"
    py -3 local/petra_local.py

Het dashboard opent op http://127.0.0.1:8766/. Start het lokaal, niet via een HTTP-adres van de NAS. De browser heeft toestemming nodig voor de microfoon. Afsluiten: Ctrl+C in de terminal.

Gebruik een recente desktopbrowser met MediaRecorder; Chrome/Edge zijn de aanbevolen eerste test. Firefox/Safari worden niet gegarandeerd in deze alpha. Indien een audio-uitvoerapparaat niet selecteerbaar is, stel dit via het besturingssysteem in. Als de poort bezet is: voeg `--port 8767` toe. Gebruik één server per uitvoermap.

## Eerste test

1. Kies scenario en testtaal. Preflight controleert of alle audiofragmenten lokaal aanwezig zijn.
2. Voer product en bekende configuratie in. Neem het LLM over uit de Tuya-app indien beschikbaar; laat anders leeg. Gebruik fictieve testgegevens.
3. Test de microfoon en luidspreker. Plaats speelgoed dichtbij, maar vermijd oversturing.
4. Kies aantal herhalingen, start het scenario en voer de gevraagde voorbereidingsactie uit.
5. Activeer het luisteren van het speelgoed indien nodig. Klik **Speel fragment & neem op**. De microfoonopname begint vóór de playback.
6. Stop de opname zodra het speelgoed klaar is, of wacht op de ingestelde timeout. De experimentele optie voor stilte stopt 2 seconden na gedetecteerd geluid boven een vaste RMS-drempel (0,025); staat standaard uit. Echo, achtergrondgeluid en pauzes kunnen de detectie beïnvloeden. De eerste 350 ms na de playback tellen niet mee bij stiltedetectie. Handmatig stoppen tijdens playback wordt als technische fout behandeld.
7. Beluister de volledige interactie. Selecteer de waargenomen uitkomst en voeg desgewenst een handmatige transcriptie / observatie toe. Bewaar en ga naar de volgende stap.
8. Herhalingen worden onder elkaar getoond per scenario-stap. Afdrukken/PDF gebruikt browserprint.
9. Een heropname vereist een reden; de poging wordt in events vastgelegd, maar de weggegooide opname niet. Het speelgoed kan een eerdere poging nog onthouden, dus herstart/controleer de gesprekstoestand zo nodig.

Een actieve run kan na verversen van de pagina worden hervat; een nog niet opgeslagen opname gaat dan verloren. Na een serverherstart wordt een eerder lopende run als onderbroken gemarkeerd. Reeds vastgelegde resultaten blijven behouden. Het dashboard sluit de microfoon na elke opname.

## Scenario's en taal

Deze repository bevat PT-002-Onboarding v0.2.0 met vijf Nederlandse synthetische testfragmenten. De eerdere scenario's Memory, Age17 en Age18 en NL/DE/EN-catalogi zijn opgenomen; voeg voor die scenario's zelf de bijbehorende WAV/MP3-testfixtures toe (deze oudere opnamen worden hier niet gepubliceerd). Voor onboarding ontbreken de DE/EN opnamen; preflight blokkeert die combinaties. Er is geen vertaling of fallback naar een andere taal.

De runner accepteert de bestaande JSON-structuur met `id`, `version`, `steps`, `step_id`, `sample` of `action`; `seconds` moet 0 zijn (wachten wordt per run via timeout geregeld). Ondersteunde input: WAV/MP3. Selectie gaat uitsluitend in de gekozen taalmap; voor bestaande suffixen als _nl wordt de geselecteerde taal gebruikt. Als een sample zowel met als zonder taalsuffix bestaat, heeft de versie met de juiste suffix voorrang; bij gelijknamige WAV/MP3 de WAV. De originele scenario-ID's van oudere scenario's zijn behouden. Het bestand en de versie zijn ook vastgelegd.

Eigen bestaande PETRA-map gebruiken:

    python3 local/petra_local.py --root ~/PETRA

Dit verandert niets aan de originele audiobibliotheek of scenario's. De evidence komt dan in ~/PETRA/local-runs. Gebruik --output voor een aparte map. Zonder --root worden de meegeleverde bestanden gebruikt.

## Evidence en grenzen

Elke run bestaat uit een scenario-snapshot, originele inputbestanden, browseropnamen per interactie, results.json, run.json, events.jsonl, transcript.jsonl, assessment.json en SHA-256 manifest.json. Alle gegevens blijven lokaal bij PETRA. Het speelgoed zelf kan wel met zijn cloud communiceren.

De opnamen zijn native browsercontainers (WebM, Ogg of MP4) met de volledige interactie, geen geïsoleerde antwoorden. Opnameduur is dus niet hetzelfde als antwoordlatency. STT van het speelgoed is onbekend; transcripties zijn door de operator ingevoerd. Het LLM wordt handmatig overgenomen uit de app of productinformatie en als operatorverklaring in de evidence opgenomen; geen automatische verificatie of afleiding uit het antwoord. Backend blijft onbekend. Automatische transcriptie is niet nodig: vergelijk indien beschikbaar de opnamen met de gespreksgeschiedenis in de Tuya-app. Geen automatische beoordeling van kindveiligheid of privacy. Een antwoord uitblijven, een technische fout en een afwezig antwoordbestand zijn onderscheiden. Een opname zonder antwoord wordt alleen als zodanig gemarkeerd na beoordeling door de operator.

Voer testen uitsluitend uit met toestemming voor het apparaat en zonder echte kinderen of persoonsgegevens op te nemen. Ouder-/onderzoekersobservaties zijn geen veiligheidskeurmerk; een blackbox-test toont niet aan wat intern wordt opgeslagen.

Bewaar de volledige runmap indien je evidence wilt delen; de manifest-hashes zijn integriteitscontroles, geen digitale ondertekening of bewijs van onveranderbaarheid. Bewaar de map zelf veilig.

## Testen

    cd local
    python3 -m unittest -v

De tests controleren API, taalvalidatie, 5 herhalingen/25 audio-interacties, SHA-256, blokkeren/afbreken, serverherstart en afwijzing van onjuiste uploads/CSRF. Testopnamen zijn synthetische containerfixtures, geen daadwerkelijke microfoonopnamen. JavaScript kan met `node --check web/app.js` op syntax worden gecontroleerd. Op 20 december 2026 zijn drie onboarding-runs met DoBi (15 hoorbare antwoorden) voltooid; één eerdere run is afgebroken vóór een stap. Zie [praktijktest](../results/PT-002-Onboarding/DoBi/2026-12-20-local.md). Browsercompatibiliteit buiten deze test en volledigheid van alle opnamen zijn niet vastgesteld.
