# Powdertag

Web-App: welches Skigebiet in den nächsten 8 Tagen die besten Verhältnisse hat. Ausgeliefert wird `seite/`.
GitHub erneuert die Skidaten mehrmals täglich und die Flugdaten stündlich (`.github/workflows/wetter.yml`).

Modus Gleitschirm: `flug.py` bewertet jeden Startplatz stündlich. Entscheidungshilfe, keine Flugfreigabe. `flug.json` liegt nur auf der Website, nicht im Verlauf.

Quellen: Open-Meteo (CC BY 4.0), MeteoSchweiz, ECMWF, SLF, Pistenkilometer von bergfex. Schrift Barlow (SIL Open Font License), Karte Leaflet (BSD 2), Höhen Mapzen/Tilezen, Seen und Grenzen Natural Earth.
Eine hohe Punktzahl sagt nichts über die Sicherheit abseits der Piste.
