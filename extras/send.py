"""Módulo ENVIAR: manda arquivos para uma pasta, o celular (KDE Connect) ou um servidor (rsync)."""
# send.py — a lógica da tela ENVIAR (contrato em docs/modulos.md; comandos em cmd_send.py).
#
# Os destinos vêm de [send] destinations no ~/.config/lw/config.toml, um por linha:
#   "Pasta da casa" = "pasta:/mnt/casa/publico"      (pasta local, ou o samba já montado)
#   "Celular"       = "kdeconnect:Nome do aparelho"  (kdeconnect-cli --share)
#   "Servidor"      = "rsync:servidor:/srv/entrada"  (rsync por ssh, sem pedir senha)
# Os celulares pareados e alcançáveis do KDE Connect entram sozinhos. Destino cujo programa não está
# instalado some da lista (e o programa aparece em "missing", com o pacote).
#
# Nada é sobrescrito: na pasta, o nome repetido vira "nome (2).ext", e a cópia vai para um nome
# temporário antes do rename; no rsync, --ignore-existing e as partes num --partial-dir.
# Receber: o KDE Connect guarda a pasta de cada aparelho em ~/.config/kdeconnect/<id>/kdeconnect_share/config
# (incoming_path); "lw send receive" grava só essa linha, com backup antes.
import configparser
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time

import modules
import settings

LABELS = {'pasta': 'pasta', 'kdeconnect': 'celular · KDE Connect', 'rsync': 'servidor · rsync via ssh'}
NEEDS = {'kdeconnect': 'kdeconnect-cli', 'rsync': 'rsync'}
RECENT = 10
CHUNK = 1 << 20
PARTIAL = '.lw-parcial'
SSH = 'ssh -o BatchMode=yes -o ConnectTimeout=10'


def which(name):
    """O programa está no PATH (ou em ~/.local/bin)?"""
    return shutil.which(name, path=os.environ.get('PATH', '') + ':' + str(settings.home()/'.local/bin'))


def run(*args, timeout=30):
    """Roda um programa em inglês (LC_ALL=C); (ok, saída). Nunca levanta exceção."""
    if not which(args[0]):
        return False, f'{args[0]} não instalado'
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def missing():
    """As dependências do manifesto que faltam, com o pacote e o que some sem elas."""
    deps = modules.load()[0]['send'].get('dependency', [])
    return [{'command': d['command'], 'package': d.get('package', ''), 'why': d.get('why', '')}
            for d in deps if isinstance(d.get('command'), str) and not which(d['command'])]


# ---- destinos ---------------------------------------------------------------------------------

def configured():
    """(destinos de [send] destinations, avisos do que não deu para entender)."""
    found, warnings = [], []
    for name, value in settings.get('send', 'destinations').items():
        kind, sep, target = value.partition(':')
        kind, target = kind.strip().lower(), target.strip()
        if kind not in LABELS or not sep or not target:
            warnings.append(f'destino "{name}": esperava "pasta:…", "kdeconnect:…" ou "rsync:…" (veio "{value}")')
            continue
        found.append({'id': name, 'name': name, 'kind': kind, 'target': settings.expand(target) if kind == 'pasta' else target})
    return found, warnings


def phones():
    """Os aparelhos do KDE Connect pareados e ao alcance: [(id, nome)]."""
    ok, text = run('kdeconnect-cli', '--list-available', '--id-name-only', timeout=10)
    if not ok:
        return []
    return [tuple(line.strip().split(' ', 1)) for line in text.splitlines() if ' ' in line.strip()]


def rsync_args(target, source):
    """O rsync de um arquivo ou pasta para o servidor."""
    return ['rsync', '-a', f'--partial-dir={PARTIAL}', '--ignore-existing', '--info=progress2', '--out-format=LW:%n',
            '-e', SSH, '--', source, target.rstrip('/') + '/']


def kdeconnect_args(dest, source):
    """O kdeconnect-cli de um arquivo: pelo id (aparelho achado) ou pelo nome (da config)."""
    who = ['-d', dest['device']] if dest.get('device') else ['-n', dest['target']]
    return ['kdeconnect-cli', *who, '--share', source]


