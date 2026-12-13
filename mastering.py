"""Radio-Mastering mit ffmpeg.

Kette: Stille kürzen -> Hochpass -> Rauschunterdrückung -> EQ (Wärme, Mitten
raus, Präsenz, Luft) -> De-Esser -> Kompressor (zweistufig) -> Lautheit
(EBU R128, zwei Durchgänge) -> optional Intro/Outro -> MP3/WAV/MP4.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'
SR = 48000
XFADE = 1.5  # Überblendung Musik/Stimme in Sekunden


@dataclass
class Preset:
    name: str
    description: str
    highpass: int = 80
    warmth_db: float = 2.0          # ~120 Hz, Nahbesprechungs-Wärme
    mud_cut_db: float = -3.0        # ~300 Hz, gegen "Pappkarton"-Klang
    presence_db: float = 3.0        # ~4 kHz, Verständlichkeit
    air_db: float = 2.0             # ab 10 kHz, Glanz
    deesser: float = 0.4            # 0..1
    leveler: bool = True            # langsamer Vorkompressor
    comp_threshold_db: float = -20
    comp_ratio: float = 3.0


PRESETS: dict[str, Preset] = {
    'radio': Preset('Radiostimme', 'Warm, präsent, gleichmäßig. Der Standard für Moderation.'),
    'natuerlich': Preset('Natürlich', 'Dezente Bearbeitung, klingt wie du, nur sauberer.',
                         warmth_db=1.0, mud_cut_db=-2.0, presence_db=1.5, air_db=1.0,
                         deesser=0.25, leveler=False, comp_threshold_db=-18, comp_ratio=2.0),
    'broadcast': Preset('Broadcast kräftig', 'Dichter, druckvoller Sound wie bei Werbesprechern.',
                        warmth_db=3.0, mud_cut_db=-4.0, presence_db=4.0, air_db=3.0,
                        deesser=0.55, comp_threshold_db=-24, comp_ratio=4.0),
}


@dataclass
class MasterSettings:
    preset: str = 'radio'
    denoise: int = 12               # dB Rauschreduktion, 0 = aus
    target_lufs: float = -16.0      # Podcast-Standard
    true_peak: float = -1.5
    pause_s: float = 0.8            # Pause zwischen Abschnitten
    trim_silence: bool = True
    intro: Path | None = None
    outro: Path | None = None
    video: str | None = None        # None, '16:9' oder '1:1'
    cover: Path | None = None
    wave_box: tuple | None = None    # (x, y, w, h) für die Wellenform im Video


@dataclass
class MasterResult:
    raw: Path
    mp3: Path
    wav: Path | None = None
    mp4: Path | None = None
    loudness: dict = field(default_factory=dict)
    duration_s: float = 0.0
    starts: list[float] = field(default_factory=list)  # Beginn jeder Aufnahme im Master (s)


class MasteringError(RuntimeError):
    pass


def _run(args: list[str]) -> str:
    proc = subprocess.run([FFMPEG, '-hide_banner', '-y', *args],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if proc.returncode != 0:
        raise MasteringError(proc.stderr[-2000:])
    return proc.stderr


def voice_chain(p: Preset, denoise: int) -> str:
    f = [f'highpass=f={p.highpass}:poles=2']
    if denoise > 0:
        f.append(f'afftdn=nr={denoise}:nf=-45:tn=1')
    f += [
        f'equalizer=f=120:t=q:w=1.0:g={p.warmth_db}',
        f'equalizer=f=300:t=q:w=1.2:g={p.mud_cut_db}',
        f'equalizer=f=4000:t=q:w=1.0:g={p.presence_db}',
        f'highshelf=f=10000:g={p.air_db}',
    ]
    if p.deesser > 0:
        f.append(f'deesser=i={p.deesser}:m=0.5:f=0.5:s=o')
    if p.leveler:
        f.append('acompressor=threshold=-26dB:ratio=2:attack=50:release=600:knee=6')
    f.append(f'acompressor=threshold={p.comp_threshold_db}dB:ratio={p.comp_ratio}'
             f':attack=5:release=120:knee=4:makeup=2')
    return ','.join(f)


def _measure(src: Path, filters: str, s: MasterSettings) -> dict:
    lf = f'loudnorm=I={s.target_lufs}:TP={s.true_peak}:LRA=11:print_format=json'
    chain = f'{filters},{lf}' if filters else lf
    err = _run(['-i', str(src), '-af', chain, '-f', 'null', '-'])
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', err, re.S)
    if not m:
        raise MasteringError('Lautheitsmessung fehlgeschlagen.')
    return json.loads(m.group(0))


def _loudnorm(s: MasterSettings, meas: dict) -> str:
    return (f'loudnorm=I={s.target_lufs}:TP={s.true_peak}:LRA=11'
            f':measured_I={meas["input_i"]}:measured_TP={meas["input_tp"]}'
            f':measured_LRA={meas["input_lra"]}:measured_thresh={meas["input_thresh"]}'
            f':offset={meas["target_offset"]}:linear=true')


def duration(path: Path) -> float:
    err = _run(['-i', str(path), '-f', 'null', '-'])
    times = re.findall(r'time=(\d+):(\d+):([\d.]+)', err)
    if not times:
        return 0.0
    h, m, sec = times[-1]
    return int(h) * 3600 + int(m) * 60 + float(sec)


def build_raw(takes: list[Path], out: Path, s: MasterSettings) -> tuple[Path, list[float]]:
    """Fügt die Abschnittsaufnahmen mit Pausen zu einer WAV zusammen.

    Gibt zusätzlich die Startzeit jeder Aufnahme zurück (für Kapitelmarken)."""
    if not takes:
        raise MasteringError('Keine Aufnahmen vorhanden.')
    trim = ('silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.25,'
            'areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.4,areverse,'
            if s.trim_silence else '')
    parts, starts, pos = [], [], 0.0
    for i, t in enumerate(takes):
        part = out.with_name(f'_teil{i}.wav')
        _run(['-i', str(t), '-af', f'aresample={SR},aformat=sample_fmts=fltp:channel_layouts=mono,{trim}anull',
              '-ar', str(SR), '-c:a', 'pcm_s24le', str(part)])
        parts.append(part)
        starts.append(round(pos, 2))
        pos += duration(part) + s.pause_s
    args = [a for p in parts for a in ('-i', str(p))]
    graph = ';'.join(f'[{i}:a]anull' + (f',apad=pad_dur={s.pause_s}' if i < len(parts) - 1 else '') + f'[a{i}]'
                     for i in range(len(parts)))
    concat = ''.join(f'[a{i}]' for i in range(len(parts)))
    graph += f';{concat}concat=n={len(parts)}:v=0:a=1[out]'
    _run([*args, '-filter_complex', graph, '-map', '[out]', '-ar', str(SR), '-c:a', 'pcm_s24le', str(out)])
    for p in parts:
        p.unlink(missing_ok=True)
    return out, starts


def _prepare_music(src: Path, out: Path, s: MasterSettings) -> Path:
    """Musik leiser als die Stimme einpegeln (Ziel minus 4 LU)."""
    target = s.target_lufs - 4
    _run(['-i', str(src), '-af', f'loudnorm=I={target}:TP=-2:LRA=11', '-ar', str(SR),
          '-ac', '1', '-c:a', 'pcm_s24le', str(out)])
    return out


def master(takes: list[Path], out_dir: Path, s: MasterSettings, basename: str = 'podcast') -> MasterResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    preset = PRESETS.get(s.preset, PRESETS['radio'])
    raw, starts = build_raw(takes, out_dir / f'{basename}_roh.wav', s)

    # Stimme bearbeiten, dann Lautheit in zwei Durchgängen exakt treffen
    chain = voice_chain(preset, s.denoise)
    voice = out_dir / f'{basename}_stimme.wav'
    _run(['-i', str(raw), '-af', chain, '-ar', str(SR), '-c:a', 'pcm_s24le', str(voice)])

    # Intro/Outro anhängen (mit Überblendung)
    mix = voice
    if s.intro or s.outro:
        inputs, labels = [], []
        if s.intro:
            inputs.append(_prepare_music(s.intro, out_dir / '_intro.wav', s))
            shift = max(0.0, duration(inputs[-1]) - XFADE)
            starts = [round(t + shift, 2) for t in starts]
        inputs.append(voice)
        if s.outro:
            inputs.append(_prepare_music(s.outro, out_dir / '_outro.wav', s))
        args = [a for p in inputs for a in ('-i', str(p))]
        graph, last = [], '[0:a]'
        for i in range(1, len(inputs)):
            graph.append(f'{last}[{i}:a]acrossfade=d={XFADE}:c1=tri:c2=tri[x{i}]')
            last = f'[x{i}]'
        mix = out_dir / f'{basename}_mix.wav'
        _run([*args, '-filter_complex', ';'.join(graph), '-map', last,
              '-ar', str(SR), '-c:a', 'pcm_s24le', str(mix)])

    meas = _measure(mix, '', s)
    final_wav = out_dir / f'{basename}_master.wav'
    _run(['-i', str(mix), '-af', _loudnorm(s, meas), '-ar', str(SR), '-c:a', 'pcm_s24le', str(final_wav)])

    # Nachkorrektur, falls loudnorm das Ziel nicht ganz trifft (z. B. bei sehr kurzen Dateien)
    check = _measure(final_wav, '', s)
    diff = s.target_lufs - float(check['input_i'])
    if abs(diff) > 0.3:
        fixed = out_dir / f'{basename}_fix.wav'
        limit = 10 ** (s.true_peak / 20)
        _run(['-i', str(final_wav), '-af', f'volume={diff:.2f}dB,alimiter=limit={limit:.4f}:level=false',
              '-ar', str(SR), '-c:a', 'pcm_s24le', str(fixed)])
        fixed.replace(final_wav)

    mp3 = out_dir / f'{basename}.mp3'
    _run(['-i', str(final_wav), '-c:a', 'libmp3lame', '-b:a', '192k', '-ac', '1', str(mp3)])

    result = MasterResult(raw=raw, mp3=mp3, starts=starts)
    result.loudness = _measure(final_wav, '', s)
    result.duration_s = duration(final_wav)

    if s.video:
        result.mp4 = make_video(final_wav, out_dir / f'{basename}.mp4', s.video, s.cover, s.wave_box)
    result.wav = final_wav  # verlustfreie Master-Datei, auch für den A/B-Vergleich
    for tmp in (voice, out_dir / '_intro.wav', out_dir / '_outro.wav', out_dir / f'{basename}_mix.wav'):
        if tmp.exists() and tmp != final_wav:
            tmp.unlink()
    return result


def make_video(audio: Path, out: Path, fmt: str = '16:9', cover: Path | None = None,
               wave_box: tuple | None = None) -> Path:
    """Standbild (oder EDU-AI-Blau) mit Wellenform, für YouTube (16:9) oder LinkedIn (1:1)."""
    w, h = (1920, 1080) if fmt == '16:9' else (1080, 1080)
    wave_w, wave_h = int(w * 0.7), 220
    wx, wy = None, None
    if wave_box:
        wx, wy, wave_w, wave_h = (int(v) for v in wave_box)
    if cover:
        bg = ['-loop', '1', '-framerate', '25', '-i', str(cover)]
        bg_f = (f'[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,'
                f'crop={w}:{h},format=rgba[bg]')
    else:
        bg = ['-f', 'lavfi', '-i', f'color=c=0x0B1F3A:s={w}x{h}:r=25']
        bg_f = '[0:v]format=rgba[bg]'
    graph = (f'{bg_f};[1:a]showwaves=s={wave_w}x{wave_h}:mode=cline:rate=25:'
             f'colors=0xC8DCFF@0.9:scale=sqrt:draw=full,format=rgba[wv];'
             + (f'[bg][wv]overlay={wx}:{wy}:shortest=1:format=rgb,format=yuv420p[v]' if wave_box else
              f'[bg][wv]overlay=(W-w)/2:H-h-{int(h * 0.1)}:shortest=1:format=rgb,format=yuv420p[v]'))
    _run([*bg, '-i', str(audio), '-filter_complex', graph, '-map', '[v]', '-map', '1:a',
          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p',
          '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(out)])
    return out
