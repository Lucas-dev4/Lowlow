"""Módulo MENUS: lançador, painel rápido e notificações, fora da janela do LW."""
# menus.py — a lógica dos três menus (contrato em docs/modulos.md; comandos em cmd_menus.py).
#
# Os menus moram num Quickshell à parte, gui/menus.qml, que `lw menu run` abre. Ele só desenha e
# chama `lw menu …`: o que buscar, o que abrir, o estado do painel e o histórico vêm daqui.
#
# Um servidor de notificações só: se outro programa (o Noctalia, hoje) já tem o nome
# org.freedesktop.Notifications no D-Bus, o processo abre sem servidor e o aviso diz como trocar.
# Nada aqui mexe no Noctalia, nos atalhos do Hyprland ou no autostart: `lw menu status` só lê e
# mostra o que falta para a troca (modules/menus/README.md), e `lw menu funcoes` lê, função por
# função, quem faz hoje o que o Noctalia fazia (docs/sem-noctalia.md, seção 5).
#
# Dados: ~/.local/share/lw/menus/ — uso.json (o que o lançador abriu, para RECENTES),
# notificacoes.json (o histórico da central) e estado.json (não perturbe e modo jogo).
import ast
import getpass
import json
import math
import operator
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import time
import tomllib
import urllib.parse

import modules
import settings

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT/'gui'/'menus.qml'
BUS = 'org.freedesktop.Notifications'
POWER = Path('/sys/class/power_supply')
MODES = {'>': 'COMANDO', '=': 'CONTA', '/': 'ARQUIVO', '!': 'WEB'}
CODES = ('%f', '%F', '%u', '%U', '%d', '%D', '%n', '%N', '%i', '%c', '%k', '%v', '%m')
WALK_LIMIT = 40000


# ---- pequenos utilitários ---------------------------------------------------------------------
def which(name):
    """O programa está no PATH (ou em ~/.local/bin)?"""
    return shutil.which(name, path=os.environ.get('PATH', '') + ':' + str(settings.home()/'.local/bin'))


def run(*args, timeout=5):
    """Roda um programa em inglês (LC_ALL=C); (ok, saída). Nunca levanta exceção."""
    if not which(args[0]):
        return False, f'{args[0]} não instalado'
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def need(*args, timeout=5):
    """Como run(), mas a falha vira erro com a mensagem do programa."""
    ok, out = run(*args, timeout=timeout)
    if not ok:
        raise RuntimeError(f'{args[0]}: {out}' if out and not out.startswith(args[0]) else out or f'{args[0]} falhou')
    return out


def spawn(argv):
    """Abre um programa solto do lw (sessão própria, sem esperar)."""
    if not which(argv[0]):
        raise FileNotFoundError(f'{argv[0]} não instalado')
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def folder():
    """~/.local/share/lw/menus (criada na primeira gravação)."""
    base = Path(os.environ.get('XDG_DATA_HOME', settings.home()/'.local/share'))
    return base/'lw'/'menus'


def read_json(name, default):
    try:
        return json.loads((folder()/name).read_text())
    except (OSError, ValueError):
        return default


def write_json(name, value):
    """Grava atômico (temp + rename), como o resto do lw."""
    settings.write(folder()/name, json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def config(key):
    return settings.get('menus', key)


def lw_program():
    """O lw instalado, ou o rice.py deste repositório."""
    installed = settings.home()/'.local/bin/lw'
    return [str(installed)] if installed.exists() else ['python3', str(ROOT/'extras'/'rice.py')]


def shown_path(path):
    """O caminho com ~ no lugar da pasta pessoal."""
    home = str(settings.home())
    return '~' + path[len(home):] if path == home or path.startswith(home + '/') else path


def score(text, query):
    """2: contém; 1: as letras aparecem em ordem; 0: não serve."""
    text, query = text.lower(), query.lower()
    if not query or query in text:
        return 2
    i = 0
    for char in text:
        if char == query[i]:
            i += 1
            if i == len(query):
                return 1
    return 0


# ---- apps (.desktop) --------------------------------------------------------------------------
def app_dirs():
    """As pastas applications do XDG, da mais forte para a mais fraca."""
    home = os.environ.get('XDG_DATA_HOME') or str(settings.home()/'.local/share')
    rest = os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share'
    return [Path(home)/'applications'] + [Path(d)/'applications' for d in rest.split(':') if d]


def localized(entry, key):
    """Name[pt_BR], Name[pt] ou Name."""
    lang = (os.environ.get('LC_MESSAGES') or os.environ.get('LANG') or '').split('.')[0]
    for variant in (lang, lang.split('_')[0]):
        if variant and f'{key}[{variant}]' in entry:
            return entry[f'{key}[{variant}]']
    return entry.get(key, '')


def parse_desktop(path):
    """Só o grupo [Desktop Entry] de um .desktop, como dicionário."""
    entry, inside = {}, False
    try:
        lines = path.read_text(errors='replace').splitlines()
    except OSError:
        return {}
    for line in lines:
        line = line.strip()
        if line.startswith('['):
            inside = line == '[Desktop Entry]'
        elif inside and '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            entry[key.strip()] = value.strip()
    return entry


def exec_argv(text):
    """A linha Exec sem os códigos %f, %u… (o lançador não passa arquivos)."""
    try:
        words = shlex.split(text)
    except ValueError:
        return []
    out = []
    for word in words:
        if word in CODES:
            continue
        for code in CODES:
            word = word.replace(code, '')
        out.append(word.replace('%%', '%'))
    return [w for w in out if w]


def apps():
    """Os apps que aparecem no lançador: {id do .desktop: dados}."""
    desktop = os.environ.get('XDG_CURRENT_DESKTOP', 'Hyprland').split(':')
    found = {}
    for base in app_dirs():
        if not base.is_dir():
            continue
        for path in sorted(base.rglob('*.desktop')):
            ident = str(path.relative_to(base)).replace('/', '-')
            if ident in found:
                continue
            entry = parse_desktop(path)
            found[ident] = None
            if entry.get('Type') != 'Application' or entry.get('NoDisplay') == 'true' or entry.get('Hidden') == 'true':
                continue
            only = [d for d in entry.get('OnlyShowIn', '').split(';') if d]
            if only and not set(only) & set(desktop):
                continue
            if set(d for d in entry.get('NotShowIn', '').split(';') if d) & set(desktop):
                continue
            argv = exec_argv(entry.get('Exec', ''))
            if not argv or (entry.get('TryExec') and not which(entry['TryExec'])):
                continue
            found[ident] = {'id': ident, 'name': localized(entry, 'Name') or ident[:-8],
                            'about': localized(entry, 'GenericName') or localized(entry, 'Comment'),
                            'exec': argv, 'terminal': entry.get('Terminal') == 'true',
                            'keywords': localized(entry, 'Keywords').replace(';', ' ')}
    return {k: v for k, v in found.items() if v}


# ---- comandos do lw ---------------------------------------------------------------------------
def lw_commands():
    """Os comandos do lw que o lançador oferece: (argumentos, o que faz, onde roda)."""
    items = [('gui', 'abrir o LW', 'gui'), ('setup', 'módulos e dependências', 'term'),
             ('doctor', 'verificar o sistema', 'term'), ('modules list', 'módulos ligados', 'term')]
    known = modules.load()[0]
    on = settings.switches()
    for ident, spec in known.items():
        opener = spec.get('commands', {}).get('open')
        if opener and on.get(ident) and spec.get('gui'):
            items.append((opener, 'abrir ' + spec['name'], 'gui'))
    return items


def lw_item(args, about, where, query=''):
    return {'id': 'lw:' + args, 'icon': '◆', 'title': 'lw ' + args, 'sub': about, 'key': '',
            'preview': {'kind': 'LW', 'big': 'lw ' + args, 'line': about,
                        'cmd': ('$ lw ' if where == 'gui' else '$ kitty -e lw ') + args}}


# ---- arquivos ---------------------------------------------------------------------------------
def find_files(query, limit=30):
    """Arquivos cujo nome tem o texto, nas pastas de file_dirs (fd, ou uma varredura com limite)."""
    roots = [Path(d) for d in config('file_dirs') if Path(d).is_dir()]
    if not roots:
        return []
    if not query:
        return []
    if which('fd'):
        ok, out = run('fd', '--type', 'f', '--fixed-strings', '--ignore-case', '--absolute-path',
                      '--max-results', str(limit * 3), '--', query, *map(str, roots), timeout=2)
        paths = out.splitlines() if ok else []
    else:
        paths, seen = [], 0
        for root in roots:
            for base, dirs, files in os.walk(root):
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                seen += len(files)
                paths += [os.path.join(base, f) for f in files if query.lower() in f.lower()]
                if seen > WALK_LIMIT or len(paths) >= limit * 3:
                    break
    paths = sorted(set(paths), key=lambda p: (os.path.basename(p).lower().find(query.lower()) != 0, len(p)))
    return paths[:limit]


def file_item(path):
    name, parent = os.path.basename(path), shown_path(os.path.dirname(path))
    return {'id': 'file:' + path, 'icon': '▤', 'title': name, 'sub': parent, 'key': '',
            'preview': {'kind': 'ARQUIVO', 'big': name, 'line': parent,
                        'cmd': '⏎ abre no app padrão\nctrl+⏎ abre no editor\nalt+⏎ mostra a pasta'}}


# ---- contas -----------------------------------------------------------------------------------
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
       ast.USub: operator.neg, ast.UAdd: operator.pos}
