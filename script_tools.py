"""Skript einlesen, in Abschnitte zerlegen, Sprechdauer schätzen."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

WORDS_PER_MINUTE = 140  # ruhiges, deutliches Sprechtempo


@dataclass
class Section:
    title: str
    text: str

    @property
    def words(self) -> int:
        return count_words(self.text)

    def minutes(self, wpm: int = WORDS_PER_MINUTE) -> float:
        return self.words / wpm


def count_words(text: str) -> int:
    clean = re.sub(r'\[[^\]]*\]|//|\*', ' ', text)
    return len(re.findall(r'\w+', clean))


def split_sections(script: str) -> list[Section]:
    """Abschnitte beginnen mit einer Zeile '## Titel'. Text davor wird 'Einstieg'."""
    sections: list[Section] = []
    title, lines = 'Einstieg', []
    for line in script.splitlines():
        m = re.match(r'^\s*#{1,3}\s+(.+)$', line)
        if m:
            if '\n'.join(lines).strip():
                sections.append(Section(title, '\n'.join(lines).strip()))
            title, lines = m.group(1).strip(), []
        else:
            lines.append(line)
    if '\n'.join(lines).strip():
        sections.append(Section(title, '\n'.join(lines).strip()))
    return sections


def read_upload(filename: str, data: bytes) -> str:
    """Liest .txt, .md und .docx. Überschriften aus Word werden zu '## '."""
    name = filename.lower()
    if name.endswith('.docx'):
        import docx  # python-docx
        doc = docx.Document(io.BytesIO(data))
        out = []
        for p in doc.paragraphs:
            style = (p.style.name or '').lower() if p.style is not None else ''
            if style.startswith('heading') or style.startswith('überschrift'):
                out.append(f'## {p.text.strip()}')
            else:
                out.append(p.text)
        return '\n'.join(out)
    for enc in ('utf-8', 'cp1252', 'latin-1'):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', errors='replace')


def fmt_minutes(minutes: float) -> str:
    total = round(minutes * 60)
    return f'{total // 60}:{total % 60:02d} min'
