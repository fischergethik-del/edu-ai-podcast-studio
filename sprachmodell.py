"""Austauschbare Sprachmodelle über die OpenAI-kompatible Schnittstelle (aus dem Audiogramm übernommen).

Konfiguration in modelle.toml, Schlüssel in .env-Dateien. Keine Fremdbibliothek nötig.
"""

from __future__ import annotations

import json
import os
import re
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

PROJEKT = Path(__file__).parent

KONFIG = PROJEKT / "modelle.toml"


class ModellFehler(RuntimeError):
    pass


@dataclass(frozen=True)
class Modell:
    id: str
    name: str
    modell: str
    adresse: str
    schluessel: str = ""
    preis_ein: float = 0.0
    preis_aus: float = 0.0

    @property
    def verfuegbar(self) -> bool:
        return not self.schluessel or bool(os.environ.get(self.schluessel))


@dataclass
class Antwort:
    text: str
    tokens_ein: int
    tokens_aus: int
    kosten_usd: float
    dauer_s: float


def _env_datei(pfad: Path) -> None:
    """KEY=VALUE-Zeilen lesen; bereits gesetzte Variablen bleiben unverändert."""
    if not pfad.exists():
        return
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#") and "=" in zeile:
            k, v = zeile.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                os.environ.setdefault(k.strip(), v)


def konfiguration() -> tuple[list[Modell], str | None]:
    if not KONFIG.exists():
        return [], None
    with open(KONFIG, "rb") as f:
        cfg = tomllib.load(f)
    _env_datei(PROJEKT / ".env")
    for eintrag in cfg.get("schluessel_dateien") or []:
        p = Path(eintrag)
        _env_datei(p if p.is_absolute() else (PROJEKT / p).resolve())
    felder = Modell.__dataclass_fields__
    modelle = [Modell(**{k: v for k, v in m.items() if k in felder}) for m in cfg.get("modell", [])]
    return modelle, cfg.get("standard")


def verfuegbare() -> list[Modell]:
    """Modelle mit Schlüssel, das Standardmodell zuerst."""
    modelle, standard = konfiguration()
    frei = [m for m in modelle if m.verfuegbar]
    return sorted(frei, key=lambda m: m.id != standard)


def finden(modell_id: str | None) -> Modell:
    frei = verfuegbare()
    if not frei:
        raise ModellFehler("Kein Sprachmodell mit API-Schlüssel gefunden (modelle.toml, .env). "
                           "Ohne Schlüssel: den Prompt kopieren und selbst in Claude einfügen.")
    if not modell_id:
        return frei[0]
    for m in frei:
        if m.id == modell_id:
            return m
    raise ModellFehler(f"Modell {modell_id!r} ist nicht eingetragen oder hat keinen Schlüssel. "
                       f"Verfügbar: {', '.join(m.id for m in frei)}")


_DENKEN = re.compile(r"<think>.*?</think>", re.S | re.I)


def chat(m: Modell, system: str, nutzer: str, timeout: int = 120, temperatur: float | None = None,
         json_modus: bool = False) -> Antwort:
    """json_modus: Antwort als JSON-Objekt erzwingen (response_format, von DeepSeek, GLM, Qwen unterstützt)."""
    if not m.verfuegbar:
        raise ModellFehler(f"Kein API-Schlüssel für {m.name} ({m.schluessel}).")
    inhalt = {
        "model": m.modell,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": nutzer}],
    }
    if temperatur is not None:
        inhalt["temperature"] = temperatur
    if json_modus:
        inhalt["response_format"] = {"type": "json_object"}
    kopf = {"Content-Type": "application/json"}
    if m.schluessel:
        kopf["Authorization"] = f"Bearer {os.environ[m.schluessel]}"
    req = urllib.request.Request(f"{m.adresse.rstrip('/')}/chat/completions",
                                 data=json.dumps(inhalt).encode("utf-8"), headers=kopf, method="POST")
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            daten = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")[:600]
        raise ModellFehler(f"{m.name} antwortete mit HTTP {e.code}: {text}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise ModellFehler(f"{m.name} nicht erreichbar: {e}") from None
    dauer = time.monotonic() - start
    try:
        text = daten["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError):
        raise ModellFehler(f"Unerwartete Antwort von {m.name}: {str(daten)[:400]}") from None
    text = _DENKEN.sub("", text).strip()
    usage = daten.get("usage") or {}
    ein, aus = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    kosten = (ein * m.preis_ein + aus * m.preis_aus) / 1_000_000
    return Antwort(text, ein, aus, kosten, dauer)