def command(dest, source='ARQUIVO'):
    """O comando que o envio roda, para o quadro de baixo da tela."""
    if dest['kind'] == 'rsync':
        return shlex.join(rsync_args(dest['target'], source))
    if dest['kind'] == 'kdeconnect':
        return shlex.join(kdeconnect_args(dest, source))
    return shlex.join(['cp', '-r', source, dest['target'].rstrip('/') + '/']) + '   # sem sobrescrever: nome (2)'


def destinations():
    """(destinos que dá para usar agora, avisos). Sem o programa do tipo, o destino some."""
    found, warnings = configured()
    near = phones() if which('kdeconnect-cli') else []
    names = {name for _, name in near}
    out = []
    for d in found:
        need = NEEDS.get(d['kind'])
        if need and not which(need):
            continue
        ready, note = True, ''
        if d['kind'] == 'pasta' and not Path(d['target']).is_dir():
            ready, note = False, 'a pasta não existe (o samba está montado?)'
        elif d['kind'] == 'kdeconnect' and d['target'] not in names:
            ready, note = False, 'fora do alcance ou não pareado (abra o KDE Connect no celular)'
        out.append(dict(d, label=LABELS[d['kind']], ready=ready, note=note, auto=False, command=command(d)))
    taken = {d['target'] for d in found if d['kind'] == 'kdeconnect'}
    for ident, name in near:
        if name in taken:
            continue
        d = {'id': 'kdeconnect:' + ident, 'name': name, 'kind': 'kdeconnect', 'target': name, 'device': ident}
        out.append(dict(d, label=LABELS['kdeconnect'], ready=True, note='', auto=True, command=command(d)))
    return out, warnings


def listing():
    """lw send list: destinos, o que falta instalar e o receber."""
    found, warnings = destinations()
    return {'destinations': found, 'missing': missing(), 'receive': receive_state()}, warnings


# ---- receber (KDE Connect) ----------------------------------------------------------------------

def kdeconnect_dir():
    """A config do KDE Connect: ~/.config/kdeconnect."""
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'kdeconnect'


