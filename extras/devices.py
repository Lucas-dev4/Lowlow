"""Módulo DISPOSITIVOS: impressora, áudio, monitores, controles e pendrive (aba DISPOSITIVOS)."""
# devices.py — a lógica da aba DISPOSITIVOS (contrato em docs/modulos.md; comandos em cmd_devices.py).
#
# Tudo sai de programas do sistema, sempre com LC_ALL=C: lpstat/lp/cancel (CUPS), pactl/paplay/parec
# (PipeWire pelo pipewire-pulse), hyprctl (monitores), /proc/bus/input (controles, pelo emulators.py)
# e lsblk/udisksctl (pendrive). Nada é inventado: o que o programa não diz não aparece.
#
# O que o Noctalia já faz fica de fora: volume, mudo e trocar a saída ou a entrada padrão (a central
# de controle dele). Temperatura e uso de CPU ficam na aba HARDWARE (health.py). Os monitores são só
# leitura: desligar um monitor pela tela pode apagar a única tela da sessão.
import array
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import settings

TESTPRINT = Path('/usr/share/cups/data/testprint')
SOUNDS = Path('/usr/share/sounds/alsa')
# Volume do teste de caixa: 16384 de 65536 no paplay = 25% = -36 dB (bem baixo de propósito).
TEST_VOLUME = 16384
MIC_SECONDS = 5


def which(name):
    """O programa está no PATH (ou em ~/.local/bin)?"""
    return shutil.which(name, path=os.environ.get('PATH', '') + ':' + str(settings.home()/'.local/bin'))


def run(*args, timeout=10):
    """Roda um programa em inglês (LC_ALL=C); (ok, saída). Nunca levanta exceção."""
    if not which(args[0]):
        return False, f'{args[0]} não instalado'
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def device(ident, kind, name, bus, state, info, actions=(), command='', ok=True, note=''):
    """Uma linha da lista, no formato que a tela desenha."""
    return {'id': ident, 'kind': kind, 'name': name, 'bus': bus, 'state': state, 'ok': ok,
            'info': [list(i) for i in info if i[1] not in (None, '')],
            'actions': [{'id': a, 'label': label} for a, label in actions], 'command': command, 'note': note}


# ---- impressora (CUPS) --------------------------------------------------------------------

def printers():
    """As impressoras do CUPS, com estado, fila e por onde estão ligadas."""
    ok, text = run('lpstat', '-p')
    if not ok:
        return []
    default = run('lpstat', '-d')[1]
    default = default.split(':', 1)[1].strip() if 'destination:' in default else ''
    uris = dict(re.findall(r'^device for (\S+): (\S+)', run('lpstat', '-v')[1], re.M))
    out = []
    for m in re.finditer(r'^printer (\S+) (.*)$', text, re.M):
        name, rest = m.group(1), m.group(2)
        jobs = [line.split()[0] for line in run('lpstat', '-o', name)[1].splitlines() if line.strip()] if ok else []
        state = 'desativada' if 'disabled' in rest else 'imprimindo' if 'printing' in rest else 'pronta'
        uri = uris.get(name, '')
        bus = (uri.split(':', 1)[0].upper() + ' · CUPS') if uri else 'CUPS'
        out.append(device(f'printer:{name}', 'impressora', name, bus, state,
                          [('fila', f'{len(jobs)} trabalho(s)' + (': ' + ', '.join(jobs[:3]) if jobs else '')),
                           ('padrão', 'sim' if name == default else 'não'), ('endereço', uri)],
                          [('test', 'IMPRIMIR TESTE'), ('cancel', 'CANCELAR FILA')],
                          f'lp -d {name} {TESTPRINT}', ok=state != 'desativada'))
    return out


# ---- áudio (PipeWire) -----------------------------------------------------------------------

def volume(node):
    """O volume do primeiro canal, como o pactl escreve ("62%")."""
    for channel in (node.get('volume') or {}).values():
        return channel.get('value_percent')
    return None


def audio():
    """Saídas e microfones do PipeWire (pelo pactl), sem os monitores das saídas."""
    out = []
    for kind, what in (('sinks', 'sink'), ('sources', 'source')):
        ok, text = run('pactl', '-f', 'json', 'list', kind)
        try:
            nodes = json.loads(text) if ok else []
        except ValueError:
            nodes = []
        default = run('pactl', f'get-default-{what}')[1]
        for n in nodes:
            props = n.get('properties') or {}
            name = n.get('name', '')
            if what == 'source' and (name.endswith('.monitor') or props.get('device.class') == 'monitor'):
                continue
            is_default = name == default
            bus = (props.get('device.bus') or props.get('device.api') or '').upper()
            state = ('padrão' if is_default else 'conectado') + (' · mudo' if n.get('mute') else '')
            info = [('volume', volume(n)), ('formato', n.get('sample_specification')),
                    ('padrão', 'sim' if is_default else 'não (troque no Noctalia)')]
            if what == 'sink':
                out.append(device(f'sink:{name}', 'áudio', n.get('description') or name, (bus + ' · ' if bus else '') + 'saída · PipeWire',
                                  state, info, [('test', 'TESTAR ESQ/DIR')],
                                  f'paplay --device={name} --volume={TEST_VOLUME} {SOUNDS}/Front_Left.wav',
                                  note='volume e saída padrão ficam no Noctalia'))
            else:
                out.append(device(f'source:{name}', 'microfone', n.get('description') or name, (bus + ' · ' if bus else '') + 'entrada · PipeWire',
                                  state, info, [('mic', 'TESTAR MIC')], f'parec -d {name} --raw',
                                  note='volume e entrada padrão ficam no Noctalia'))
    return out


