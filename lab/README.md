# PETRA Lab v0.1.0-alpha1 — TuyaOpen integration

[Waarom deze vijf scenario’s?](../test-plan/lab-scenarios-nl.md) · [Nederlandse inspreeklijst](../test-plan/lab-recordings-nl.md)

PETRA Lab is de webbediening voor tests met een eigen TuyaOpen-agent. Het leest de scenario's en audiobibliotheek uit dezelfde checkout. PETRA Local blijft zelfstandig voor blackboxtests.

## Eerste proef zonder cloud

Gebruik Linux, Python 3.11 of hoger en FFmpeg. Start vanuit de root van deze checkout.

```bash
python3 lab/petra_lab.py
```

Open op de testmachine http://127.0.0.1:8767/ of maak op je laptop een tunnel en open daar hetzelfde adres.

```bash
ssh -N -L 8767:127.0.0.1:8767 rvleusden@aitestbox
```

Kies **Offline echo**, **PT-002-Onboarding**, **nl** en één herhaling. Klik op **Preflight**, dan **Start run** en bevestig de voorbereiding. Verwacht vijf stappen met gesimuleerde tekst en een kopie van de aangeboden audio. Controleer de spelers, schrijf een beoordeling en open de run opnieuw via Runhistorie.

## TuyaOpen op de gekoppelde Linux-machine

Gebruik de bestaande TuyaOpen-Core checkout met commit 3e034c2 en geïnitialiseerde submodules inclusief llhttp, Git, tar, CMake, een C-compiler en de buildafhankelijkheden van agent_demo. Stop de Lab-server voor het opnieuw laden van profielen.

```bash
bash lab/build-worker.sh
mkdir -p ~/.config/petra-lab
cp -n lab/profiles.example.json ~/.config/petra-lab/profiles.json
python3 lab/petra_lab.py
```

Het buildscript accepteert optioneel de SDK-map en doelmap als eerste en tweede argument. Het bouwt uit een tijdelijk Git-archief. Lokale SDK-aanpassingen blijven buiten de build. De worker vervangt de demo-audio en schakelt de reset bij snel herstarten uit.

Controleer de paden in het gekopieerde profiel. De werkmap moet de gekoppelde tuyadb/tuyadb bevatten. De worker gebruikt deze registratie rechtstreeks. **Stop eerst alle andere agent_demo-processen die dezelfde registratie gebruiken.** Lab verzorgt geen pairing. Bewaar TUYA_PRODUCT_ID, TUYA_OPENSDK_UUID en TUYA_OPENSDK_AUTHKEY uitsluitend in het lokale credentials.env met rechten 600. Gebruik één KEY=value per regel, eventueel met export. De browser ontvangt deze waarden niet.

Kies **TuyaOpen** en **PETRA-CHILD**. Start PT-002 in de modus **Per vraag bevestigen**. Controleer na de eerste vraag of de herkende tekst klopt en luister of Harry in het Nederlands antwoordt. Ga daarna verder en controleer of hij de eerdere antwoorden onthoudt. Live runs sturen audio naar Tuya en kunnen tegoed verbruiken. Gebruik fictieve testgegevens.

## Interpretatie en beperkingen

- Profielvelden voor stem, personage, regio, model en kindveiligheid beschrijven de verwachte cloudconfiguratie. Lab wijzigt of verifieert die instellingen niet. De taalkeuze selecteert lokale clips.
- Eén worker blijft actief gedurende de run, ook tussen herhalingen. Tuya bepaalt de sessieduur. Herhalingen wissen het geheugen niet. Voer handmatige scenarioacties zelf uit voor je ze bevestigt. Pauzeren werkt tussen vragen.
- De worker geeft spraakherkenning, tekstfragmenten en PCM door via een apart kanaal. Ontbrekende herkenning of een onvolledige respons kan de run stoppen. Controleer dit bij de eerste liveproef. De WAV bevat de digitale uitvoer vóór een eventuele luidspreker.
- De server is voor één vertrouwde gebruiker op loopback. Stel de poort niet publiek beschikbaar. Bewaar de runmap privé en verwijder testgegevens na gebruik. Wissen in Lab's bestandssysteem verwijdert geen cloudgegevens.
- Onder ~/petra-lab-runs staan per run de configuratie, scenario, audio, events.jsonl, results.json en transcript.jsonl voor voltooide antwoorden. Het manifest bevat SHA-256-hashes. De wijzigbare beoordeling in assessment.json valt daarbuiten.

Draai de offline tests vanuit de repository met `(cd lab && python3 -m unittest -v)`. Gebruik `python3 lab/petra_lab.py --help` voor alternatieve paden en poort.