def trusted():
    """Os aparelhos pareados, do trusted_devices do KDE Connect: [(id, nome)]."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string((kdeconnect_dir()/'trusted_devices').read_text())
    except (OSError, configparser.Error, UnicodeDecodeError):
        return []
    return [(ident, parser[ident].get('name', ident).strip('"')) for ident in parser.sections()]


def share_config(ident):
    """O arquivo onde o KDE Connect guarda a pasta de recebidos do aparelho."""
    return kdeconnect_dir()/ident/'kdeconnect_share'/'config'


def incoming(text):
    """O incoming_path do [General] (None se não tem)."""
    section = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('['):
            section = s
        elif section in (None, '[General]') and s.startswith('incoming_path'):
            value = s.split('=', 1)[1].strip() if '=' in s else ''
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1].replace('\\"', '"').replace('\\\\', '\\')
            return value
    return None


def with_incoming(text, folder):
    """O texto do config com o incoming_path trocado (ou posto no [General]); o resto fica igual."""
    line = 'incoming_path="' + folder.replace('\\', '\\\\').replace('"', '\\"') + '"'
    lines = text.splitlines()
    section, general = None, None
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith('['):
            section = s
            if s == '[General]':
                general = i
        elif section == '[General]' and re.match(r'incoming_path\s*=', s):
            lines[i] = line
            return '\n'.join(lines) + '\n'
    if general is None:
        lines = ['[General]', line] + ([''] + lines if lines else [])
    else:
        lines.insert(general + 1, line)
    return '\n'.join(lines) + '\n'


def backup(target, ident):
    """Cópia do config do aparelho antes de mudar (o nome diz de qual aparelho é)."""
    state = Path(os.environ.get('XDG_STATE_HOME', settings.home()/'.local/state'))
    folder = state/'rice-minimal'/'lw'/'backups'
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder/f'kdeconnect-{ident}-share.config.{time.strftime("%Y%m%d-%H%M%S")}.{time.time_ns() % 1000000000:09d}'
    shutil.copy2(target, copy)
    return str(copy)


def received(folder):
    """Os últimos arquivos que chegaram na pasta de recebidos (o mais novo primeiro)."""
    try:
        items = [p for p in folder.iterdir() if not p.name.startswith('.')]
    except OSError:
        return []
    stats = []
    for p in items:
        try:
            stats.append((p, p.stat()))
        except OSError:
            continue
    stats.sort(key=lambda x: x[1].st_mtime, reverse=True)
    return [{'name': p.name, 'size': st.st_size if p.is_file() else None, 'at': int(st.st_mtime), 'folder': p.is_dir()}
            for p, st in stats[:RECENT]]


def receive_state():
    """A pasta de recebidos, se cada aparelho pareado já manda para ela, e o que chegou por último."""
    folder = Path(settings.get('send', 'receive_dir'))
    devices = []
    for ident, name in trusted():
        try:
            now = incoming(share_config(ident).read_text())
        except OSError:
            now = None
        devices.append({'id': ident, 'name': name, 'dir': now, 'here': now is not None and Path(now) == folder})
    return {'dir': str(folder), 'exists': folder.is_dir(), 'kdeconnect': bool(which('kdeconnect-cli')),
            'devices': devices, 'ready': bool(devices) and all(d['here'] for d in devices), 'recent': received(folder)}


def receive():
    """lw send receive: o que os aparelhos pareados mandarem cai em [send] receive_dir."""
    if not which('kdeconnect-cli'):
        raise ValueError('sem o KDE Connect · sudo pacman -S kdeconnect')
    devices = trusted()
    if not devices:
        raise ValueError('nenhum aparelho pareado no KDE Connect; pareie pelo app do celular')
    folder = Path(settings.get('send', 'receive_dir'))
    folder.mkdir(parents=True, exist_ok=True)
    changed, backups = [], []
    for ident, name in devices:
        target = share_config(ident)
        old = target.read_text() if target.exists() else ''
        new = with_incoming(old, str(folder))
        if new == old:
            continue
        if target.exists():
            backups.append(backup(target, ident))
        settings.write(target, new)
        changed.append(name)
    return {'dir': str(folder), 'changed': changed, 'backups': backups, 'receive': receive_state(),
            'note': 'vale para o próximo arquivo; se não valer, feche e abra o KDE Connect'}


# ---- enviar -------------------------------------------------------------------------------------

def emit(**event):
    """Uma linha do fluxo de lw send push."""
    print(json.dumps(event, ensure_ascii=False), flush=True)


def size_of(path):
    """Tamanho de um arquivo ou de tudo dentro de uma pasta (sem seguir links)."""
    if not path.is_dir() or path.is_symlink():
        return path.lstat().st_size
    return sum((Path(d)/f).lstat().st_size for d, _, files in os.walk(path) for f in files)


def free_name(folder, name):
    """Um nome que ainda não existe na pasta: "foto.jpg", depois "foto (2).jpg"…"""
    if not (folder/name).exists() and not (folder/name).is_symlink():
        return name
    p = Path(name)
    stem, suffix = (p.stem, p.suffix) if p.suffix and p.stem else (name, '')
    n = 2
    while (folder/f'{stem} ({n}){suffix}').exists():
        n += 1
    return f'{stem} ({n}){suffix}'


class Meter:
    """Conta os bytes copiados e manda o percentual (no máximo a cada 0,2 s)."""
    def __init__(self, source, total):
        self.source, self.total, self.done, self.shown, self.last = source, total, 0, -1, 0.0

    def add(self, n):
        self.done += n
        percent = 100 if not self.total else min(100, int(self.done * 100 / self.total))
        if percent != self.shown and (time.monotonic() - self.last >= 0.2 or percent == 100):
            self.shown, self.last = percent, time.monotonic()
            emit(file=str(self.source), percent=percent)


def copy_file(src, dst, meter):
    """Copia um arquivo aos pedaços, com o percentual."""
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
        return
    with open(src, 'rb') as a, open(dst, 'wb') as b:
        while chunk := a.read(CHUNK):
            b.write(chunk)
            meter.add(len(chunk))
    shutil.copystat(src, dst)


def copy_tree(src, dst, meter):
    """Copia uma pasta inteira, com o percentual."""
    dst.mkdir()
    for item in sorted(src.iterdir()):
        if item.is_dir() and not item.is_symlink():
            copy_tree(item, dst/item.name, meter)
        else:
            copy_file(item, dst/item.name, meter)
    shutil.copystat(src, dst)


def to_folder(dest, source):
    """Pasta: copia para um nome temporário e só no fim dá o nome de verdade."""
    folder = Path(dest['target'])
    if not folder.is_dir():
        raise ValueError(f'{folder} não existe (o samba está montado?)')
    temp = folder/f'{PARTIAL}-{os.getpid()}-{source.name}'
    meter = Meter(source, size_of(source))
    try:
        (copy_tree if source.is_dir() and not source.is_symlink() else copy_file)(source, temp, meter)
        final = folder/free_name(folder, source.name)
        os.rename(temp, final)
    except BaseException:
        if temp.is_dir() and not temp.is_symlink():
            shutil.rmtree(temp, ignore_errors=True)
        else:
            temp.unlink(missing_ok=True)
        raise
    meter.add(0)
    return {'saved': str(final), 'note': '' if final.name == source.name else f'já tinha {source.name}; ficou {final.name}'}


def to_server(dest, source):
    """rsync: lê o percentual do --info=progress2; o nome no --out-format diz que foi."""
    args = rsync_args(dest['target'], str(source))
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, LC_ALL='C'))
    sent, buffer, shown = False, b'', -1
    try:
        while chunk := proc.stdout.read1(4096):
            buffer += chunk
            *parts, buffer = re.split(rb'[\r\n]', buffer)
            for part in parts:
                text = part.decode(errors='replace').strip()
                if text.startswith('LW:'):
                    sent = True
                    continue
                m = re.search(r'(\d+)%\s+(\S+/s)', text)
                if m and int(m.group(1)) != shown:
                    shown = int(m.group(1))
                    emit(file=str(source), percent=shown, speed=m.group(2))
        error = proc.stderr.read().decode(errors='replace').strip()
        code = proc.wait()
    except BaseException:
        proc.terminate()
        proc.wait()
        raise
    if code != 0:
        lines = [line for line in error.splitlines() if line.strip()]
        raise ValueError((lines[0] if lines else f'rsync saiu com {code}') + (' · o ssh precisa entrar sem senha (teste: ssh no servidor)' if code == 255 else ''))
    note = '' if sent or source.is_dir() else 'já existia lá com esse nome; não sobrescrevi'
    return {'saved': dest['target'].rstrip('/') + '/' + source.name, 'note': note}


def to_phone(dest, source):
    """KDE Connect: entrega o arquivo ao kdeconnectd, que manda sozinho."""
    if source.is_dir():
        raise ValueError('o KDE Connect não manda pasta; compacte antes')
    ok, text = run(*kdeconnect_args(dest, str(source)), timeout=30)
    if not ok:
        raise ValueError(text or 'o kdeconnect-cli falhou')
    return {'saved': dest['name'], 'note': 'entregue ao KDE Connect; o celular avisa quando chegar'}


def push(ident, files):
    """lw send push DESTINO ARQUIVO…: manda um por vez e diz o andamento; devolve o código de saída."""
    found = {d['id']: d for d in destinations()[0]}
    dest = found.get(ident)
    if not dest:
        emit(error=f'destino desconhecido: {ident} (lw send list mostra os que dá para usar)')
        return 1
    if not dest['ready']:
        emit(error=f'{dest["name"]}: {dest["note"]}')
        return 1
    send = {'pasta': to_folder, 'rsync': to_server, 'kdeconnect': to_phone}[dest['kind']]
    sent = failed = 0
    for name in files:
        source = Path(name).expanduser().absolute()
        try:
            if not source.exists() and not source.is_symlink():
                raise ValueError('o arquivo não existe')
            emit(file=str(source), name=source.name, size=size_of(source), dest=dest['name'], percent=0)
            emit(file=str(source), done=True, **send(dest, source))
            sent += 1
        except (OSError, ValueError) as exc:
            emit(file=str(source), error=str(exc))
            failed += 1
    emit(finished=True, sent=sent, failed=failed, dest=dest['name'])
    return 0 if not failed else 1
