"""Begleittexte zur fertigen Folge: YouTube-Beschreibung mit Kapiteln und Hashtags, LinkedIn-Vorschau.

Aufbau wie im Audiogramm: Grundlage ist das Skript (es wurde ja wörtlich eingesprochen).
Zwei Wege:
  - direkt über ein Sprachmodell aus modelle.toml (Standard: DeepSeek)
  - Prompt zum Kopieren, z. B. für Claude; die Antwort wird danach eingefügt
Kapitelmarken werden nicht vom Modell geraten, sondern aus den Startzeiten beim Mastern gesetzt.
"""
from __future__ import annotations

import re

import sprachmodell
from script_tools import Section

STIL = """Stil:
- Direkt, zugespitzt, selbstbewusst: kurze Sätze. Die stärkste These steht vorn.
- Keine Floskeln, kein Marketing-Sprech, keine Superlative ohne Grund, keine Emojis.
- Die Leserinnen und Leser werden gesiezt („Sie“), durchgehend.
- Inhalt nur aus dem Skript; nichts erfinden (keine Zahlen, Namen oder Zitate, die dort nicht stehen).
- Hashtags deutsch oder gängig englisch, keine Fantasie-Hashtags."""

YOUTUBE_SYSTEM = f"""Sie schreiben YouTube-Beschreibungen für einen deutschsprachigen Podcast des \
EDU AI Instituts (Bildung, Führung, Künstliche Intelligenz). Grundlage ist das Sprechskript der Folge.

{STIL}

Liefern Sie:
1. TITEL: ein Videotitel, höchstens 70 Zeichen, konkret und neugierig machend, kein Clickbait.
2. BESCHREIBUNG: 2 bis 4 kurze Sätze (40 bis 80 Wörter). Der erste Satz muss allein in der \
Vorschau tragen (YouTube zeigt nur etwa 150 Zeichen). Danach, worum es geht und was die \
Zuschauer mitnehmen.
3. HASHTAGS: 3 bis 5 Hashtags, der wichtigste zuerst (YouTube zeigt die ersten drei über dem Titel).

Antworten Sie ausschließlich in genau dieser Form, ohne Vorbemerkung:
TITEL: …
BESCHREIBUNG:
…
HASHTAGS: #… #… #…"""

LINKEDIN_SYSTEM = f"""Sie schreiben LinkedIn-Beiträge, die eine neue Folge eines deutschsprachigen \
Podcasts des EDU AI Instituts (Bildung, Führung, Künstliche Intelligenz) ankündigen. Der Beitrag \
ist eine Vorschau: Er macht neugierig, verrät aber nicht alles. Grundlage ist das Sprechskript.

{STIL}
- Jeder Satz bekommt eine eigene Zeile; Absätze durch eine Leerzeile.

Aufbau:
1. Erste Zeile: eine provokante, aber haltbare These aus der Folge.
2. Zwei bis vier kurze Zeilen, die zeigen, worum es in der Folge geht und was offen bleibt.
3. Eine offene Frage an die Leser, auf die man in den Kommentaren antworten möchte.
4. Die Zeile „Ganze Folge auf YouTube: <Link>“.
5. Eine Zeile mit 3 bis 5 passenden Hashtags.

Insgesamt 60 bis 120 Wörter. Wörtliche Zitate nur, wenn sie genau so im Skript stehen.
Geben Sie ausschließlich den fertigen Beitragstext aus, ohne Vorbemerkung."""


def sprechtext(text: str) -> str:
    """Skript ohne Regieanweisungen, Pausenzeichen und Betonungssterne."""
    text = re.sub(r'\[[^\]]*\]', ' ', text)
    text = text.replace('//', ' ').replace('*', '')
    return re.sub(r'[ \t]+', ' ', text).strip()


def zeit(sek: float) -> str:
    sek = int(round(sek))
    h, rest = divmod(sek, 3600)
    return f'{h}:{rest // 60:02d}:{rest % 60:02d}' if h else f'{rest // 60}:{rest % 60:02d}'


