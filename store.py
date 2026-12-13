"""Projekte auf der Festplatte: projekte/<name>/project.json, takes/, assets/, master/."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from pathlib import Path

from script_tools import Section, split_sections

ROOT = Path(__file__).parent / 'projekte'
ROOT.mkdir(exist_ok=True)

EXAMPLE = """## Begrüßung
Herzlich willkommen beim *EDU-AI Podcast*. // Schön, dass Sie dabei sind.
[lächeln, ruhig beginnen]
Heute geht es um eine Frage, die viele Lehrkräfte gerade beschäftigt: // Wie setzen wir KI im Unterricht *sinnvoll* ein?

## Das Problem
Viele Schulen probieren gerade Werkzeuge aus. // Aber oft fehlt ein Plan.
Wer KI nur als Abkürzung nutzt, verschenkt ihr eigentliches Potenzial.

## Verabschiedung
Das war es für heute. // Wenn Ihnen diese Folge gefallen hat, abonnieren Sie den Kanal.
Bis zum nächsten Mal beim *EDU-AI Institut*.
"""


def slug(text: str) -> str:
    s = re.sub(r'[^a-z0-9äöüß]+', '-', text.lower()).strip('-')
    return (s.replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss') or 'projekt')[:60]


def text_hash(text: str) -> str:
    return hashlib.sha1(text.strip().encode()).hexdigest()[:10]


class Project:
    def __init__(self, folder: str):
        self.dir = ROOT / folder
        self.folder = folder
        self.file = self.dir / 'project.json'
        for sub in ('takes', 'assets', 'master'):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.data = json.loads(self.file.read_text('utf-8')) if self.file.exists() else {
            'name': folder, 'script': EXAMPLE, 'takes': {}, 'master': {}}
        self.data.setdefault('takes', {})
        self.data.setdefault('master', {})

    @classmethod
    def create(cls, name: str) -> 'Project':
        base, i = slug(name), 2
        folder = base
        while (ROOT / folder).exists():
            folder, i = f'{base}-{i}', i + 1
        p = cls(folder)
        p.data['name'] = name
        for kind in ('intro', 'outro'):  # Standard-Jingle, im Mastering austauschbar
            std = Path(__file__).parent / 'static' / 'musik' / f'{kind}.mp3'
            if std.exists():
                shutil.copy(std, p.dir / 'assets' / f'{kind}.mp3')
        p.save()
        return p

    @staticmethod
    def list() -> list[tuple[str, str]]:
        out = []
        for f in sorted(ROOT.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if (f / 'project.json').exists():
                out.append((f.name, json.loads((f / 'project.json').read_text('utf-8')).get('name', f.name)))
        return out

    def save(self) -> None:
        self.file.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), 'utf-8')

    @property
    def name(self) -> str:
        return self.data['name']

    @property
    def script(self) -> str:
        return self.data['script']

    @script.setter
    def script(self, value: str) -> None:
        self.data['script'] = value
        self.save()

    def sections(self) -> list[tuple[str, Section]]:
        """(Schlüssel, Abschnitt). Der Schlüssel hängt am Titel, damit Aufnahmen beim Umstellen erhalten bleiben."""
        seen: dict[str, int] = {}
        out = []
        for sec in split_sections(self.script):
            k = slug(sec.title)
            seen[k] = seen.get(k, 0) + 1
            out.append((k if seen[k] == 1 else f'{k}-{seen[k]}', sec))
        return out

    # --- Aufnahmen ---------------------------------------------------------
    def take_path(self, key: str) -> Path | None:
        info = self.data['takes'].get(key)
        if info and (self.dir / 'takes' / info['file']).exists():
            return self.dir / 'takes' / info['file']
        return None

    def store_take(self, key: str, data: bytes, ext: str) -> Path:
        old = self.take_path(key)
        fname = f'{key}_{int(time.time())}.{ext}'
        path = self.dir / 'takes' / fname
        path.write_bytes(data)
        text = dict(self.sections()).get(key)
        self.data['takes'][key] = {'file': fname, 'hash': text_hash(text.text) if text else '',
                                   'time': time.strftime('%d.%m.%Y %H:%M')}
        self.save()
        if old and old != path:
            old.unlink(missing_ok=True)
        return path

    def delete_take(self, key: str) -> None:
        p = self.take_path(key)
        if p:
            p.unlink(missing_ok=True)
        self.data['takes'].pop(key, None)
        self.save()

    def take_outdated(self, key: str, sec: Section) -> bool:
        info = self.data['takes'].get(key)
        return bool(info and info.get('hash') and info['hash'] != text_hash(sec.text))

    def url(self, path: Path) -> str:
        rel = path.relative_to(ROOT).as_posix()
        return f'/projekte/{rel}?v={int(path.stat().st_mtime)}'
