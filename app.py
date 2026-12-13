"""EDU-AI Podcast Studio – Skript, Teleprompter-Aufnahme und Radio-Mastering.

Start:  python app.py   ->  öffnet http://localhost:8080 im Browser
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

from fastapi import Request
from fastapi.responses import PlainTextResponse
from nicegui import app, run, ui

import cover
import mastering
import sprachmodell
import texte
from script_tools import count_words, fmt_minutes, read_upload
from store import ROOT, Project

BASE = Path(__file__).parent
NAVY = '#0B1F3A'
app.add_static_files('/static', BASE / 'static')
app.add_static_files('/projekte', ROOT)


# --- Aufnahme-Upload aus dem Browser -------------------------------------------
@app.post('/api/take/{folder}/{key}')
async def upload_take(folder: str, key: str, request: Request, ext: str = 'webm'):
    if not (ROOT / folder / 'project.json').exists() or not re.fullmatch(r'[a-z0-9-]+', key):
        return PlainTextResponse('Unbekanntes Projekt oder Abschnitt', status_code=404)
    if ext not in ('webm', 'ogg', 'm4a'):
        ext = 'webm'
    data = await request.body()
    if len(data) < 1000:
        return PlainTextResponse('Aufnahme ist leer', status_code=400)
    Project(folder).store_take(key, data, ext)
    return PlainTextResponse('ok')


def prompter_html(title: str, text: str) -> str:
    """Sprechtext für den Teleprompter: *Betonung*, // Pause, [Regie]."""
    out = [f'<p class="title">{html.escape(title)}</p>']
    for para in re.split(r'\n\s*\n|\n', text):
        if not para.strip():
            continue
        p = html.escape(para.strip())
        p = re.sub(r'\[([^\]]*)\]', r'<span class="regie">[\1]</span>', p)
        p = re.sub(r'\*([^*]+)\*', r'<em>\1</em>', p)
        p = p.replace('//', '<span class="pause">‖</span>')
        out.append(f'<p>{p}</p>')
    return ''.join(out)


