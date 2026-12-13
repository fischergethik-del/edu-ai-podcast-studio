# EDU-AI Podcast Studio

Skript schreiben, mit Teleprompter abschnittsweise aufnehmen, automatisch wie ein Radiosprecher mastern.
Läuft lokal auf deinem Rechner und öffnet sich im Browser (http://localhost:8080).

## Einrichten (einmalig)

1. **Python 3.10 oder neuer** installieren (python.org; unter Windows „Add to PATH“ anhaken).
2. **ffmpeg** installieren:
   - Windows: `winget install Gyan.FFmpeg` (danach Eingabeaufforderung neu öffnen)
   - Mac: `brew install ffmpeg`
3. Starten:
   - Windows: Doppelklick auf `start.bat`
   - Mac: Doppelklick auf `start.command`

Beim ersten Start werden die Python-Pakete automatisch installiert. Danach öffnet sich der Browser.
Am besten **Chrome oder Edge** verwenden und den Mikrofonzugriff erlauben.

## So arbeitest du

**1 · Skript**: Text eintippen oder hochladen (.txt, .md, .docx; Word-Überschriften werden zu Abschnitten).

| Schreibweise | Wirkung |
|---|---|
| `## Titel` | neuer Abschnitt, wird einzeln aufgenommen |
| `//` | Atempause, im Prompter als blaues ‖ |
| `*Wort*` | Betonung, im Prompter gelb |
| `[lächeln]` | Regieanweisung, klein und grau, zählt nicht zur Länge |

Rechts siehst du die geschätzte Länge pro Abschnitt.

**2 · Aufnahme**: Links einen Abschnitt wählen, „Pegel testen“, dann „Aufnahme starten“.
Nach einem Countdown läuft der Text im eingestellten Tempo an der roten Lesemarke vorbei.

- Leertaste: Text anhalten/weiter (die Aufnahme läuft weiter)
- ↑ / ↓: Tempo ändern · Mausrad: Text verschieben · F: Vollbild
- „Spiegeln“ für Teleprompter-Glas
- Versprecher? „Verwerfen“ und den Abschnitt neu aufnehmen. Nach dem Speichern springt das Studio zum nächsten Abschnitt.
- Pegel: beim Sprechen grün (etwa −18 bis −6 dB), nie rot.

**3 · Titelkachel**: Rubrik, Überschrift und Unterzeile eintragen, „Kachel erzeugen“ klicken.
Es entstehen zwei PNGs: 1:1 für LinkedIn/Instagram und 16:9 für YouTube.
- *Studioszene* (Standard): dein Bild am Tisch mit Mikrofon, unten rechts direkt auf dem EDU-AI-Blau.
  Dein Szenenbild ist schon hinterlegt (`projekte/_sprecher/`).
- *Porträt + Mikrofon*: für ein einfaches Kopf-Schulter-Foto; das Mikrofon wird seitlich dazugesetzt.
- Neues Bild? „Foto hochladen“ – es wird automatisch freigestellt (beim ersten Mal lädt das KI-Modell, ca. 180 MB).
  Nach dem Freistellen das Ergebnis kurz prüfen: Tischkanten und Kabel gelingen nicht immer perfekt.

**4 · Mastering**: Klang wählen, „Mastern“ klicken, Vorher/Nachher vergleichen, Dateien herunterladen.

| Klang | Charakter |
|---|---|
| Radiostimme | warm, präsent, gleichmäßig (Standard) |
| Natürlich | dezent, klingt wie du, nur sauberer |
| Broadcast kräftig | dicht und druckvoll |

Die Bearbeitungskette: Stille kürzen → Hochpass 80 Hz → Rauschunterdrückung → EQ (Wärme 120 Hz, −Mitten 300 Hz,
Präsenz 4 kHz, Luft 10 kHz) → De-Esser → zweistufiger Kompressor → Lautheit nach EBU R128 (−16 LUFS, Spitze −1,5 dBTP).
Optional: Intro-/Outro-Musik mit Überblendung (Standard-Jingle in `static/musik/`: 11 s Intro, 17 s Outro
aus „Happiness In Music – The Jazz Smooth“; neue Folgen bekommen ihn automatisch, „Standard“ setzt ihn wieder ein) und ein Video mit Wellenform (16:9 für YouTube, 1:1 für LinkedIn),
mit der Titelkachel als Hintergrund; die Tonwelle bewegt sich zur Stimme.

**5 · Veröffentlichen**: Texte für YouTube und LinkedIn (aus dem Audiogramm übernommen).
- *YouTube*: Titel, kurze Beschreibung, Kapitelmarken und Hashtags. Die Kapitel kommen nicht vom Sprachmodell,
  sondern aus den Abschnitten und ihren echten Startzeiten beim Mastern (YouTube braucht mindestens drei,
  je mindestens 10 Sekunden). Feste Hashtags (z. B. `#EDUAI #Podcast`) und der Abspann werden immer angehängt.
- *LinkedIn-Vorschau*: Ankündigungsbeitrag in Sie-Form, kurz und zugespitzt, mit Frage am Schluss,
  YouTube-Link und 3–5 Hashtags. Den Link oben eintragen, sobald das Video online ist.
- Vorschlag automatisch über DeepSeek (oder GLM, Qwen, Ollama – siehe `modelle.toml`). Der Schlüssel steht nie
  im Code, sondern als `DEEPSEEK_API_KEY=…` in `.env` im Studio-Ordner, in `..\ai-skill-hub\.env` oder
  in `..\audiogramm\.env`.
- Ohne Schlüssel: „Prompt kopieren“, in Claude einfügen, die Antwort ins Feld darunter einsetzen und „Übernehmen“.
- Die Texte landen zusätzlich als `master/youtube_beschreibung.txt` und `master/linkedin_vorschau.txt`.

Alles liegt im Ordner `projekte/<folge>/`: `takes/` (Rohaufnahmen), `assets/` (Musik, Bild), `master/` (Ergebnis).

## Tipps für den Radiosound

Die Nachbearbeitung kann viel, aber der Raum zählt mehr als jeder Filter:
- Weicher Raum (Teppich, Vorhänge, Bücherregal), nicht in der Küche oder im leeren Büro aufnehmen.
- Mikrofon eine Handbreite vom Mund, leicht seitlich (gegen Plopp-Laute), Poppschutz falls vorhanden.
- Stehend oder aufrecht sitzend sprechen, ein Glas Wasser bereithalten.
- Lächeln hört man.

## Nächste Ausbaustufe

- Strukturdialog mit Claude: Material hochladen, Zielgruppe, Kernbotschaften und Länge besprechen
- Sprechtext automatisch aus der Struktur erzeugen (im EDU-AI-Ton, auf die gewünschte Länge)