NAMES = {'pi': math.pi, 'e': math.e}
FUNCS = {'sqrt': math.sqrt, 'raiz': math.sqrt, 'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
         'log': math.log, 'ln': math.log, 'log10': math.log10, 'abs': abs, 'round': round}


def calc(text):
    """Uma conta, sem eval: + - * / // % ^ (ou **), parênteses, pi, e, sqrt, log… Vírgula vale ponto."""
    text = text.replace('^', '**').replace('×', '*').replace('÷', '/').replace(',', '.').strip()
    if not text:
        raise ValueError('digite uma conta')
    if len(text) > 200:
        raise ValueError('conta longa demais')

    def value(node):
        if isinstance(node, ast.Expression):
            return value(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.Name) and node.id in NAMES:
            return NAMES[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
            return OPS[type(node.op)](value(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or abs(left) > 1e6):
                raise ValueError('número grande demais')
            return OPS[type(node.op)](left, right)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS
                and len(node.args) == 1 and not node.keywords):
            return FUNCS[node.func.id](value(node.args[0]))
        raise ValueError('não sei fazer essa conta')

    try:
        result = value(ast.parse(text, mode='eval'))
    except (SyntaxError, ZeroDivisionError, OverflowError, TypeError) as exc:
        raise ValueError('divisão por zero' if isinstance(exc, ZeroDivisionError) else 'conta incompleta') from None
    if isinstance(result, float):
        if math.isnan(result) or math.isinf(result):
            raise ValueError('sem resultado')
        if result.is_integer() and abs(result) < 1e15:
            return str(int(result))
        return f'{result:.10g}'
    return str(result)


# ---- busca do lançador ------------------------------------------------------------------------
def usage():
    return read_json('uso.json', {})


def app_item(app):
    return {'id': 'app:' + app['id'], 'icon': '▸', 'title': app['name'], 'sub': app['about'], 'key': '',
            'preview': {'kind': 'APP', 'big': app['name'], 'line': app['about'],
                        'cmd': '$ ' + ('kitty -e ' if app['terminal'] else '') + shlex.join(app['exec'])}}


def web_item(query):
    url = config('web') + urllib.parse.quote(query)
    return {'id': 'web:' + query, 'icon': '!', 'title': query or '…', 'sub': 'no navegador', 'key': '⏎',
            'preview': {'kind': 'WEB', 'big': query, 'line': '', 'cmd': f'$ xdg-open "{url}"'}}


def search(text):
    """O que o lançador mostra para o texto: {mode, query, items} (cada item com o grupo)."""
    text = text or ''
    mode = MODES.get(text[:1], 'APPS')
    query = (text[1:] if mode != 'APPS' else text).strip()
    groups = []
    if mode == 'CONTA':
        try:
            result, ok = calc(query), True
        except ValueError as exc:
            result, ok = str(exc), False
        groups.append(('RESULTADO', [{'id': 'calc:' + query if ok else '', 'icon': '=', 'title': query or 'digite uma conta',
                                      'sub': '', 'key': '⏎ copia' if ok else '',
                                      'preview': {'kind': 'CONTA', 'big': result if ok else '—', 'line': '' if ok else result,
                                                  'cmd': '⏎ copia o resultado' if ok else '', 'calc': True}}]))
    elif mode == 'WEB':
        groups.append(('BUSCAR NA WEB', [web_item(query)] if query else []))
    elif mode == 'ARQUIVO':
        groups.append(('ARQUIVOS', [file_item(p) for p in find_files(query, 12)]))
    elif mode == 'COMANDO':
        found = [lw_item(*c) for c in lw_commands() if score(c[0] + ' ' + c[1], query)]
        if query and not any(item['title'] == 'lw ' + query for item in found):
            found.append(lw_item(query, 'rodar no terminal', 'term'))
        groups.append(('COMANDOS DO LW', found))
    else:
        used = usage()
        listed = list(apps().values())
        if query:
            scored = []
            for app in listed:
                points = max(score(app['name'], query) * 3, 2 if query.lower() in (app['about'] + ' ' + app['keywords']).lower() else 0)
                if points:
                    bonus = (5 if app['name'].lower().startswith(query.lower()) else 0)
                    scored.append((-(points + bonus + min(used.get('app:' + app['id'], {}).get('count', 0), 20) / 10),
                                   app['name'].lower(), app))
            groups.append(('APPS', [app_item(a) for *_, a in sorted(scored, key=lambda s: s[:2])[:8]]))
            groups.append(('LW', [lw_item(*c) for c in lw_commands() if score(c[0] + ' ' + c[1], query)][:3]))
            if len(query) >= 3:
                groups.append(('ARQUIVOS', [file_item(p) for p in find_files(query, 3)]))
        else:
            recent = sorted((k for k in used if k.startswith('app:') and k[4:] in {a['id'] for a in listed}),
                            key=lambda k: -used[k].get('last', 0))
            by_id = {a['id']: a for a in listed}
            picked = [by_id[k[4:]] for k in recent][:6]
            picked += [a for a in sorted(listed, key=lambda a: a['name'].lower()) if a not in picked][:6 - len(picked)]
            groups.append(('RECENTES' if recent else 'APPS', [app_item(a) for a in picked]))
    items = [dict(item, group=name) for name, found in groups for item in found]
    if not items and query and mode != 'CONTA':
        items = [dict(web_item(query), group='NADA ENCONTRADO', title=f'buscar "{query}" na web')]
    return {'mode': mode, 'query': query, 'items': items}


def remember(ident):
    used = usage()
    entry = used.get(ident, {})
    used[ident] = {'count': entry.get('count', 0) + 1, 'last': time.time()}
    write_json('uso.json', used)


def editor_argv(path):
    """O editor do SISTEMA (neovim no kitty, ou o VSCode)."""
    try:
        editor = settings.get('system', 'editor')
    except (KeyError, ValueError):
        editor = 'neovim'
    return ['code', path] if editor == 'vscode' else ['kitty', '-e', 'nvim', path]


def open_item(ident, how='default'):
    """Abre o item do lançador: app, comando do lw, arquivo, conta (copia) ou busca na web."""
    kind, _, value = (ident or '').partition(':')
    if not value:
        raise ValueError('nada para abrir')
    if kind == 'app':
        app = apps().get(value)
        if not app:
            raise FileNotFoundError(f'app não encontrado: {value}')
        if which('uwsm'):
            spawn(['uwsm', 'app', '--', value])
        else:
            spawn((['kitty', '-e'] if app['terminal'] else []) + app['exec'])
        remember(ident)
        return {'opened': app['name']}
    if kind == 'lw':
        args = shlex.split(value)
        where = next((c[2] for c in lw_commands() if c[0] == value), 'term')
        spawn(lw_program() + args if where == 'gui' else ['kitty', '--hold', '-e'] + lw_program() + args)
        remember(ident)
        return {'opened': 'lw ' + value}
    if kind == 'file':
        if not Path(value).exists():
            raise FileNotFoundError(f'não existe mais: {shown_path(value)}')
        if how == 'editor':
            spawn(editor_argv(value))
        elif how == 'folder':
            spawn(['nemo', value] if which('nemo') else ['xdg-open', os.path.dirname(value)])
        else:
            spawn(['xdg-open', value])
        return {'opened': os.path.basename(value)}
    if kind == 'calc':
        result = calc(value)
        if not which('wl-copy'):
            raise FileNotFoundError('wl-copy não instalado (sudo pacman -S --needed wl-clipboard)')
        subprocess.run(['wl-copy', '--', result], timeout=5, check=True)
        return {'copied': result}
    if kind == 'web':
        spawn(['xdg-open', config('web') + urllib.parse.quote(value)])
        return {'opened': 'web'}
    raise ValueError(f'item desconhecido: {ident}')


# ---- estado próprio (não perturbe, modo jogo) -------------------------------------------------
def state():
    data = read_json('estado.json', {})
    return {'dnd': bool(data.get('dnd')), 'game': data.get('game') or {}}


def save_state(data):
    write_json('estado.json', data)


def procs(name):
    """PIDs com esse nome de programa (/proc/*/comm)."""
    found = []
    for comm in Path('/proc').glob('[0-9]*/comm'):
        try:
            if comm.read_text().strip() == name:
                found.append(int(comm.parent.name))
        except OSError:
            pass
    return found


# ---- painel rápido ----------------------------------------------------------------------------
def wifi():
    ok, out = run('nmcli', '-t', '-f', 'WIFI', 'radio')
    if not ok:
        return {'ready': False, 'on': False, 'text': 'sem nmcli'}
    on = out.strip() == 'enabled'
    ssid = ''
    if on:
        ok, nets = run('nmcli', '-t', '-f', 'ACTIVE,SSID', 'dev', 'wifi')
        ssid = next((line.split(':', 1)[1] for line in nets.splitlines() if line.startswith('yes:')), '') if ok else ''
    cable = any(k == 'ethernet' and s == 'connected' for k, s, _ in devices())
    return {'ready': True, 'on': on, 'text': ssid or ('ligado' if on else 'off' + (' · cabo ligado' if cable else ''))}


def devices():
    """(tipo, estado, conexão) de cada aparelho de rede do NetworkManager."""
    ok, out = run('nmcli', '-t', '-f', 'TYPE,STATE,CONNECTION', 'device')
    rows = []
    for line in out.splitlines() if ok else []:
        parts = line.split(':')
        if len(parts) >= 3:
            rows.append((parts[0], parts[1], ':'.join(parts[2:])))
    return rows


def network():
    for kind, status, name in devices():
        if status == 'connected' and kind in ('ethernet', 'wifi'):
            return f'rede: {"cabo" if kind == "ethernet" else "wi-fi"} · {name}'
    return 'rede: —'


def bluetooth():
    ok, out = run('bluetoothctl', 'show')
    if not ok or 'Powered:' not in out:
        return {'ready': False, 'on': False, 'text': 'sem bluetooth'}
    on = 'Powered: yes' in out
    names = []
    if on:
        ok, connected = run('bluetoothctl', 'devices', 'Connected')
        names = [line.split(' ', 2)[2] for line in connected.splitlines() if ok and line.startswith('Device ') and line.count(' ') >= 2]
    return {'ready': True, 'on': on, 'text': ', '.join(names) or ('ligado' if on else 'desligado')}


def mic():
    ok, out = run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SOURCE@')
    if not ok:
        return {'ready': False, 'on': False, 'text': 'sem microfone'}
    muted = '[MUTED]' in out
    return {'ready': True, 'on': not muted, 'text': 'mudo' if muted else 'ativo'}


def night():
    on = bool(procs('hyprsunset'))
    return {'ready': bool(which('hyprsunset')) or on, 'on': on,
            'text': f'{config("night_temp")} K' if on else 'desligada'}


def volume():
    ok, out = run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@')
    try:
        value = round(float(out.split()[1]) * 100) if ok else 0
    except (IndexError, ValueError):
        ok, value = False, 0
    return {'ready': ok, 'value': value, 'muted': ok and '[MUTED]' in out}


def brightness():
    ok, out = run('brightnessctl', '-m')
    try:
        value = int(out.splitlines()[0].split(',')[3].rstrip('%')) if ok else 0
    except (IndexError, ValueError):
        ok, value = False, 0
    return {'ready': ok, 'value': value}


def sinks():
    ok, out = run('pactl', '-f', 'json', 'list', 'sinks')
    try:
        found = json.loads(out) if ok else []
    except ValueError:
        found = []
    default = run('pactl', 'get-default-sink')[1] if found else ''
    return [{'name': s.get('name', ''), 'description': s.get('description') or s.get('name', ''),
             'default': s.get('name') == default} for s in found if s.get('name')]


def player():
    fmt = '{{status}}\t{{xesam:title}}\t{{xesam:artist}}\t{{position}}\t{{mpris:length}}'
    ok, out = run('playerctl', '-p', 'cliamp', 'metadata', '--format', fmt)
    parts = out.split('\t') if ok else []
    if len(parts) < 5:
        return {'ready': False, 'playing': False, 'title': '', 'artist': '', 'progress': 0}
    try:
        progress = min(100, round(int(parts[3]) / int(parts[4]) * 100)) if int(parts[4] or 0) else 0
    except ValueError:
        progress = 0
    return {'ready': True, 'playing': parts[0] == 'Playing', 'title': parts[1] or 'sem título',
            'artist': parts[2], 'progress': progress}


def battery():
    for bat in sorted(POWER.glob('BAT*')):
        try:
            level = (bat/'capacity').read_text().strip()
            status = (bat/'status').read_text().strip()
        except OSError:
            continue
        words = {'Charging': 'carregando', 'Discharging': 'na bateria', 'Full': 'cheia'}
        return f'bateria {level}%' + (f' · {words[status]}' if status in words else '')
    return 'bateria —'


def uptime():
    try:
        seconds = int(float(Path('/proc/uptime').read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return '—'
    hours, minutes = seconds // 3600, seconds % 3600 // 60
    return f'{hours // 24}d {hours % 24}h' if hours >= 24 else f'{hours}h {minutes}m'


def quick():
    """Tudo que o painel rápido mostra; o que falta fica com ready = false."""
    own = state()
    game = bool(own['game'].get('on'))
    toggles = [dict(wifi(), id='wifi', name='Wi-Fi'), dict(bluetooth(), id='bluetooth', name='Bluetooth'),
               {'id': 'dnd', 'name': 'Não perturbe', 'ready': True, 'on': own['dnd'],
                'text': 'notificações seguram' if own['dnd'] else 'off'},
               dict(night(), id='night', name='Luz noturna'), dict(mic(), id='mic', name='Microfone'),
               {'id': 'game', 'name': 'Modo jogo', 'ready': bool(which('hyprctl')), 'on': game,
                'text': 'sem animações, sem notif.' if game else 'off'}]
    return {'toggles': toggles, 'volume': volume(), 'brightness': brightness(), 'sinks': sinks(),
            'player': player(), 'battery': battery(), 'network': network(),
            'user': f'{getpass.getuser()}@{socket.gethostname()}', 'uptime': uptime()}


def percent(value, low=0):
    try:
        number = int(float(value))
    except ValueError:
        raise ValueError(f'esperava um número de {low} a 100: {value}') from None
    return max(low, min(100, number))


def onoff(value):
    if value not in ('on', 'off'):
        raise ValueError(f'esperava on ou off: {value}')
    return value == 'on'


def set_dnd(on):
    data = read_json('estado.json', {})
    data['dnd'] = on
    save_state(data)


def set_game(on):
    """Modo jogo: desliga as animações do Hyprland e liga o não perturbe; desligar devolve como estava."""
    data = read_json('estado.json', {})
    game = data.get('game') or {}
    if on and not game.get('on'):
        out = need('hyprctl', '-j', 'getoption', 'animations:enabled')
        try:
            before = int(json.loads(out).get('int', 1))
        except (ValueError, AttributeError):
            before = 1
        need('hyprctl', 'keyword', 'animations:enabled', '0')
        data['game'] = {'on': True, 'animations': before, 'dnd': bool(data.get('dnd'))}
        data['dnd'] = True
    elif not on and game.get('on'):
        need('hyprctl', 'keyword', 'animations:enabled', str(game.get('animations', 1)))
        data['dnd'] = bool(game.get('dnd'))
        data['game'] = {'on': False}
    save_state(data)


def set_value(key, value):
    """lw menu set CHAVE VALOR: wifi|bluetooth|dnd|night|mic|game on|off, volume|brightness N, sink NOME."""
    if key == 'wifi':
        need('nmcli', 'radio', 'wifi', 'on' if onoff(value) else 'off')
    elif key == 'bluetooth':
        need('bluetoothctl', 'power', 'on' if onoff(value) else 'off')
    elif key == 'dnd':
        set_dnd(onoff(value))
    elif key == 'night':
        if onoff(value):
            if not procs('hyprsunset'):
                spawn(['hyprsunset', '-t', str(config('night_temp'))])
        else:
            for pid in procs('hyprsunset'):
                os.kill(pid, 15)
    elif key == 'mic':
        need('wpctl', 'set-mute', '@DEFAULT_AUDIO_SOURCE@', '0' if onoff(value) else '1')
    elif key == 'game':
        set_game(onoff(value))
    elif key == 'volume':
        need('wpctl', 'set-volume', '@DEFAULT_AUDIO_SINK@', f'{percent(value)}%')
    elif key == 'brightness':
        need('brightnessctl', '-q', 'set', f'{percent(value, 5)}%')
    elif key == 'sink':
        if value not in [s['name'] for s in sinks()]:
            raise ValueError(f'saída de áudio desconhecida: {value}')
        need('pactl', 'set-default-sink', value)
    else:
        raise ValueError(f'chave desconhecida: {key}')
    return {'key': key, 'value': value}


def media(op):
    names = {'toggle': 'play-pause', 'next': 'next', 'prev': 'previous'}
    need('playerctl', '-p', 'cliamp', names[op])
    return {'media': op}


def power(op, yes=False):
    """Bloquear e suspender direto; reiniciar e desligar só com --yes (a tela pede segurar 1 s)."""
    if op in ('reboot', 'poweroff') and not yes:
        raise ValueError(f'{op} precisa de --yes')
    if op == 'lock':
        if which('noctalia'):
            need('noctalia', 'msg', 'session', 'lock')
        else:
            need('loginctl', 'lock-session')
    else:
        need('systemctl', op)
    return {'power': op}


# ---- notificações -----------------------------------------------------------------------------
def history():
    data = read_json('notificacoes.json', [])
    return data if isinstance(data, list) else []


def notif_add(app, summary, body='', urgency=1, nid=0):
    """Guarda uma notificação e diz se o toast aparece (não perturbe segura; crítica sempre passa)."""
    own = state()
    held = own['dnd'] or bool(own['game'].get('on'))
    entry = {'key': str(time.time_ns()), 'id': nid, 'app': app or 'sem nome', 'summary': summary, 'body': body,
             'urgency': urgency, 'time': time.time()}
    items = [entry] + history()
    write_json('notificacoes.json', items[:max(1, int(config('history')))])
    return {'show': urgency >= 2 or not held, 'entry': entry}


def notif_list():
    """O histórico por app, o mais novo primeiro, e o não perturbe."""
    groups = {}
    for item in history():
        groups.setdefault(item.get('app', 'sem nome'), []).append(dict(item, clock=time.strftime('%H:%M', time.localtime(item.get('time', 0)))))
    return {'dnd': state()['dnd'], 'total': sum(len(v) for v in groups.values()),
            'groups': [{'app': app, 'count': len(items), 'items': items} for app, items in groups.items()]}


def notif_clear(app=None):
    before = history()
    kept = [item for item in before if app is not None and item.get('app') != app]
    write_json('notificacoes.json', kept)
    return {'removed': len(before) - len(kept), 'left': len(kept)}


# ---- o processo dos menus ---------------------------------------------------------------------
def instances():
    """PIDs dos Quickshell rodando gui/menus.qml (qs list --all)."""
    ok, out = run('qs', 'list', '--all', timeout=3)
    pids, pid = [], None
    for line in out.splitlines() if ok else []:
        line = line.strip()
        if line.startswith('Process ID:'):
            pid = int(line.split(':', 1)[1])
        elif line.startswith('Config path:') and pid and line.split(':', 1)[1].strip() == str(SHELL):
            pids.append(pid)
    return pids


def bus_owner(name=BUS):
    """Quem tem esse nome (org.freedesktop.Notifications, se nada for dito) no D-Bus da sessão: {pid, program} ou None."""
    ok, out = run('busctl', '--user', 'status', name, timeout=3)
    if not ok:
        return None
    fields = dict(line.split('=', 1) for line in out.splitlines() if '=' in line)
    if 'PID' not in fields:
        return None
    return {'pid': int(fields['PID']) if fields['PID'].isdigit() else 0, 'program': fields.get('Comm', '?')}


def hypr_binds():
    """As linhas que ligam SUPER+Espaço e SUPER+CTRL+Espaço hoje, em ~/.config/hypr (só leitura)."""
    base = Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'hypr'
    found = []
    if not base.is_dir():
        return found
    for path in sorted(base.rglob('*.lua')):
        try:
            lines = path.read_text(errors='replace').splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            code = line.split('--', 1)[0]
            if 'hl.bind' not in code:
                continue
            # Só a tecla (o 1º argumento): "workspace" ou "BackSpace" no resto da linha não contam.
            keys = code.split('hl.bind', 1)[1].split(',', 1)[0]
            parts = [p.strip().upper() for p in '+'.join(re.findall(r'"([^"]*)"', keys)).split('+') if p.strip()]
            if 'mainMod' in keys:
                parts.insert(0, 'SUPER')
            if parts[-1:] != ['SPACE'] or 'SUPER' not in parts:
                continue
            mods = set(parts[:-1]) - {'SUPER'}
            if mods - {'CONTROL', 'CTRL'}:
                continue
            combo = 'SUPER+CTRL+Espaço' if mods else 'SUPER+Espaço'
            found.append({'keys': combo, 'file': shown_path(str(path)), 'line': number, 'text': line.strip(),
                          'ours': 'lw menu' in code})
    return found


def noctalia_daemon():
    """O enable_daemon de [notification] no config do Noctalia (ausente = ligado)."""
    path = Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'noctalia'/'config.toml'
    try:
        table = tomllib.loads(path.read_text()).get('notification', {})
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return True
    return bool(table.get('enable_daemon', True)) if isinstance(table, dict) else True


def status():
    """Os menus estão no ar? Quem é o servidor de notificações? O que falta para a troca."""
    pids = instances()
    owner = bus_owner()
    ours = bool(owner and owner['pid'] in pids)
    binds = hypr_binds()
    daemon = noctalia_daemon()
    base = Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'hypr'
    autostart = base.is_dir() and any('lw menu run' in line.split('--', 1)[0]
                                      for p in base.rglob('*.lua') for line in p.read_text(errors='replace').splitlines())
    steps = [
        {'id': 'noctalia', 'done': daemon is not True and (not owner or ours),
         'text': 'Noctalia ainda tem notification.enable_daemon = true' if daemon is True else
                 f'{owner["program"]} ainda é o servidor de notificações' if owner and not ours else
                 'nenhum outro servidor de notificações'},
        {'id': 'launcher', 'done': any(b['ours'] for b in binds if b['keys'] == 'SUPER+Espaço')
                                   and not any(not b['ours'] for b in binds if b['keys'] == 'SUPER+Espaço'),
         'text': 'SUPER+Espaço → lw menu launcher'},
        {'id': 'panel', 'done': any(b['ours'] for b in binds if b['keys'] == 'SUPER+CTRL+Espaço')
                                and not any(not b['ours'] for b in binds if b['keys'] == 'SUPER+CTRL+Espaço'),
         'text': 'SUPER+CTRL+Espaço → lw menu panel'},
        {'id': 'autostart', 'done': autostart, 'text': 'lw menu run no autostart do Hyprland'}]
    return {'running': bool(pids), 'pids': pids, 'owner': owner, 'ours': ours,
            'parts': {k: bool(config(k)) for k in ('launcher', 'panel', 'notifications')},
            'binds': binds, 'switch': steps}


def environment(notify):
    """As variáveis que o processo dos menus lê (as mesmas do lw gui, mais as partes)."""
    known, _ = modules.load()
    on = settings.switches()
    listed = [dict(id=i, name=m['name'], enabled=on.get(i, False), config=settings.section(i) if m.get('config') else {})
              for i, m in known.items()]
    env = dict(os.environ, LW_MODULES=json.dumps(listed, ensure_ascii=False),
               LW_MENUS_NOTIFY='1' if notify else '0',
               LW_MENUS_LAUNCHER='1' if config('launcher') else '0',
               LW_MENUS_PANEL='1' if config('panel') else '0',
               LW_MENUS_TOAST=str(config('toast_seconds')))
    env.pop('QT_QUICK_BACKEND', None)
    local = str(settings.home()/'.local'/'bin')
    if local not in env.get('PATH', '').split(':'):
        env['PATH'] = local + ':' + env.get('PATH', '')
    return env


def start():
    """lw menu run: abre o processo dos menus. Nunca um segundo servidor de notificações."""
    pids = instances()
    if pids:
        owner = bus_owner()
        return {'started': False, 'running': True, 'notifications': bool(owner and owner['pid'] in pids)}, []
    if not which('qs'):
        raise FileNotFoundError('qs não instalado (sudo pacman -S --needed quickshell)')
    warnings = []
    notify = bool(config('notifications'))
    owner = bus_owner() if notify else None
    if owner:
        notify = False
        warnings.append(f'{owner["program"]} já é o servidor de notificações: os menus abrem sem ele '
                        '(a troca está em modules/menus/README.md)')
    daemon(['qs', '-n', '-d', '-p', str(SHELL)], environment(notify))
    return {'started': True, 'running': True, 'notifications': notify}, warnings


def daemon(argv, env):
    """Solta o Quickshell dos menus (ele mesmo vira daemon com -d)."""
    subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def ipc(*args):
    return run('qs', '-p', str(SHELL), 'ipc', 'call', 'menus', *args, timeout=5)


def show(part):
    """lw menu launcher|panel|center: abre ou fecha (abre o processo antes, se preciso)."""
    if part == 'launcher' and not config('launcher') or part == 'panel' and not config('panel'):
        raise ValueError(f'{part} desligado em [menus] no config.toml')
    warnings = []
    if not instances():
        warnings = start()[1]
        for _ in range(50):
            if ipc('ping')[0]:
                break
            time.sleep(0.1)
    ok, out = ipc('toggle', part)
    if not ok:
        raise RuntimeError(out or 'os menus não responderam')
    return {'shown': out.strip()}, warnings


def stop():
    """lw menu stop: fecha o processo dos menus (o servidor de notificações sai junto)."""
    pids = instances()
    if pids:
        ipc('quit')
    return {'stopped': bool(pids)}


# ---- sem Noctalia: quem faz cada função dele hoje (lw menu funcoes) ---------------------------
# Só leitura: processos, nomes no D-Bus, serviços do usuário, os .lua de ~/.config/hypr e a config
# efetiva do Noctalia (`noctalia msg config-get`). Cada linha tem um estado, do mais grave ao menos:
# erro (o substituto está lá e não funciona), faltando (ninguém faz), noctalia (ele ainda faz),
# ativo (o substituto faz e ele não) e desligado (função que ficou desligada de propósito).
SYS_MODULE = Path('/sys/module')
PROFILE_D = Path('/etc/profile.d/Hyprland.sh')
BACKLIGHT = Path('/sys/class/backlight')
# O hyprpolkitagent fica fora do PATH (/usr/lib/hyprpolkitagent/); o pacote é visto pela unidade do systemd.
POLKIT_UNIT = Path('/usr/lib/systemd/user/hyprpolkitagent.service')
PLAN = 'docs/sem-noctalia.md'
GTK_QT = (('.config/gtk-3.0/gtk.css', 'noctalia.css'), ('.config/gtk-4.0/gtk.css', 'noctalia.css'),
          ('.config/qt5ct/qt5ct.conf', 'colors/noctalia.conf'), ('.config/qt6ct/qt6ct.conf', 'colors/noctalia.conf'))


def config_home():
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))


def read(path):
    try:
        return Path(path).read_text(errors='replace')
    except OSError:
        return ''


def cmdlines():
    """As linhas de comando de todos os processos (/proc/*/cmdline), com espaço no lugar do \\0."""
    found = []
    for path in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            found.append(path.read_bytes().replace(b'\0', b' ').decode(errors='replace').strip())
        except OSError:
            pass
    return found


def environ_of(pid):
    """As variáveis de ambiente de um processo (/proc/<pid>/environ)."""
    try:
        raw = Path(f'/proc/{pid}/environ').read_bytes().decode(errors='replace')
    except OSError:
        return {}
    return dict(item.split('=', 1) for item in raw.split('\0') if '=' in item)


def canon(text):
    """'SUPER + CONTROL + Space' → 'CTRL+SUPER+SPACE': a mesma tecla escrita de qualquer jeito."""
    parts = [p.strip().upper() for p in text.split('+') if p.strip()]
    parts = ['CTRL' if p == 'CONTROL' else p for p in parts]
    return '+'.join(sorted(set(parts[:-1])) + parts[-1:])


def lua_binds():
    """Todos os hl.bind dos .lua de ~/.config/hypr: {keys, code, noctalia, file, line} (só leitura)."""
    base = config_home()/'hypr'
    found = []
    for path in sorted(base.rglob('*.lua')) if base.is_dir() else []:
        for number, line in enumerate(read(path).splitlines(), 1):
            code = line.split('--', 1)[0]
            if 'hl.bind(' not in code:
                continue
            keys = code.split('hl.bind(', 1)[1].split(',', 1)[0]
            text = ('SUPER + ' if 'mainMod' in keys else '') + ''.join(re.findall(r'"([^"]*)"', keys))
            found.append({'keys': canon(text), 'code': code, 'noctalia': 'noctCall' in code or 'noctalia' in code,
                          'file': shown_path(str(path)), 'line': number})
    return found


def keys_report(binds, keys, words):
    """Para cada tecla, quem ela chama: as do Noctalia, as do substituto, as duas e as que não existem."""
    words = (words,) if isinstance(words, str) else words
    out = {'noct': [], 'ours': [], 'both': [], 'none': []}
    for key in keys:
        found = [b for b in binds if b['keys'] == canon(key)]
        noct = any(b['noctalia'] for b in found)
        ours = any(not b['noctalia'] and any(w in b['code'] for w in words) for b in found)
        out['both' if noct and ours else 'noct' if noct else 'ours' if ours else 'none'].append(key)
    return out


def noctalia_options(running):
    """A config efetiva do Noctalia, seção por seção (vazio com ele fechado ou sem resposta)."""
    sections = {}
    for name in ('shell', 'notification', 'lockscreen', 'idle', 'osd', 'wallpaper', 'nightlight', 'audio'):
        ok, out = run('noctalia', 'msg', 'config-get', name, timeout=3) if running else (False, '')
        try:
            sections[name] = tomllib.loads(out) if ok else {}
        except ValueError:
            sections[name] = {}
    return sections


def hypr_conf(name):
    """Linhas com valor de ~/.config/hypr/<name> (sem comentários), e se o arquivo existe."""
    path = config_home()/'hypr'/name
    lines = [line.split('#', 1)[0].strip() for line in read(path).splitlines()]
    return path.is_file(), [line for line in lines if line]


def has_key(lines, key):
    return any(line.startswith(key) and '=' in line and line.split('=', 1)[1].strip() for line in lines)


def pacman_step(program, package=None):
    return '' if which(program) else f'sudo pacman -S --needed {package or program}'


def row(ident, f, funcao, substituto, sessao, *, sub, noc, erro='', falta='', feito='', off=False, offtext='desligado',
        passo='', opcional=False, antes='Noctalia'):
    """Uma linha da tela SEM NOCTALIA. A ordem dos testes é a da gravidade."""
    estado = 'erro' if erro else 'noctalia' if noc else 'ativo' if sub else 'desligado' if off or opcional else 'faltando'
    detalhe = {'erro': erro,
               'noctalia': (falta + '; ' if falta else '') + ('o Noctalia ainda faz' if antes == 'Noctalia' else f'ainda vem do {antes}'),
               'ativo': feito or f'{substituto} faz',
               'desligado': offtext,
               'faltando': (falta + '; ' if falta else '') + ('o Noctalia não faz' if antes == 'Noctalia' else f'nem o {antes}')}[estado]
    return {'id': ident, 'f': f, 'funcao': funcao, 'antes': antes, 'substituto': substituto, 'estado': estado,
            'detalhe': detalhe, 'sessao': sessao, 'opcional': opcional,
            'passo': '' if estado in ('ativo', 'desligado') else passo or f'{PLAN}, sessão {sessao}'}


def by_keys(ident, f, funcao, substituto, sessao, report, on, words, passo='', **extra):
    """Linha de uma função que vive só nos atalhos (volume, mídia, captura…)."""
    shown = ' '.join(words) if isinstance(words, tuple) else words
    falta = ', '.join(([f'{", ".join(report["noct"])} → noctalia msg'] if report['noct'] else []) +
                      ([f'{", ".join(report["none"])} sem atalho'] if report['none'] else []))
    return row(ident, f, funcao, substituto, sessao, sub=not report['noct'] and not report['none'],
               noc=on and bool(report['noct']), passo=passo,
               erro=f'{", ".join(report["both"])} chama o Noctalia e {shown} ao mesmo tempo' if report['both'] else '',
               falta=falta, feito=f'os atalhos chamam {shown}', **extra)


def funcoes():
    """lw menu funcoes: F1–F27 de docs/sem-noctalia.md e o ambiente NVIDIA, com o estado de hoje. Só lê."""
    pids = procs('noctalia')
    on = bool(pids)
    opts = noctalia_options(on)

    def opt(section, key, default=True):
        value = opts.get(section, {}).get(key, default)
        return on and bool(value)

    binds = lua_binds()
    keys = lambda names, words: keys_report(binds, names, words)
    lines = cmdlines()
    menus_pids = instances()
    items = []

    # F1 polkit
    service = run('systemctl', '--user', 'is-active', 'hyprpolkitagent', timeout=3)[1].strip() or 'inactive'
    agent = service == 'active'
    noct_agent = opt('shell', 'polkit_agent')
    installed = bool(which('hyprpolkitagent')) or POLKIT_UNIT.is_file()
    # O polkit aceita um agente por sessão: o Noctalia solta o dele antes de o hyprpolkitagent subir.
    noct_off = 'noctalia msg config-set shell.polkit_agent false'
    items.append(row('polkit', 'F1', 'Senha de administrador (polkit)', 'hyprpolkitagent', 'S3', sub=agent, noc=noct_agent,
                     erro='hyprpolkitagent falhou (systemctl --user status hyprpolkitagent)' if service == 'failed' else
                          'dois agentes de polkit: hyprpolkitagent e o Noctalia (polkit_agent = true)' if agent and noct_agent else '',
                     falta=f'hyprpolkitagent {service}' if installed or agent else 'hyprpolkitagent não instalado',
                     passo=('' if installed else 'sudo pacman -S --needed hyprpolkitagent') or
                           (f'{noct_off} && systemctl --user restart hyprpolkitagent' if agent and noct_agent else
                            'journalctl --user -u hyprpolkitagent -n 20, depois systemctl --user restart hyprpolkitagent' if service == 'failed' else
                            (f'{noct_off} && ' if noct_agent else '') + 'systemctl --user enable --now hyprpolkitagent')))
    # F2 PIN do Bluetooth, F3 senha do Wi-Fi
    blueman = bool(procs('blueman-applet'))
    items.append(row('bluetooth-pin', 'F2', 'PIN do Bluetooth', 'blueman-applet', 'S7', sub=blueman, noc=on,
                     falta='blueman-applet rodando também' if blueman else 'blueman-applet parado', passo=pacman_step('blueman-applet', 'blueman')))
    nm = bool(procs('nm-applet')) or bool(which('nmtui'))
    items.append(row('wifi-senha', 'F3', 'Senha do Wi-Fi', 'nmtui', 'S7', sub=nm, noc=on,
                     falta='nmtui presente também' if nm else 'sem nmtui', passo=pacman_step('nmtui', 'networkmanager')))
    # F4 notificações
    owner = bus_owner()
    ours = bool(owner and owner['pid'] in menus_pids)
    items.append(row('notificacoes', 'F4', 'Notificações', 'MENUS (lw menu run)', 'S7', sub=ours, noc=bool(owner and owner['program'] == 'noctalia'),
                     erro=f'{owner["program"]} tem o nome org.freedesktop.Notifications' if owner and not ours and owner['program'] != 'noctalia' else '',
                     falta='os menus estão no ar sem o servidor' if menus_pids else 'os menus estão parados',
                     feito='os menus são o servidor de notificações'))
    # F5 bloqueio; F6 bloquear no logind; F7 antes de suspender; F8 idle; F9 inibir
    lock_conf = hypr_conf('hyprlock.conf')[0]
    lock_bind = keys(['SUPER + L'], ('loginctl lock-session', 'hyprlock'))
    hyprlock = bool(which('hyprlock'))
    items.append(row('bloqueio', 'F5', 'Bloqueio de tela', 'hyprlock', 'S4', sub=hyprlock and lock_conf and not lock_bind['noct'],
                     noc=opt('lockscreen', 'enabled'),
                     falta='hyprlock não instalado' if not hyprlock else 'sem ~/.config/hypr/hyprlock.conf' if not lock_conf else
                           'SUPER+L → noctalia msg' if lock_bind['noct'] else '',
                     passo=pacman_step('hyprlock')))
    idle_exists, idle_lines = hypr_conf('hypridle.conf')
    hypridle = bool(procs('hypridle'))
    lock_cmd, sleep_cmd = has_key(idle_lines, 'lock_cmd'), has_key(idle_lines, 'before_sleep_cmd')
    idle_why = 'hypridle não instalado' if not which('hypridle') else 'sem ~/.config/hypr/hypridle.conf' if not idle_exists else \
               'hypridle parado' if not hypridle else ''
    items.append(row('bloqueio-logind', 'F6', 'Bloquear quando o logind pede', 'hypridle (lock_cmd)', 'S4',
                     sub=hypridle and lock_cmd, noc=opt('lockscreen', 'enabled'),
                     erro='lock_cmd chama o hyprlock, que não está instalado' if hypridle and lock_cmd and not hyprlock else
                          'dois bloqueios respondem ao logind: hypridle e o Noctalia' if hypridle and lock_cmd and opt('lockscreen', 'enabled') else '',
                     falta=idle_why or ('' if lock_cmd else 'hypridle.conf sem lock_cmd'), passo=pacman_step('hypridle')))
    noc_sleep = opt('lockscreen', 'enabled') and opt('lockscreen', 'lock_before_suspend')
    items.append(row('bloqueio-suspender', 'F7', 'Bloquear antes de suspender', 'hypridle (before_sleep_cmd)', 'S4',
                     sub=hypridle and sleep_cmd, noc=noc_sleep,
                     erro='dois bloqueios antes de suspender: hypridle e o Noctalia' if hypridle and sleep_cmd and noc_sleep else '',
                     falta=idle_why or ('' if sleep_cmd else 'hypridle.conf sem before_sleep_cmd'), passo=pacman_step('hypridle')))
    behaviors = opts.get('idle', {}).get('behavior', {})
    noc_idle = on and any(isinstance(b, dict) and b.get('enabled') for b in behaviors.values())
    items.append(row('idle', 'F8', 'Idle (bloquear, apagar, suspender por tempo)', 'hypridle', 'S4',
                     sub=hypridle and any(line.startswith('listener') for line in idle_lines), noc=noc_idle, off=True,
                     offtext='desligado, como hoje', feito='listeners do hypridle'))
    saver = bus_owner('org.freedesktop.ScreenSaver')
    items.append(row('inibir-idle', 'F9', 'Inibir o idle (vídeo, jogos)', 'hypridle', 'S4',
                     sub=bool(saver and saver['program'] == 'hypridle'), noc=bool(saver and saver['program'] == 'noctalia'),
                     erro=f'{saver["program"]} tem org.freedesktop.ScreenSaver' if saver and saver['program'] not in ('noctalia', 'hypridle') else '',
                     off=not saver and not noc_idle and not (hypridle and any(line.startswith('listener') for line in idle_lines)),
                     offtext='sem idle ligado, nada a inibir'))
    # F10 OSD, F11 volume, F12 brilho, F13 mídia
    items.append(row('osd', 'F10', 'OSD (volume, brilho, mic)', 'MENUS (lw menu osd)', 'S5', sub=False, noc=opt('osd', 'enabled'),
                     falta='o OSD dos MENUS ainda não existe'))
    music = 'noctalia' in read(ROOT/'gui'/'Music.qml')
    volume_keys = keys(['XF86AudioRaiseVolume', 'XF86AudioLowerVolume', 'XF86AudioMute', 'XF86AudioMicMute',
                        'SUPER + Minus', 'SUPER + equal'], 'wpctl')
    if music:
        volume_keys['noct'].append('VOL do MÚSICA')
    items.append(by_keys('volume', 'F11', 'Volume, mic e mudo', 'wpctl', 'S5', volume_keys, on, 'wpctl'))
    light = keys(['XF86MonBrightnessUp', 'XF86MonBrightnessDown'], ('brightnessctl', 'ddcutil'))
    backlight = BACKLIGHT.is_dir() and any(BACKLIGHT.iterdir())
    items.append(by_keys('brilho', 'F12', 'Brilho', 'brightnessctl / ddcutil', 'S5', light, on, ('brightnessctl', 'ddcutil'),
                         off=not backlight, offtext='sem backlight (monitor externo); só com ddcutil'))
    items.append(by_keys('midia', 'F13', 'Teclas de mídia', 'playerctl', 'S5',
                         keys(['XF86AudioPlay', 'XF86AudioPause', 'XF86AudioNext', 'XF86AudioPrev'], 'playerctl'), on, 'playerctl'))
    # F14 wallpaper, F15 tema GTK/Qt, F16 greeter, F17 barra, F18 bandeja
    paper = bool(procs('hyprpaper'))
    active_ok, active = run('hyprctl', 'hyprpaper', 'listactive', timeout=3) if paper else (False, '')
    chosen = next((line.split('=', 1)[1].strip() for line in read(config_home()/'waypaper'/'config.ini').splitlines()
                   if line.split('=', 1)[0].strip() == 'wallpaper'), '')
    noc_paper = opt('wallpaper', 'enabled')
    items.append(row('wallpaper', 'F14', 'Wallpaper', 'hyprpaper', 'S6', sub=paper and active_ok, noc=noc_paper,
                     erro='hyprpaper no ar sem responder ao listactive' if paper and not active_ok else
                          'dois desenham o fundo: hyprpaper e o Noctalia' if paper and noc_paper else
                          'o hyprpaper mostra outro arquivo que não o do Waypaper' if paper and chosen and Path(chosen).name not in active else '',
                     falta='hyprpaper parado', feito='hyprpaper desenha o fundo', passo=pacman_step('hyprpaper')))
    home = settings.home()
    stale = [shown_path(str(home/path)) for path, mark in GTK_QT
             if any(mark in line for line in read(home/path).splitlines() if line.startswith(('@import', 'color_scheme_path')))]
    palette = 'noctalia' in read(ROOT/'gui'/'Theme.qml')
    items.append(row('tema', 'F15', 'Cores do GTK, do Qt e da janela do LW', 'theme.py (LW)', 'S6', sub=not stale and not palette,
                     noc=on and bool(stale or palette),
                     falta=', '.join(stale + (['gui/Theme.qml lê a paleta do Noctalia'] if palette else [])) + ' seguem o Noctalia'
                           if stale or palette else ''))
    items.append(row('greeter', 'F16', 'Tema na tela de login', 'nenhum', 'S6', sub=False, noc=on, opcional=True,
                     offtext='envio do tema indisponível; o greeter fica com o último'))
    waybar = bool(procs('waybar'))
    reserve = 'bar-show' in read(ROOT/'scripts'/'session.py')
    items.append(row('barra', 'F17', 'Barra de reserva', 'Waybar', 'S7', sub=waybar and not reserve, noc=on and reserve,
                     falta=('Waybar no ar' if waybar else 'Waybar parada') + (', a barra do Noctalia é a reserva' if reserve else ''),
                     feito='a Waybar sozinha'))
    tray = bus_owner('org.kde.StatusNotifierWatcher')
    items.append(row('bandeja', 'F18', 'Bandeja (tray)', 'Waybar (tray)', 'S7', sub=bool(tray and tray['program'] != 'noctalia'),
                     noc=bool(tray and tray['program'] == 'noctalia'), falta='a barra dele está escondida, os ícones não aparecem',
                     feito=f'{tray["program"]} é o watcher' if tray else ''))
    # F19 lançador e emoji, F20 central, F21 sessão, F22 janelas, F23 área de transferência, F24 captura, F25 configurações
    items.append(by_keys('lancador', 'F19', 'Lançador', 'MENUS (lw menu launcher)', 'S7', keys(['SUPER + Space'], 'lw menu'), on, 'lw menu'))
    emoji = keys(['SUPER + period'], 'lw menu')
    items.append(row('emoji', 'F19', 'Emoji', 'nenhum', 'S7', sub=False, noc=on and bool(emoji['noct']), opcional=True,
                     offtext='sem seletor de emoji'))
    items.append(by_keys('central', 'F20', 'Central de controle e notificações', 'MENUS (lw menu panel / center)', 'S7',
                         keys(['SUPER + X', 'SUPER + A'], 'lw menu'), on, 'lw menu'))
    items.append(by_keys('sessao', 'F21', 'Menu de sessão', 'MENUS (lw menu panel)', 'S7',
                         keys(['SUPER + CONTROL + Space'], 'lw menu'), on, 'lw menu'))
    items.append(by_keys('janelas', 'F22', 'Troca de janelas', 'Hyprland (cycle_next)', 'S7',
                         keys(['SUPER + Tab'], ('cycle', 'focuscurrentorlast')), on, 'o Hyprland'))
    watcher = any('wl-paste' in line and 'cliphist' in line for line in lines)
    clip = keys(['SUPER + V'], 'cliphist')
    clip_row = by_keys('clipboard', 'F23', 'Histórico da área de transferência', 'cliphist', 'S7', clip, opt('shell', 'clipboard_enabled'),
                       'cliphist', passo=pacman_step('cliphist'))
    if clip_row['estado'] == 'ativo' and not watcher:
        clip_row.update(estado='faltando', detalhe='o atalho chama o cliphist, mas wl-paste --watch cliphist store não roda',
                        passo=f'{PLAN}, sessão S7')
    items.append(clip_row)
    items.append(by_keys('captura', 'F24', 'Captura de tela', 'grim + slurp + swash', 'S7',
                         keys(['Print', 'SUPER + Print'], 'grim'), on, 'grim', passo=pacman_step('grim')))
    items.append(row('configuracoes', 'F25', 'Janela de configurações do Noctalia', 'nenhum', 'S8', sub=False,
                     noc=on and bool(keys(['SUPER + Z'], ())['noct']), opcional=True, offtext='não há o que configurar'))
    # F26 luz noturna e energia, F27 sons
    sunset = bool(procs('hyprsunset'))
    items.append(row('luz-noturna', 'F26', 'Luz noturna', 'hyprsunset', 'S7', sub=sunset, noc=opt('nightlight', 'enabled', False),
                     off=True, offtext='desligada, como hoje', feito='hyprsunset no ar'))
    sounds = any(opt('audio', k, False) for k in ('enable_power_sounds', 'enable_screenshot_sounds'))
    items.append(row('sons', 'F27', 'Sons de energia e de captura', 'nenhum', 'S8', sub=False, noc=sounds, opcional=True,
                     offtext='sem sons de energia e de captura'))
    items.append(nvidia_row())

    blocking = [i for i in items if i['estado'] in ('erro', 'faltando', 'noctalia') and not i['opcional']]
    counted = [i for i in items if not i['opcional']]
    return {'noctalia': {'running': on, 'pid': pids[0] if pids else 0, 'installed': bool(which('noctalia'))},
            'items': items, 'pode_sair': not blocking, 'pendentes': len(blocking),
            'prontas': len(counted) - len(blocking), 'total': len(counted)}


def nvidia_row():
    """GBM_BACKEND/EGL_PLATFORM: hoje vêm do /etc/profile.d/Hyprland.sh do pacote cachyos-hypr-noctalia."""
    only_nvidia = (SYS_MODULE/'nvidia').is_dir() and not (SYS_MODULE/'i915').is_dir() and not (SYS_MODULE/'amdgpu').is_dir()
    base = config_home()
    sources = [base/'uwsm'/'env'] + (sorted((base/'hypr').rglob('*.lua')) if (base/'hypr').is_dir() else [])
    mine = next((shown_path(str(path)) for path in sources
                 if any('GBM_BACKEND' in line.split('#', 1)[0].split('--', 1)[0] for line in read(path).splitlines())), '')
    hyprland = procs('Hyprland')
    live = environ_of(hyprland[0]).get('GBM_BACKEND', '') if hyprland else ''
    package = 'GBM_BACKEND' in read(PROFILE_D)
    return row('nvidia', '—', 'Variáveis da NVIDIA na sessão', '~/.config/uwsm/env', 'S2', antes='cachyos-hypr-noctalia',
               sub=bool(mine), noc=package and not mine, off=not only_nvidia, offtext='não é só NVIDIA: não precisa',
               erro=f'GBM_BACKEND em {mine}, mas o Hyprland rodando não tem (entre de novo na sessão)' if mine and hyprland and not live else '',
               falta='o Hyprland não tem GBM_BACKEND' if not live and hyprland else '', feito=f'GBM_BACKEND vem de {mine}',
               passo='entre de novo na sessão' if mine else 'python3 scripts/install.py --apply e entre de novo na sessão')