def speaker_test(sink):
    """Toca a voz "front left" e depois "front right", baixinho, na saída escolhida."""
    for side in ('Front_Left', 'Front_Right'):
        sound = SOUNDS/f'{side}.wav'
        if not sound.is_file():
            raise FileNotFoundError(f'{sound} não existe (vem no alsa-utils)')
        ok, text = run('paplay', f'--device={sink}', f'--volume={TEST_VOLUME}', str(sound), timeout=15)
        if not ok:
            raise RuntimeError(text or 'paplay falhou')
    return 'tocou esquerda, depois direita'


def mic_level(source, seconds=MIC_SECONDS, out=sys.stdout):
    """lw dev mic: o nível do microfone, uma linha JSON a cada 0,1 s ({"level": 0 a 1}), por alguns segundos."""
    if not which('parec'):
        print(json.dumps({'error': 'parec não instalado (libpulse)'}), file=out, flush=True)
        return 1
    rate, chunk = 16000, 3200          # 0,1 s de som mono em 16 bits
    proc = subprocess.Popen(['parec', '-d', source, '--raw', '--format=s16le', '--channels=1', f'--rate={rate}'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    end = time.time() + seconds
    try:
        while time.time() < end:
            data = proc.stdout.read(chunk)
            if not data:
                break
            samples = array.array('h', data[:len(data) // 2 * 2])
            rms = math.sqrt(sum(s * s for s in samples) / len(samples)) if samples else 0
            db = 20 * math.log10(rms / 32768) if rms > 0 else -90
            print(json.dumps({'level': round(max(0.0, min(1.0, (db + 60) / 60)), 3)}), file=out, flush=True)
    finally:
        proc.terminate()
        proc.wait()
        proc.stdout.close()
    print(json.dumps({'done': True}), file=out, flush=True)
    return 0


# ---- monitores (Hyprland, só leitura) -------------------------------------------------------

def monitors():
    """Os monitores que o Hyprland vê."""
    ok, text = run('hyprctl', 'monitors', '-j')
    try:
        found = json.loads(text) if ok else []
    except ValueError:
        found = []
    out = []
    for m in found if isinstance(found, list) else []:
        size = f"{m.get('width')}x{m.get('height')} @ {round(m.get('refreshRate') or 0)} Hz"
        out.append(device(f"monitor:{m.get('name')}", 'vídeo', f"{m.get('name')} · {(m.get('make', '') + ' ' + m.get('model', '')).strip()}",
                          size, 'ativo' if not m.get('disabled') and m.get('dpmsStatus', True) else 'desligado',
                          [('posição', f"{m.get('x')},{m.get('y')}"), ('escala', m.get('scale')),
                           ('foco', 'sim' if m.get('focused') else 'não')],
                          command='hyprctl monitors', note='só leitura; a posição e a escala ficam na config do Hyprland'))
    return out


# ---- controles ------------------------------------------------------------------------------

def pads():
    """Os controles conectados (a mesma leitura da tela EMULADORES de JOGOS)."""
    import emulators
    out = []
    for p in emulators.pads()['pads']:
        out.append(device(f"pad:{p['event']}", 'controle', p['name'], f"HID · {p['id']}", 'conectado',
                          [('mapeado', 'sim (controllers.txt)' if p['mapped'] else 'não'),
                           ('bateria', f"{p['battery']}%" if p['battery'] is not None else None), ('evento', p['event'])],
                          command=f"lw emu pad-watch {p['event']}", note='teste de botões e mapeamento: JOGOS › EMULADORES'))
    return out


# ---- pendrive -------------------------------------------------------------------------------

def size_text(n):
    """Bytes → "29.8 GB"."""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return None
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return f'{n:.1f} {unit}' if unit != 'B' else f'{int(n)} B'
        n /= 1000


def mounts(node):
    """Os pontos de montagem de um disco ou partição (o lsblk manda lista com null)."""
    return [m for m in (node.get('mountpoints') or [node.get('mountpoint')]) if m]


def drives():
    """Discos removíveis por USB (pendrive, cartão, HD externo) e as partições deles."""
    ok, text = run('lsblk', '-J', '-b', '-o', 'NAME,PATH,TYPE,RM,HOTPLUG,TRAN,SIZE,MODEL,VENDOR,LABEL,FSTYPE,MOUNTPOINTS,FSAVAIL')
    try:
        found = json.loads(text).get('blockdevices', []) if ok else []
    except ValueError:
        found = []
    out = []
    for disk in found:
        if disk.get('type') != 'disk' or not (disk.get('rm') or disk.get('hotplug')) or disk.get('tran') not in ('usb', 'mmc', None):
            continue
        parts = [p for p in (disk.get('children') or []) if p.get('fstype')] or ([disk] if disk.get('fstype') else [])
        mounted = [m for p in parts for m in mounts(p)]
        label = next((p.get('label') for p in parts if p.get('label')), None)
        name = ' '.join(x for x in (label, (disk.get('vendor') or '').strip(), (disk.get('model') or '').strip()) if x) or disk['path']
        free = next((p.get('fsavail') for p in parts if p.get('fsavail') is not None), None)
        actions = ([('open', 'ABRIR')] if mounted else [('mount', 'MONTAR')] if parts else []) + [('eject', 'EJETAR')]
        out.append(device(f"drive:{disk['path']}", 'armazenamento', f"{name} {size_text(disk.get('size'))}",
                          f"{(disk.get('tran') or 'usb').upper()} · {disk['path']}", 'montado' if mounted else 'não montado',
                          [('montado em', ', '.join(mounted)), ('sistema', ', '.join(sorted({p['fstype'] for p in parts}))),
                           ('livre', size_text(free)), ('partições', ', '.join(p['path'] for p in parts))],
                          actions, f"udisksctl unmount -b {parts[0]['path'] if parts else disk['path']} && udisksctl power-off -b {disk['path']}"))
        out[-1]['_parts'] = parts
    return out


def drive_action(dev, action):
    """Monta, abre ou ejeta um pendrive."""
    parts = dev['_parts']
    if action == 'mount':
        done = []
        for p in parts:
            if not mounts(p):
                ok, text = run('udisksctl', 'mount', '-b', p['path'], '--no-user-interaction', timeout=30)
                if not ok:
                    raise RuntimeError(text or 'udisksctl mount falhou')
                done.append(text)
        return '; '.join(done) or 'já estava montado'
    if action == 'open':
        where = next((m for p in parts for m in mounts(p)), None)
        if not where:
            raise ValueError('não está montado')
        if not which('xdg-open'):
            raise FileNotFoundError('xdg-open não instalado (xdg-utils)')
        subprocess.Popen(['xdg-open', where], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return 'abrindo ' + where
    if action == 'eject':
        for p in parts:
            if mounts(p):
                ok, text = run('udisksctl', 'unmount', '-b', p['path'], '--no-user-interaction', timeout=60)
                if not ok:
                    raise RuntimeError((text or 'udisksctl unmount falhou') + ' (algum programa está usando?)')
        disk = dev['id'].split(':', 1)[1]
        ok, text = run('udisksctl', 'power-off', '-b', disk, '--no-user-interaction', timeout=30)
        if not ok:
            raise RuntimeError(text or 'udisksctl power-off falhou')
        return 'pode tirar o ' + dev['name']
    raise ValueError('ação desconhecida: ' + action)


# ---- a lista e as ações -----------------------------------------------------------------------

TOOLS = [('lpstat', 'cups', 'impressora'), ('pactl', 'libpulse', 'áudio'), ('hyprctl', 'hyprland', 'monitores'),
         ('udisksctl', 'udisks2', 'pendrive')]


def everything():
    """Todos os dispositivos, na ordem da tela."""
    return printers() + audio() + monitors() + pads() + drives()


def listing():
    """lw dev list: os dispositivos e os programas que faltam para ver o resto."""
    found = everything()
    for d in found:
        d.pop('_parts', None)
    missing = [{'command': c, 'package': p, 'why': w} for c, p, w in TOOLS if not which(c)]
    return {'devices': found, 'missing': missing}


def act(ident, action):
    """lw dev act ID AÇÃO: só vale para um dispositivo que está na lista agora."""
    dev = next((d for d in everything() if d['id'] == ident), None)
    if not dev:
        raise ValueError('dispositivo não encontrado: ' + ident)
    if action not in [a['id'] for a in dev['actions']]:
        raise ValueError(f"{dev['name']} não tem a ação {action}")
    kind, name = ident.split(':', 1)
    if kind == 'printer' and action == 'test':
        if not TESTPRINT.is_file():
            raise FileNotFoundError(f'{TESTPRINT} não existe (vem no cups)')
        ok, text = run('lp', '-d', name, str(TESTPRINT), timeout=30)
        if not ok:
            raise RuntimeError(text or 'lp falhou')
        done = 'página de teste enviada' + (f" ({m.group(1)})" if (m := re.search(r'request id is (\S+)', text)) else '')
    elif kind == 'printer' and action == 'cancel':
        ok, text = run('cancel', '-a', name, timeout=30)
        if not ok:
            raise RuntimeError(text or 'cancel falhou')
        done = 'fila de ' + name + ' cancelada'
    elif kind == 'sink':
        done = speaker_test(name)
    elif kind == 'drive':
        done = drive_action(dev, action)
    elif kind == 'source':
        raise ValueError(f'o teste do microfone é um fluxo: lw dev mic {name}')
    else:
        raise ValueError(f"{dev['name']} não tem a ação {action}")
    return {'id': ident, 'action': action, 'done': done}