@ui.page('/')
async def index(p: str = ''):
    ui.add_head_html('<link rel="stylesheet" href="/static/prompter.css">'
                     '<script src="/static/prompter.js"></script>')
    ui.colors(primary=NAVY)
    ui.query('body').style('background:#f3f5f9')

    projects = Project.list()
    if not projects:
        Project.create('Erste Folge')
        projects = Project.list()
    folder = p if p in dict(projects) else projects[0][0]
    proj = Project(folder)

    # --- Kopfzeile ---------------------------------------------------------
    with ui.header().classes('items-center gap-4 px-6').style(f'background:{NAVY}'):
        ui.label('EDU-AI').classes('text-xl font-bold tracking-wide')
        ui.label('Podcast Studio').classes('text-xl font-light')
        ui.space()
        ui.select(dict(projects), value=folder, label='Folge',
                  on_change=lambda e: ui.navigate.to(f'/?p={e.value}')) \
            .props('dark dense outlined options-dense').classes('w-64')

        async def new_project():
            with ui.dialog() as dlg, ui.card().classes('w-96'):
                ui.label('Neue Folge').classes('text-lg font-bold')
                name = ui.input('Titel der Folge').classes('w-full').props('autofocus')
                with ui.row().classes('w-full justify-end'):
                    ui.button('Abbrechen', on_click=dlg.close).props('flat')
                    ui.button('Anlegen', on_click=lambda: dlg.submit(name.value))
            title = await dlg
            if title and title.strip():
                newp = Project.create(title.strip())
                ui.navigate.to(f'/?p={newp.folder}')

        ui.button('Neue Folge', icon='add', on_click=new_project).props('flat color=white')

    with ui.tabs().classes('w-full bg-white shadow-sm') as tabs:
        t_script = ui.tab('1 · Skript', icon='description')
        t_rec = ui.tab('2 · Aufnahme', icon='mic')
        t_cover = ui.tab('3 · Titelkachel', icon='image')
        t_master = ui.tab('4 · Mastering', icon='graphic_eq')
        t_pub = ui.tab('5 · Veröffentlichen', icon='campaign')

    with ui.tab_panels(tabs, value=t_script, animated=False).props('keep-alive').classes('w-full bg-transparent') as panels:
        # =================== 1 · SKRIPT ===================
        with ui.tab_panel(t_script):
            with ui.row().classes('w-full gap-6 no-wrap items-start'):
                with ui.column().classes('grow'):
                    with ui.row().classes('items-center gap-3'):
                        async def on_upload(e):
                            text = read_upload(e.file.name, await e.file.read())
                            editor.value = text
                            ui.notify(f'„{e.file.name}“ geladen', type='positive')
                        ui.upload(label='Skript hochladen (.txt, .md, .docx)', auto_upload=True,
                                  on_upload=on_upload).props('accept=".txt,.md,.docx" flat bordered') \
                            .classes('w-80 compact-up')
                        ui.label('Gespeichert wird automatisch.').classes('text-gray-500 text-sm')
                    editor = ui.textarea(value=proj.script).classes('w-full') \
                        .props('outlined autogrow input-style="min-height:60vh;font-family:ui-monospace,monospace;font-size:15px;line-height:1.6"')

                with ui.card().classes('w-96 shrink-0'):
                    ui.label('Überblick').classes('text-lg font-bold')
                    wpm = ui.number('Sprechtempo (Wörter/Minute)', value=140, min=90, max=200, step=5) \
                        .classes('w-full')

                    @ui.refreshable
                    def overview():
                        secs = proj.sections()
                        words = sum(s.words for _, s in secs)
                        rate = wpm.value or 140
                        ui.label(f'{len(secs)} Abschnitte · {words} Wörter · ca. {fmt_minutes(words / rate)}') \
                            .classes('font-medium')
                        for _, s in secs:
                            with ui.row().classes('w-full justify-between text-sm no-wrap'):
                                ui.label(s.title).classes('truncate')
                                ui.label(fmt_minutes(s.words / rate)).classes('text-gray-500 shrink-0')
                    overview()
                    wpm.on_value_change(overview.refresh)
                    ui.separator()
                    ui.markdown('''**Schreibweise**

- `## Titel` beginnt einen neuen Abschnitt (wird einzeln aufgenommen)
- `//` Atempause, im Prompter als **‖**
- `*Wort*` betonen, im Prompter gelb
- `[lächeln]` Regieanweisung, klein und grau, wird nicht mitgezählt''').classes('text-sm')

            def on_edit():
                proj.script = editor.value
                overview.refresh()
                sections_list.refresh()
            editor.on('update:model-value', on_edit, throttle=1.0, leading_events=False)

        # =================== 2 · AUFNAHME ===================
        with ui.tab_panel(t_rec):
            current = {'key': None}
            with ui.row().classes('w-full gap-6 no-wrap items-start'):
                with ui.column().classes('w-80 shrink-0 gap-2'):
                    ui.label('Abschnitte').classes('text-lg font-bold')

                    @ui.refreshable
                    def sections_list():
                        secs = proj.sections()
                        if not secs:
                            ui.label('Noch kein Skript. Bitte unter „1 · Skript“ Text eingeben.') \
                                .classes('text-gray-500')
                        for key, sec in secs:
                            take = proj.take_path(key)
                            active = key == current['key']
                            card = ui.card().classes('w-full cursor-pointer p-3') \
                                .style(f'border-left:5px solid {"#2a9d5c" if take else "#c5ccd8"};'
                                       + ('outline:2px solid #0B1F3A;' if active else ''))
                            card.on('click', lambda k=key: select(k))
                            with card:
                                with ui.row().classes('w-full items-center no-wrap'):
                                    ui.icon('check_circle' if take else 'radio_button_unchecked',
                                            color='positive' if take else 'grey').classes('text-xl')
                                    ui.label(sec.title).classes('font-medium grow truncate')
                                    ui.label(fmt_minutes(sec.minutes())).classes('text-xs text-gray-500')
                                if take:
                                    if proj.take_outdated(key, sec):
                                        ui.label('Text seit der Aufnahme geändert').classes('text-xs text-orange-700')
                                    ui.audio(proj.url(take)).classes('w-full').style('height:34px')
                                    with ui.row().classes('w-full justify-between items-center'):
                                        ui.label(proj.data['takes'][key].get('time', '')).classes('text-xs text-gray-500')
                                        ui.button(icon='delete', on_click=lambda k=key: remove_take(k)) \
                                            .props('flat dense round size=sm color=grey').tooltip('Aufnahme löschen')
                        done = sum(1 for k, _ in secs if proj.take_path(k))
                        ui.label(f'{done} von {len(secs)} aufgenommen').classes('text-sm text-gray-600 mt-2')
                    sections_list()

                with ui.column().classes('grow'):
                    root = ui.element('div').classes('w-full')
                    ui.label('Tipp: Mikrofon etwa eine Handbreite vom Mund, leicht seitlich. '
                             'Der Pegel sollte beim Sprechen grün sein und nie rot werden.') \
                        .classes('text-sm text-gray-600')

            async def select(key: str):
                secs = dict(proj.sections())
                if key not in secs:
                    return
                if await ui.run_javascript('Prompter.isRecording()'):
                    ui.notify('Bitte erst die laufende Aufnahme beenden.', type='warning')
                    return
                current['key'] = key
                sec = secs[key]
                ui.run_javascript(
                    f'Prompter.load({json.dumps(proj.folder)}, {json.dumps(key)}, '
                    f'{json.dumps(prompter_html(sec.title, sec.text))}, {count_words(sec.text)})')
                sections_list.refresh()

            def remove_take(key: str):
                proj.delete_take(key)
                sections_list.refresh()
                ui.notify('Aufnahme gelöscht')

            async def on_saved(e):
                key = e.args.get('key') if isinstance(e.args, dict) else None
                proj.data = Project(proj.folder).data  # vom Upload-Endpunkt neu geschrieben
                ui.notify('Aufnahme gespeichert', type='positive')
                keys = [k for k, _ in proj.sections()]
                nxt = next((k for k in keys[keys.index(key) + 1:] if not proj.take_path(k)), None) \
                    if key in keys else None
                if nxt:
                    await select(nxt)
                else:
                    sections_list.refresh()
                    if all(proj.take_path(k) for k in keys):
                        ui.notify('Alle Abschnitte aufgenommen. Weiter mit „4 · Mastering“.', type='info')
            ui.on('take_saved', on_saved)
            ui.on('take_discarded', lambda: ui.notify('Aufnahme verworfen'))

        # =================== 3 · TITELKACHEL ===================
        with ui.tab_panel(t_cover):
            speaker_dir = ROOT / '_sprecher'
            speaker_dir.mkdir(exist_ok=True)
            person_png = speaker_dir / 'sprecher_freigestellt.png'
            cv = proj.data.setdefault('cover', {})
            with ui.row().classes('w-full gap-6 no-wrap items-start'):
                with ui.card().classes('w-[28rem] shrink-0'):
                    ui.label('Texte').classes('text-lg font-bold')
                    rubrik = ui.input('Rubrik (Etikett oben)', value=cv.get('rubrik', 'EDU-AI Podcast')).classes('w-full')
                    titel = ui.textarea('Überschrift', value=cv.get('title', proj.name)).classes('w-full') \
                        .props('autogrow')
                    unter = ui.textarea('Unterzeile', value=cv.get('subtitle', '')).classes('w-full').props('autogrow')
                    ui.label('Zeilenumbruch erzwingen mit |, z. B. „KI im Unterricht|sinnvoll einsetzen“.') \
                        .classes('text-xs text-gray-500')
                    ui.separator().classes('my-2')
                    ui.label('Sprecherbild').classes('text-lg font-bold')
                    layout = ui.toggle({'szene': 'Studioszene', 'portraet': 'Porträt + Mikrofon'},
                                       value=cv.get('layout', 'szene'))
                    ui.label('Studioszene: Bild von dir am Tisch mit Mikrofon, wird unten rechts eingesetzt. '
                             'Porträt: Kopf-Schulter-Foto, das Mikrofon wird dazugesetzt.').classes('text-xs text-gray-500')

                    @ui.refreshable
                    def speaker_info():
                        if person_png.exists():
                            with ui.row().classes('items-center gap-3'):
                                ui.image(proj.url(person_png)).classes('w-20 h-20 rounded bg-blue-900')
                                ui.label('Freigestellt, gilt für alle Folgen.').classes('text-sm text-gray-600')
                        else:
                            ui.label('Noch kein Foto. Am besten ein Porträt vor ruhigem Hintergrund, '
                                     'Kopf und Schultern sichtbar.').classes('text-sm text-gray-600')
                    speaker_info()

                    async def on_photo(e):
                        src = speaker_dir / f'original{Path(e.file.name).suffix.lower()}'
                        await e.file.save(src)
                        n = ui.notification('Foto wird freigestellt … (beim ersten Mal lädt das KI-Modell, ca. 1–2 Minuten)',
                                            spinner=True, timeout=None)
                        try:
                            await run.io_bound(cover.cutout, src, person_png)
                        finally:
                            n.dismiss()
                        speaker_info.refresh()
                        await make_tiles()
                    ui.upload(label='Foto hochladen', auto_upload=True, on_upload=on_photo) \
                        .props('accept="image/*" flat bordered').classes('w-full compact-up')
                    make_btn = ui.button('Kachel erzeugen', icon='palette').classes('w-full mt-3').props('size=lg')

                with ui.column().classes('grow'):
                    @ui.refreshable
                    def tiles():
                        sq, wide = proj.dir / 'assets' / 'kachel_1x1.png', proj.dir / 'assets' / 'kachel_16x9.png'
                        if not sq.exists():
                            with ui.card().classes('w-full'):
                                ui.label('Noch keine Kachel.').classes('text-lg')
                                ui.label('Texte eintragen, Foto hochladen, „Kachel erzeugen“ klicken.').classes('text-gray-600')
                            return
                        safe = re.sub(r'[^\w\- ]', '', proj.name).strip() or 'kachel'
                        with ui.row().classes('w-full gap-4 items-start'):
                            for f, lbl, cls in ((sq, 'LinkedIn / Instagram (1:1)', 'w-[26rem]'),
                                                (wide, 'YouTube (16:9)', 'grow')):
                                with ui.card().classes(cls + ' p-3'):
                                    ui.image(proj.url(f)).classes('w-full rounded')
                                    with ui.row().classes('w-full justify-between items-center'):
                                        ui.label(lbl).classes('text-sm text-gray-600')
                                        ui.button('PNG', icon='download',
                                                  on_click=lambda f=f: ui.download.file(f, f'{safe}_{f.stem}.png')) \
                                            .props('outline dense')
                        ui.label('Das Video im Mastering nutzt diese Kachel als Hintergrund; '
                                 'die Tonwelle bewegt sich dann zur Stimme.').classes('text-sm text-gray-600')
                    tiles()

            async def make_tiles():
                cv.update(rubrik=rubrik.value, title=titel.value, subtitle=unter.value, layout=layout.value)
                proj.save()
                pp = person_png if person_png.exists() else None
                for fmt, name in (('1:1', 'kachel_1x1.png'), ('16:9', 'kachel_16x9.png')):
                    await run.io_bound(cover.render, proj.dir / 'assets' / name, rubrik.value, titel.value,
                                       unter.value, pp, fmt, True, layout.value)
                tiles.refresh()
            make_btn.on_click(make_tiles)

        # =================== 4 · MASTERING ===================
        with ui.tab_panel(t_master):
            assets = proj.dir / 'assets'
            m = proj.data['master']
            with ui.row().classes('w-full gap-6 no-wrap items-start'):
                with ui.card().classes('w-[30rem] shrink-0'):
                    ui.label('Klang').classes('text-lg font-bold')
                    preset = ui.toggle({k: v.name for k, v in mastering.PRESETS.items()},
                                       value=m.get('preset', 'radio'))
                    desc = ui.label().classes('text-sm text-gray-600')
                    desc.bind_text_from(preset, 'value', lambda v: mastering.PRESETS[v].description)
                    ui.label('Rauschunterdrückung').classes('mt-2')
                    denoise = ui.slider(min=0, max=30, step=2, value=m.get('denoise', 12)).props('label-always')
                    ui.label('0 = aus. 10–15 für normale Räume, mehr nur bei hörbarem Rauschen.') \
                        .classes('text-xs text-gray-500')
                    with ui.row().classes('w-full gap-4'):
                        target = ui.select({-16.0: '−16 LUFS (Podcast)', -14.0: '−14 LUFS (YouTube/Spotify)',
                                            -19.0: '−19 LUFS (Apple, leiser)'},
                                           value=m.get('target', -16.0), label='Lautheit').classes('grow')
                        pause = ui.number('Pause zwischen Abschnitten (s)', value=m.get('pause', 0.8),
                                          min=0, max=5, step=0.1).classes('w-56')
                    trim = ui.checkbox('Stille am Anfang und Ende jeder Aufnahme kürzen', value=m.get('trim', True))

                    ui.separator().classes('my-2')
                    ui.label('Musik und Video').classes('text-lg font-bold')

                    @ui.refreshable
                    def asset_row(kind: str, label: str, accept: str):
                        found = next(iter(sorted(assets.glob(f'{kind}.*'))), None)
                        with ui.row().classes('w-full items-center no-wrap'):
                            ui.label(label).classes('w-28')
                            if found:
                                ui.label(found.name).classes('grow text-sm text-green-800 truncate')
                                def drop(f=found):
                                    f.unlink(missing_ok=True)
                                    asset_row.refresh()
                                ui.button(icon='close', on_click=drop).props('flat dense round size=sm')
                            else:
                                async def up(e, kind=kind):
                                    for old in assets.glob(f'{kind}.*'):
                                        old.unlink()
                                    await e.file.save(assets / f'{kind}{Path(e.file.name).suffix.lower()}')
                                    asset_row.refresh()
                                ui.upload(auto_upload=True, on_upload=up).props(f'accept="{accept}" flat dense label="Datei wählen"') \
                                    .classes('grow compact-up')
                                std = BASE / 'static' / 'musik' / f'{kind}.mp3'
                                if std.exists():
                                    def use_std(std=std, kind=kind):
                                        shutil.copy(std, assets / f'{kind}.mp3')
                                        asset_row.refresh()
                                    ui.button('Standard', icon='music_note', on_click=use_std) \
                                        .props('flat dense').tooltip('EDU-AI-Jingle verwenden')
                    asset_row('intro', 'Intro-Musik', 'audio/*')
                    asset_row('outro', 'Outro-Musik', 'audio/*')
                    video = ui.select({'': 'kein Video', '16:9': 'Video 16:9 (YouTube)', '1:1': 'Video 1:1 (LinkedIn)'},
                                      value=m.get('video', ''), label='Video mit Wellenform').classes('w-full')
                    go = ui.button('Mastern', icon='auto_fix_high').classes('w-full mt-3').props('size=lg')

                with ui.column().classes('grow'):
                    @ui.refreshable
                    def results():
                        mdir = proj.dir / 'master'
                        raw, wav = mdir / 'podcast_roh.wav', mdir / 'podcast_master.wav'
                        if not wav.exists():
                            with ui.card().classes('w-full'):
                                ui.label('Noch nichts gemastert.').classes('text-lg')
                                ui.label('Nimm die Abschnitte auf und klicke dann auf „Mastern“. '
                                         'Danach kannst du hier Vorher und Nachher vergleichen.').classes('text-gray-600')
                            return
                        info = m.get('last', {})
                        with ui.card().classes('w-full'):
                            ui.label('Vorher / Nachher').classes('text-lg font-bold')
                            ui.label('Rohaufnahme').classes('text-sm text-gray-600')
                            ui.audio(proj.url(raw)).classes('w-full')
                            ui.label('Gemastert').classes('text-sm text-gray-600')
                            ui.audio(proj.url(wav)).classes('w-full')
                            if info:
                                ui.label(f'Dauer {fmt_minutes(info["duration"] / 60)} · '
                                         f'Lautheit {info["lufs"]} LUFS · Spitze {info["tp"]} dBTP') \
                                    .classes('text-sm text-gray-700')
                        with ui.card().classes('w-full'):
                            ui.label('Dateien').classes('text-lg font-bold')
                            with ui.row().classes('gap-3'):
                                name = re.sub(r'[^\w\- ]', '', proj.name).strip() or 'podcast'
                                for f, label in ((mdir / 'podcast.mp3', 'MP3 (Podcast)'),
                                                 (wav, 'WAV (verlustfrei)'),
                                                 (mdir / 'podcast.mp4', 'MP4 (Video)')):
                                    if f.exists():
                                        ui.button(label, icon='download',
                                                  on_click=lambda f=f: ui.download.file(f, f'{name}{f.suffix}')) \
                                            .props('outline')
                        mp4 = mdir / 'podcast.mp4'
                        if mp4.exists() and m.get('video'):
                            ui.video(proj.url(mp4)).classes('w-full max-w-3xl')
                    results()

            async def do_master():
                takes = [proj.take_path(k) for k, _ in proj.sections()]
                missing = [s.title for (k, s), t in zip(proj.sections(), takes) if not t]
                titles = [s.title for (k, s), t in zip(proj.sections(), takes) if t]
                takes = [t for t in takes if t]
                if not takes:
                    ui.notify('Noch keine Aufnahmen vorhanden.', type='warning')
                    return
                if missing:
                    ui.notify(f'Ohne Aufnahme, wird übersprungen: {", ".join(missing)}', type='warning')
                find = lambda k: next(iter(sorted(assets.glob(f'{k}.*'))), None)
                s = mastering.MasterSettings(
                    preset=preset.value, denoise=int(denoise.value), target_lufs=float(target.value),
                    pause_s=float(pause.value or 0), trim_silence=trim.value,
                    intro=find('intro'), outro=find('outro'), video=video.value or None)
                if s.video and (proj.dir / 'assets' / 'kachel_1x1.png').exists():
                    cv = proj.data.get('cover', {})
                    pp = ROOT / '_sprecher' / 'sprecher_freigestellt.png'
                    bg = proj.dir / 'assets' / f'_video_{s.video.replace(":", "x")}.png'
                    info = await run.io_bound(cover.render, bg, cv.get('rubrik', ''), cv.get('title', proj.name),
                                              cv.get('subtitle', ''), pp if pp.exists() else None, s.video, False,
                                              cv.get('layout', 'szene'))
                    s.cover, s.wave_box = bg, info['wave']
                m.update(preset=preset.value, denoise=int(denoise.value), target=float(target.value),
                         pause=float(pause.value or 0), trim=trim.value, video=video.value)
                old_mp4 = proj.dir / 'master' / 'podcast.mp4'
                if not s.video:
                    old_mp4.unlink(missing_ok=True)
                go.disable()
                go.props('loading')
                try:
                    r = await run.io_bound(mastering.master, takes, proj.dir / 'master', s)
                    m['last'] = {'duration': r.duration_s, 'lufs': r.loudness.get('input_i'),
                                 'tp': r.loudness.get('input_tp'),
                                 'kapitel': [[t, title] for t, title in zip(r.starts, titles)]}
                    proj.save()
                    ui.notify('Fertig gemastert', type='positive')
                except mastering.MasteringError as err:
                    ui.notify(f'Fehler beim Mastern: {str(err)[-300:]}', type='negative', multi_line=True)
                finally:
                    go.enable()
                    go.props(remove='loading')
                    results.refresh()
            go.on_click(do_master)

        # =================== 5 · VERÖFFENTLICHEN ===================
        with ui.tab_panel(t_pub):
            tx = proj.data.setdefault('texte', {})
            modelle = {m_.id: f'{m_.name} (automatisch)' for m_ in sprachmodell.verfuegbare()}
            modelle[''] = 'Prompt kopieren (z. B. für Claude)'
            with ui.card().classes('w-full'):
                with ui.row().classes('w-full gap-4 items-end'):
                    modell = ui.select(modelle, value=tx.get('modell') if tx.get('modell') in modelle
                                       else next(iter(modelle)), label='Textvorschlag über').classes('w-72')
                    link = ui.input('YouTube-Link der Folge (für LinkedIn)', value=tx.get('link', '')) \
                        .classes('grow')
                    feste = ui.input('Feste Hashtags (immer dabei)', value=tx.get('feste', '#EDUAI #Podcast')) \
                        .classes('w-72')
                abspann = ui.textarea('Abspann unter der YouTube-Beschreibung',
                                      value=tx.get('abspann', 'Ein Podcast des EDU-AI Instituts.\n'
                                                               'Kontakt: info@edu-ai.education')) \
                    .props('autogrow outlined dense').classes('w-full')
                if len(modelle) == 1:
                    ui.label('Kein API-Schlüssel gefunden (DEEPSEEK_API_KEY in .env, ../ai-skill-hub/.env oder '
                             '../audiogramm/.env). Du kannst den Prompt kopieren, in Claude einfügen und die '
                             'Antwort hier wieder einsetzen.').classes('text-sm text-gray-600')

            def kapitel_text() -> str:
                return texte.kapitel([tuple(k) for k in proj.data['master'].get('last', {}).get('kapitel', [])])

            def merken():
                tx.update(modell=modell.value, link=link.value, feste=feste.value, abspann=abspann.value,
                          yt_titel=yt_titel.value, yt_text=yt_text.value, li_text=li_text.value)
                proj.save()
                mdir = proj.dir / 'master'
                if yt_text.value:
                    (mdir / 'youtube_beschreibung.txt').write_text(
                        f'{yt_titel.value}\n\n{yt_text.value}', 'utf-8')
                if li_text.value:
                    (mdir / 'linkedin_vorschau.txt').write_text(li_text.value, 'utf-8')

            def anfrage(art: str) -> tuple[str, str]:
                cv = proj.data.get('cover', {})
                args = (proj.name, cv.get('title', ''), cv.get('subtitle', ''), [s for _, s in proj.sections()])
                if art == 'yt':
                    return texte.YOUTUBE_SYSTEM, texte.youtube_nutzer(*args)
                return texte.LINKEDIN_SYSTEM, texte.linkedin_nutzer(*args, link.value.strip())

            def uebernehmen(art: str, antwort: str):
                if art == 'yt':
                    d = texte.youtube_lesen(antwort)
                    if d['titel']:
                        yt_titel.value = d['titel']
                    tags = texte.hashtags_mischen(d['hashtags'], feste.value)
                    yt_text.value = texte.youtube_text(d['beschreibung'], kapitel_text(), tags, abspann.value)
                else:
                    t = antwort.strip()
                    if link.value.strip():
                        t = re.sub(r'<Link>|\[YouTube-Link folgt\]', link.value.strip(), t)
                    li_text.value = t
                merken()

            async def vorschlag(art: str, btn):
                system, nutzer = anfrage(art)
                if not modell.value:
                    ui.clipboard.write(texte.prompt(system, nutzer))
                    ui.notify('Prompt kopiert. In Claude einfügen und die Antwort unten einsetzen.', type='info')
                    return
                btn.props('loading')
                try:
                    a = await run.io_bound(texte.erzeugen, system, nutzer, modell.value)
                    uebernehmen(art, a.text)
                    ui.notify(f'Fertig ({a.dauer_s:.0f} s, ca. {a.kosten_usd * 100:.2f} US-Cent)', type='positive')
                except sprachmodell.ModellFehler as err:
                    ui.notify(str(err), type='negative', multi_line=True)
                finally:
                    btn.props(remove='loading')

            def kopieren(text: str, was: str):
                ui.clipboard.write(text)
                ui.notify(f'{was} kopiert', type='positive')

            def einfuegen_feld(art: str):
                with ui.column().classes('w-full gap-1').bind_visibility_from(modell, 'value', lambda v: not v):
                    ant = ui.textarea('Antwort von Claude hier einfügen').props('outlined dense autogrow') \
                        .classes('w-full')
                    ui.button('Übernehmen', icon='input',
                              on_click=lambda: (uebernehmen(art, ant.value), ant.set_value(''))) \
                        .props('outline dense')

            with ui.row().classes('w-full gap-6 no-wrap items-start'):
                with ui.card().classes('w-1/2'):
                    with ui.row().classes('w-full items-center'):
                        ui.label('YouTube').classes('text-lg font-bold grow')
                        yt_btn = ui.button('Vorschlag', icon='auto_awesome')
                        yt_btn.bind_text_from(modell, 'value', lambda v: 'Vorschlag erzeugen' if v else 'Prompt kopieren')
                        yt_btn.on_click(lambda: vorschlag('yt', yt_btn))
                    einfuegen_feld('yt')
                    with ui.row().classes('w-full items-center no-wrap'):
                        yt_titel = ui.input('Titel', value=tx.get('yt_titel', '')).classes('grow')
                        yt_titel.props('counter maxlength=100')
                        ui.button(icon='content_copy', on_click=lambda: kopieren(yt_titel.value, 'Titel')) \
                            .props('flat round')
                    yt_text = ui.textarea('Beschreibung mit Kapiteln und Hashtags', value=tx.get('yt_text', '')) \
                        .props('outlined autogrow').classes('w-full')
                    with ui.row().classes('w-full items-center'):
                        kap = ui.label().classes('text-xs text-gray-500 grow')
                        ui.button('Kopieren', icon='content_copy',
                                  on_click=lambda: kopieren(yt_text.value, 'Beschreibung')).props('outline dense')

                with ui.card().classes('w-1/2'):
                    with ui.row().classes('w-full items-center'):
                        ui.label('LinkedIn-Vorschau').classes('text-lg font-bold grow')
                        li_btn = ui.button('Vorschlag', icon='auto_awesome')
                        li_btn.bind_text_from(modell, 'value', lambda v: 'Vorschlag erzeugen' if v else 'Prompt kopieren')
                        li_btn.on_click(lambda: vorschlag('li', li_btn))
                    einfuegen_feld('li')
                    li_text = ui.textarea('Beitragstext', value=tx.get('li_text', '')) \
                        .props('outlined autogrow').classes('w-full')
                    with ui.row().classes('w-full items-center'):
                        li_info = ui.label().classes('text-xs text-gray-500 grow')
                        li_info.bind_text_from(li_text, 'value', lambda v: f'{len((v or "").split())} Wörter · '
                                                                          f'{len(v or "")} Zeichen')
                        ui.button('Kopieren', icon='content_copy',
                                  on_click=lambda: kopieren(li_text.value, 'Beitrag')).props('outline dense')
                    ui.label('Als Bild dazu passt die Titelkachel 1:1, als Video das MP4 1:1 aus dem Mastering.') \
                        .classes('text-xs text-gray-500')

            def kap_info():
                k = kapitel_text()
                kap.text = (f'{k.count(chr(10)) + 1} Kapitelmarken aus dem Mastering' if k else
                            'Kapitelmarken erscheinen nach dem Mastern (ab drei Abschnitten, je mindestens 10 s).')
            kap_info()
            for el in (yt_titel, yt_text, li_text, link, feste, abspann):
                el.on('blur', merken)
            modell.on_value_change(merken)

    def on_tab(e):
        if e.value is t_pub or e.value == t_pub.props.get('name'):
            kap_info()
        if e.value is t_rec or e.value == t_rec.props.get('name'):
            sections_list.refresh()
            ui.timer(0.15, lambda: ui.run_javascript(f'Prompter.init({json.dumps(root.html_id)})'), once=True)
    panels.on_value_change(on_tab)

    await ui.context.client.connected()
    secs = proj.sections()
    if secs:
        first = next((k for k, _ in secs if not proj.take_path(k)), secs[0][0])
        await select(first)

if __name__ in {'__main__', '__mp_main__'}:
    ui.run(title='EDU-AI Podcast Studio', port=8080, language='de', reload=False,
           favicon='🎙️', show=True)