def kapitel(starts: list[tuple[float, str]]) -> str:
    """YouTube-Kapitel: erste Marke 0:00, mindestens drei, jedes mindestens 10 s lang."""
    if len(starts) < 3:
        return ''
    marken = [(0.0, starts[0][1])] + list(starts[1:])
    if any(b[0] - a[0] < 10 for a, b in zip(marken, marken[1:])):
        return ''
    return '\n'.join(f'{zeit(t)} {titel}' for t, titel in marken)


def _folgeninfo(name: str, titel: str, unterzeile: str, sections: list[Section]) -> str:
    zeilen = [f'Podcastfolge: {name}']
    if titel and titel != name:
        zeilen.append('Überschrift der Titelkachel: ' + titel.replace('|', ' '))
    if unterzeile:
        zeilen.append('Unterzeile: ' + unterzeile.replace('|', ' '))
    zeilen.append('\nSprechskript:')
    for s in sections:
        zeilen.append(f'\n## {s.title}\n{sprechtext(s.text)}')
    return '\n'.join(zeilen)


def youtube_nutzer(name, titel, unterzeile, sections) -> str:
    return _folgeninfo(name, titel, unterzeile, sections)


def linkedin_nutzer(name, titel, unterzeile, sections, link: str) -> str:
    return f'YouTube-Link: {link or "[YouTube-Link folgt]"}\n' + _folgeninfo(name, titel, unterzeile, sections)


def prompt(system: str, nutzer: str) -> str:
    """Alles in einem Text zum Kopieren in ein Chatfenster."""
    return f'{system}\n\n---\n\n{nutzer}\n'


def youtube_lesen(antwort: str) -> dict:
    """TITEL/BESCHREIBUNG/HASHTAGS aus der Antwort holen; ohne Marken gilt alles als Beschreibung."""
    antwort = antwort.strip().strip('`').strip()
    t = re.search(r'^\s*\**TITEL\**\s*:\s*(.+)$', antwort, re.M | re.I)
    b = re.search(r'^\s*\**BESCHREIBUNG\**\s*:\s*(.*?)(?=^\s*\**HASHTAGS\**\s*:|\Z)', antwort, re.M | re.S | re.I)
    h = re.search(r'^\s*\**HASHTAGS\**\s*:\s*(.+)$', antwort, re.M | re.I)
    tags = re.findall(r'#[\wÄÖÜäöüß]+', h.group(1) if h else (antwort if not b else ''))
    return {
        'titel': t.group(1).strip().strip('"„“') if t else '',
        'beschreibung': b.group(1).strip() if b else (antwort if not t else ''),
        'hashtags': tags,
    }


def hashtags_mischen(*gruppen) -> str:
    """Hashtags aus mehreren Quellen, ohne Dubletten (Groß/klein egal), Reihenfolge bleibt."""
    out, seen = [], set()
    for g in gruppen:
        for tag in (re.findall(r'#?[\wÄÖÜäöüß]+', g) if isinstance(g, str) else g):
            tag = '#' + tag.lstrip('#')
            if len(tag) > 1 and tag.lower() not in seen:
                seen.add(tag.lower())
                out.append(tag)
    return ' '.join(out)


def youtube_text(beschreibung: str, kapitel_text: str, hashtags: str, abspann: str) -> str:
    teile = [beschreibung.strip()]
    if kapitel_text:
        teile.append('Kapitel\n' + kapitel_text)
    if abspann.strip():
        teile.append(abspann.strip())
    if hashtags.strip():
        teile.append(hashtags.strip())
    return '\n\n'.join(teile) + '\n'


def erzeugen(system: str, nutzer: str, modell_id: str | None) -> sprachmodell.Antwort:
    m = sprachmodell.finden(modell_id)
    antwort = sprachmodell.chat(m, system, nutzer, temperatur=0.8)
    if not antwort.text:
        raise sprachmodell.ModellFehler(f'{m.name} hat einen leeren Text geliefert.')
    return antwort
