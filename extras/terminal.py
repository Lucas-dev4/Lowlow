"""Módulo TERMINAL: kitty, cores, prompt, fastfetch, saudação e o Hyprland (animações, janelas, input)."""
# terminal.py — a lógica da tela TERMINAL (contrato em docs/modulos.md; comandos em cmd_terminal.py).
#
# O LW nunca edita os arquivos que o install.py gerencia. Ele escreve os próprios, em
# ~/.config/lw/terminal/, e cada arquivo gerenciado tem uma linha que os carrega se existirem:
#   kitty.conf     ← include no fim do ~/.config/kitty/kitty.conf (depois das cores do wallpaper)
#   terminal.fish  ← source no fim do config.fish (prompt, saudação e o fastfetch)
#   fastfetch.jsonc  (o terminal.fish passa com -c)
#   hyprland.lua   ← dofile no fim do rice-appearance.lua (a troca de perfil não apaga)
# As escolhas gravadas ficam em escolhas.json e os arquivos saem dele; só entram as chaves que a
# pessoa mudou. O que não foi mexido continua vindo do sistema.
#
# Fluxo: set aplica ao vivo (kitty @ e hyprctl eval) e anota em terminal-ao-vivo.json; save ("w")
# grava com backup; undo ("u") desfaz o ao vivo ou, sem nada ao vivo, devolve os arquivos do último w.
import functools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import time
import settings
from theme import theme

ROOT = Path(__file__).resolve().parents[1]
SCHEMES = ROOT/'extras'/'terminal-cores'
FONTS = ['JetBrainsMono Nerd Font Mono', 'Iosevka', 'Fira Code', 'Cascadia Code', 'Terminus']

# Prompts: (id, nome, peças). Cada peça é (texto, papel da cor); o papel vira a cor do esquema na
# prévia e o set_color no fish. "rice" é o prompt do config.fish: escolhido, o LW não escreve nada.
PROMPTS = [
    ('rice', 'rice (atual)', [('~/lowlow', 'A'), (' > ', 'A')]),
    ('minimal', 'minimal', [('❯ ', 'A')]),
    ('git', 'caminho + git', [('~/lowlow', 'D'), (' (main)', 'M'), (' ❯ ', 'A')]),
    ('duas', 'duas linhas', [('┌ ', 'D'), ('lucas@cachy', 'D'), (' ~/lowlow', 'B'), (' (main)', 'M'), ('\n', ''), ('└', 'D'), ('❯ ', 'A')]),
    ('ascii', 'ascii brackets', [('[ ', 'D'), ('~/lowlow', 'B'), (' ]', 'D'), (' $ ', 'A')]),
    ('tempo', 'com tempo/status', [('✓', 'G'), (' 0.4s', 'D'), (' lowlow', 'B'), (' › ', 'A')]),
]
# O fish de cada prompt; todos começam guardando o $status e chamando rice_theme_refresh.
PROMPT_FISH = {
    'minimal': "set_color $rice_prompt_color; printf '❯ '",
    'git': "set_color brblack; printf '%s' (prompt_pwd); set_color magenta; printf '%s' (fish_vcs_prompt); set_color $rice_prompt_color; printf ' ❯ '",
    'duas': "set_color brblack; printf '┌ %s@%s ' $USER (prompt_hostname); set_color blue; printf '%s' (prompt_pwd); set_color magenta; printf '%s\\n' (fish_vcs_prompt); set_color brblack; printf '└'; set_color $rice_prompt_color; printf '❯ '",
    'ascii': "set_color brblack; printf '[ '; set_color blue; printf '%s' (prompt_pwd); set_color brblack; printf ' ]'; set_color $rice_prompt_color; printf ' $ '",
    'tempo': "if test $last_status -eq 0; set_color green; printf '✓'; else; set_color $rice_error_color; printf '✗ %s' $last_status; end; set_color brblack; printf ' %.1fs' (math $CMD_DURATION / 1000); set_color blue; printf ' %s' (basename $PWD); set_color $rice_prompt_color; printf ' › '",
}

# Saudações prontas: (id, nome, nota, comandos que precisa, comando fish).
GREETS = [
    ('nada', 'nada', 'terminal limpo (atual)', [], ''),
    ('fastfetch', 'fastfetch', 'o resumo do sistema', ['fastfetch'], 'fastfetch'),
    ('pokemon', 'pokémon aleatório', 'pokemon-colorscripts', ['pokemon-colorscripts'], 'pokemon-colorscripts -r'),
    ('vaca', 'frase + vaca', 'fortune | cowsay', ['fortune', 'cowsay'], 'fortune -s | cowsay'),
    ('bonsai', 'bonsai', 'cbonsai', ['cbonsai'], 'cbonsai -p'),
    ('sorteio', 'sorteio', 'um diferente a cada terminal', [], ''),
]
# Tipos de modelo: (id, nome, ajuda).
KINDS = [
    ('cmd', 'comando', 'qualquer comando; roda antes do prompt'),
    ('img', 'imagem / gif', 'png, jpg, gif animado, webp; o kitty mostra com icat'),
    ('txt', 'texto / ascii', 'um arquivo de texto ou arte ASCII (cores ANSI valem)'),
    ('sh', 'script', 'teu script; roda com fish, bash ou python pela extensão'),
    ('dir', 'pasta (sorteia)', 'cada terminal sorteia uma imagem da pasta'),
]
KIND_NAMES = {k[0]: k[1] for k in KINDS}
EXTENSIONS = {'img': {'.png', '.jpg', '.jpeg', '.gif', '.webp'}, 'txt': {'.txt', '.ans', '.asc', ''},
              'sh': {'.sh', '.fish', '.py'}}
RUNNERS = {'.py': 'python3', '.sh': 'bash', '.fish': 'fish'}

# Curvas: (x1, y1, x2, y2). "rice" é a riceEase do rice-appearance.lua.
CURVES = {'rice': [0.16, 1, 0.3, 1], 'linear': [0, 0, 1, 1], 'snappy': [0.05, 0.9, 0.1, 1],
          'easeOutBack': [0.34, 1.56, 0.64, 1], 'slow': [0.65, 0, 0.35, 1]}

# Os controles de cada aba. kind: range (min, max, step), opts (lista) ou toggle.
# kitty: a chave do kitty.conf; live: o comando kitty @ que muda na hora (sem ele, só ao gravar).
# hypr: o caminho no hl.config ("general.gaps_in"); a aba ANIMAÇÕES escreve curve/animation.
CONTROLS = {
    'kitty': [
        {'key': 'kitty.font', 'name': 'fonte', 'kind': 'opts', 'kitty': 'font_family'},
        {'key': 'kitty.size', 'name': 'tamanho', 'kind': 'range', 'min': 8, 'max': 20, 'step': 0.5, 'kitty': 'font_size', 'live': 'set-font-size'},
        {'key': 'kitty.line', 'name': 'altura da linha', 'kind': 'range', 'min': 90, 'max': 140, 'step': 5, 'unit': '%', 'kitty': 'modify_font cell_height'},
        {'key': 'kitty.opacity', 'name': 'opacidade', 'kind': 'range', 'min': 0.5, 'max': 1, 'step': 0.01, 'kitty': 'background_opacity', 'live': 'set-background-opacity'},
        {'key': 'kitty.padding', 'name': 'margem', 'kind': 'range', 'min': 0, 'max': 30, 'step': 1, 'unit': 'px', 'kitty': 'window_padding_width', 'live': 'set-spacing'},
        {'key': 'kitty.cursor', 'name': 'cursor', 'kind': 'opts', 'opts': ['block', 'beam', 'underline'], 'kitty': 'cursor_shape'},
        {'key': 'kitty.blink', 'name': 'cursor piscando', 'kind': 'toggle', 'kitty': 'cursor_blink_interval'},
    ],
    'colors': [{'key': 'colors.scheme', 'name': 'esquema', 'kind': 'opts'}],
    'prompt': [{'key': 'prompt.style', 'name': 'prompt', 'kind': 'opts', 'opts': [p[0] for p in PROMPTS]}],
    'fastfetch': [
        {'key': 'fastfetch.logo', 'name': 'logo', 'kind': 'opts', 'opts': ['lw', 'cachyos', 'pequeno', 'nenhum']},
        {'key': 'fastfetch.modules', 'name': 'módulos', 'kind': 'opts', 'opts': ['mínimo', 'padrão', 'tudo']},
        {'key': 'fastfetch.color', 'name': 'cor do logo', 'kind': 'opts', 'opts': ['accent', 'branco']},
    ],
    'greet': [
        {'key': 'greet.mode', 'name': 'ao abrir o terminal', 'kind': 'opts'},
        {'key': 'greet.when', 'name': 'quando', 'kind': 'opts', 'opts': ['sempre', 'dia']},
    ],
    'anim': [
        {'key': 'anim.curve', 'name': 'curva', 'kind': 'opts', 'opts': list(CURVES)},
        {'key': 'anim.speed', 'name': 'duração', 'kind': 'range', 'min': 0.5, 'max': 8, 'step': 0.1, 'unit': ' ds'},
        {'key': 'anim.windows', 'name': 'janelas', 'kind': 'opts', 'opts': ['popin 98%', 'slide', 'fade']},
        {'key': 'anim.workspaces', 'name': 'workspaces', 'kind': 'opts', 'opts': ['slide', 'slidevert', 'fade']},
    ],
    'windows': [
        {'key': 'hypr.gaps_in', 'name': 'gaps_in', 'kind': 'range', 'min': 0, 'max': 20, 'step': 1, 'hypr': 'general.gaps_in'},
        {'key': 'hypr.gaps_out', 'name': 'gaps_out', 'kind': 'range', 'min': 0, 'max': 40, 'step': 1, 'hypr': 'general.gaps_out'},
        {'key': 'hypr.border_size', 'name': 'border_size', 'kind': 'range', 'min': 0, 'max': 5, 'step': 1, 'hypr': 'general.border_size'},
        {'key': 'hypr.rounding', 'name': 'rounding', 'kind': 'range', 'min': 0, 'max': 16, 'step': 1, 'hypr': 'decoration.rounding'},
        {'key': 'hypr.dim_inactive', 'name': 'dim_inactive', 'kind': 'toggle', 'hypr': 'decoration.dim_inactive'},
        {'key': 'hypr.follow_mouse', 'name': 'follow_mouse', 'kind': 'toggle', 'hypr': 'input.follow_mouse'},
    ],
    'input': [
        {'key': 'hypr.repeat_rate', 'name': 'repeat_rate', 'kind': 'range', 'min': 10, 'max': 60, 'step': 1, 'hypr': 'input.repeat_rate'},
        {'key': 'hypr.repeat_delay', 'name': 'repeat_delay', 'kind': 'range', 'min': 150, 'max': 600, 'step': 10, 'hypr': 'input.repeat_delay'},
        {'key': 'hypr.sensitivity', 'name': 'sensitivity', 'kind': 'range', 'min': -1, 'max': 1, 'step': 0.05, 'hypr': 'input.sensitivity'},
        {'key': 'hypr.natural_scroll', 'name': 'natural_scroll', 'kind': 'toggle', 'hypr': 'input.touchpad.natural_scroll'},
        {'key': 'hypr.kb_layout', 'name': 'kb_layout', 'kind': 'opts', 'opts': ['br', 'us'], 'hypr': 'input.kb_layout'},
    ],
}
TABS = [('kitty', 'KITTY'), ('colors', 'CORES'), ('prompt', 'PROMPT'), ('fastfetch', 'FASTFETCH'), ('greet', 'SAUDAÇÃO'),
        ('anim', 'ANIMAÇÕES'), ('windows', 'JANELAS'), ('input', 'INPUT')]
HYPR_TABS = {'anim', 'windows', 'input'}
# Padrões do Hyprland, para quando o hyprctl não responde (sem sessão, nos testes).
HYPR_DEFAULTS = {'hypr.gaps_in': 5, 'hypr.gaps_out': 20, 'hypr.border_size': 1, 'hypr.rounding': 0,
                 'hypr.dim_inactive': False, 'hypr.follow_mouse': True, 'hypr.repeat_rate': 25,
                 'hypr.repeat_delay': 600, 'hypr.sensitivity': 0, 'hypr.natural_scroll': False, 'hypr.kb_layout': 'us'}


# ---- caminhos

def config_dir():
    """~/.config/lw/terminal: os arquivos que o LW gera."""
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'lw'/'terminal'


def greet_dir():
    """~/.config/lw/greet: os arquivos dos modelos e a lista deles."""
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'lw'/'greet'


def state_dir():
    """~/.local/state/rice-minimal/lw: o ao vivo, o último w e os backups."""
    return Path(os.environ.get('XDG_STATE_HOME', settings.home()/'.local/state'))/'rice-minimal'/'lw'


def generated():
    """Os quatro arquivos que o w escreve, mais as escolhas."""
    base = config_dir()
    return {'kitty': base/'kitty.conf', 'fish': base/'terminal.fish', 'fastfetch': base/'fastfetch.jsonc',
            'hypr': base/'hyprland.lua', 'choices': base/'escolhas.json'}


def read_json(path, default):
    """JSON de um arquivo do LW; ausente ou quebrado = o padrão."""
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def write_json(path, value):
    """Grava um JSON do LW (temp + rename)."""
    settings.write(path, json.dumps(value, indent=2, ensure_ascii=False)+'\n')


# ---- o que existe na máquina

def which(name):
    """O programa está no PATH (ou em ~/.local/bin)?"""
    return bool(shutil.which(name, path=os.environ.get('PATH', '')+':'+str(settings.home()/'.local/bin')))


def fonts():
    """As fontes da lista que o fontconfig conhece, com a atual sempre junto."""
    try:
        out = subprocess.run(['fc-list', ':', 'family'], capture_output=True, text=True, timeout=8).stdout
    except (OSError, subprocess.SubprocessError):
        out = ''
    known = {name.strip() for line in out.splitlines() for name in line.split(',')}
    return [f for f in FONTS if f in known]


def schemes():
    """{nome: arquivo} dos esquemas de cores; "wallpaper" são as cores do tema atual."""
    return {'wallpaper': theme.STATE/'current'/'kitty.conf',
            **{p.stem: p for p in sorted(SCHEMES.glob('*.conf'))}}


def scheme_colors(path):
    """background, foreground e color0..15 de um .conf do kitty (os que faltam ficam cinza)."""
    found = {}
    try:
        for line in Path(path).read_text().splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].startswith('#'):
                found[parts[0]] = parts[1]
    except OSError:
        pass
    return {'background': found.get('background', '#111111'), 'foreground': found.get('foreground', '#ddddcc'),
            'colors': [found.get(f'color{i}', '#808080') for i in range(16)]}


# ---- valores

def kitty_base():
    """{chave do kitty.conf: valor} do kitty.conf instalado (ou do repositório)."""
    found = {}
    for path in (settings.home()/'.config/kitty/kitty.conf', ROOT/'config/kitty/kitty.conf'):
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith('#'):
                    key, _, value = line.partition(' ')
                    if key == 'modify_font':
                        key, _, value = ('modify_font '+value).rpartition(' ')
                    found.setdefault(key, value.strip())
            break
    return found


def number(text, default):
    """Um número de um texto da config (110% → 110)."""
    try:
        value = float(str(text).rstrip('%'))
    except ValueError:
        return default
    return int(value) if value == int(value) else value


@functools.lru_cache(maxsize=None)
def hypr_option(path):
    """O valor ao vivo de uma opção do Hyprland (hyprctl getoption), ou None. Lido uma vez por comando."""
    try:
        out = subprocess.run(['hyprctl', '-j', 'getoption', path.replace('.', ':')], capture_output=True, text=True, timeout=2).stdout
        data = json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    # O 0.57 (config em Lua) responde bool para true/false e css ("3 3 3 3") para os gaps: o LW usa um número.
    for kind in ('int', 'float', 'bool', 'str'):
        if kind in data:
            return data[kind]
    if isinstance(data.get('css'), str) and data['css'].split():
        return data['css'].split()[0]
    return None


def profile():
    """O perfil do rice (minimal ou refined)."""
    try:
        return (theme.STATE/'profile').read_text().strip() or 'minimal'
    except OSError:
        return 'minimal'


def current():
    """O valor de cada chave como o sistema está, sem nada do LW (o que o w não mexeu)."""
    k = kitty_base()
    values = {
        'kitty.font': k.get('font_family', FONTS[0]), 'kitty.size': number(k.get('font_size'), 11),
        'kitty.line': number(k.get('modify_font cell_height'), 100), 'kitty.opacity': number(k.get('background_opacity'), 1),
        'kitty.padding': number(k.get('window_padding_width'), 0), 'kitty.cursor': k.get('cursor_shape', 'block'),
        'kitty.blink': number(k.get('cursor_blink_interval'), -1) != 0,
        'colors.scheme': 'wallpaper', 'prompt.style': 'rice',
        'fastfetch.logo': 'lw', 'fastfetch.modules': 'padrão', 'fastfetch.color': 'accent',
        'greet.mode': 'nada', 'greet.when': 'sempre',
        'anim.curve': 'rice', 'anim.speed': 1.5, 'anim.windows': 'popin 98%', 'anim.workspaces': 'slide',
    }
    for control in CONTROLS['windows']+CONTROLS['input']:
        live = hypr_option(control['hypr'])
        default = HYPR_DEFAULTS[control['key']]
        if live is None:
            values[control['key']] = default
        elif control['kind'] == 'toggle':
            values[control['key']] = bool(live)
        elif control['kind'] == 'range':
            values[control['key']] = number(live, default)
        else:
            values[control['key']] = str(live).strip() or default
    return values


def choices():
    """As escolhas gravadas com w."""
    return read_json(generated()['choices'], {})


def live():
    """{'values': o que está ao vivo sem gravar, 'before': o valor de antes de cada um}."""
    data = read_json(state_dir()/'terminal-ao-vivo.json', {})
    return {'values': data.get('values', {}), 'before': data.get('before', {})}


def effective(base=None):
    """O valor que vale agora: ao vivo, senão gravado, senão o do sistema."""
    return {**(base or current()), **choices(), **live()['values']}


# ---- saudação

def models():
    """Os modelos que a pessoa pôs (lw greet add)."""
    return [m for m in read_json(greet_dir()/'modelos.json', []) if isinstance(m, dict) and m.get('id')]


def greet_options():
    """As saudações que dá para escolher: as prontas cujo programa existe, e os modelos."""
    found = [{'id': g[0], 'name': g[1], 'note': g[2], 'model': False} for g in GREETS if all(which(c) for c in g[3])]
    for m in models():
        needs = ['kitten'] if m['kind'] in ('img', 'dir') else []
        if all(which(c) for c in needs):
            found.append({'id': 'modelo:'+m['id'], 'name': m['name'], 'note': KIND_NAMES[m['kind']], 'model': True})
    return found


def fish_quote(text):
    """Texto entre aspas simples do fish."""
    return "'"+text.replace('\\', '\\\\').replace("'", "\\'")+"'"


def model_command(m):
    """O comando fish de um modelo."""
    if m['kind'] == 'cmd':
        return m['value']
    if m['kind'] == 'dir':
        return 'kitten icat --align left (random choice '+fish_quote(m['value'])+'/*)'
    path = fish_quote(str(greet_dir()/m['file']))
    if m['kind'] == 'img':
        return 'kitten icat --align left '+path
    if m['kind'] == 'txt':
        return 'cat '+path
    return RUNNERS.get(Path(m['file']).suffix, 'fish')+' '+path


def greet_command(mode):
    """O comando fish da saudação escolhida ('' = nada)."""
    if mode.startswith('modelo:'):
        found = next((m for m in models() if 'modelo:'+m['id'] == mode), None)
        return model_command(found) if found else ''
    if mode == 'sorteio':
        pool = [greet_command(o['id']) for o in greet_options() if o['id'] not in ('nada', 'sorteio')]
        pool = [c for c in pool if c]
        if not pool:
            return ''
        cases = ''.join(f'\n        case {i}\n            {c}' for i, c in enumerate(pool, 1))
        return f'switch (random 1 {len(pool)}){cases}\n    end'
    return next((g[4] for g in GREETS if g[0] == mode), '')


def safe_name(name):
    """Nome de arquivo sem espaço nem barra."""
    return re.sub(r'[^\w.\-]+', '_', name).strip('._') or 'modelo'


def add_model(kind, name, value):
    """Põe um modelo (lw greet add): comando, pasta, ou um arquivo que o LW copia para ~/.config/lw/greet/."""
    if kind not in KIND_NAMES:
        raise ValueError('tipo desconhecido: '+kind+' (existem: '+', '.join(k[0] for k in KINDS)+')')
    value = value.strip()
    if not value:
        raise ValueError('escreva o '+('caminho da pasta' if kind == 'dir' else 'comando' if kind == 'cmd' else 'arquivo'))
    if '\n' in value:
        raise ValueError('uma linha só')
    entry = {'kind': kind, 'name': name.strip() or KIND_NAMES[kind]}
    if kind == 'cmd':
        entry['value'] = value
    else:
        source = Path(settings.expand(value))
        if kind == 'dir':
            if not source.is_dir():
                raise FileNotFoundError('pasta não existe: '+value)
            entry['value'] = str(source)
        else:
            if not source.is_file():
                raise FileNotFoundError('arquivo não existe: '+value)
            if source.suffix.lower() not in EXTENSIONS[kind]:
                raise ValueError(f'{KIND_NAMES[kind]} não aceita {source.suffix or "arquivo sem extensão"}')
            folder = greet_dir()
            folder.mkdir(parents=True, exist_ok=True)
            target, n = folder/safe_name(source.name), 1
            while target.exists():
                target, n = folder/f'{safe_name(source.stem)}-{n}{source.suffix}', n+1
            shutil.copy2(source, target)
            entry['file'] = target.name
    found = models()
    entry['id'] = str(max([int(m['id']) for m in found if str(m['id']).isdigit()]+[0])+1)
    write_json(greet_dir()/'modelos.json', found+[entry])
    return {'model': entry, 'models': models(), 'options': greet_options()}


def remove_model(ident):
    """Tira um modelo (e a cópia do arquivo dele). O que está em uso não sai."""
    found = models()
    entry = next((m for m in found if m['id'] == ident), None)
    if not entry:
        raise FileNotFoundError('modelo não existe: '+ident)
    if 'modelo:'+ident in (choices().get('greet.mode'), live()['values'].get('greet.mode')):
        raise ValueError(f'"{entry["name"]}" é a saudação escolhida; troque antes de tirar')
    write_json(greet_dir()/'modelos.json', [m for m in found if m['id'] != ident])
    if entry.get('file'):
        (greet_dir()/entry['file']).unlink(missing_ok=True)
    return {'removed': entry, 'models': models(), 'options': greet_options()}


# ---- validar e aplicar

def control(key):
    """O controle de uma chave."""
    for tab, items in CONTROLS.items():
        for item in items:
            if item['key'] == key:
                return tab, item
    raise ValueError('chave desconhecida: '+key)


def options(item, values):
    """As opções de um controle opts (algumas dependem da máquina)."""
    key = item['key']
    if key == 'kitty.font':
        found = fonts()
        return found if values[key] in found else [values[key]]+found
    if key == 'colors.scheme':
        return list(schemes())
    if key == 'greet.mode':
        return [o['id'] for o in greet_options()]
    if key == 'hypr.kb_layout' and values[key] not in item['opts']:
        return [values[key]]+item['opts']
    return item['opts']


def parse(item, text, values):
    """O valor de um texto, conferido contra o controle."""
    if item['kind'] == 'toggle':
        if str(text).lower() not in ('true', 'false', '1', '0', 'on', 'off'):
            raise ValueError(item['name']+': use on ou off')
        return str(text).lower() in ('true', '1', 'on')
    if item['kind'] == 'range':
        try:
            value = float(text)
        except ValueError:
            raise ValueError(item['name']+': não é um número: '+str(text)) from None
        if not item['min'] <= value <= item['max']:
            raise ValueError(f"{item['name']}: fora de {item['min']}…{item['max']}")
        value = round(round((value-item['min'])/item['step'])*item['step']+item['min'], 4)
        return int(value) if value == int(value) else value
    allowed = options(item, values)
    if text not in allowed:
        raise ValueError(f"{item['name']}: {text} não está na lista ({', '.join(allowed)})")
    return text


def kitty_sockets():
    """Os kitty abertos com controle remoto (listen_on do kitty.conf)."""
    run = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))
    return sorted(str(p) for p in run.glob('lw-kitty-*'))


def kitty_live(command):
    """Roda um kitty @ em cada kitty aberto; devolve os avisos."""
    sockets = kitty_sockets()
    if not sockets:
        return ['nenhum kitty com controle remoto aberto: a mudança vale ao gravar (w), ou num kitty aberto depois do install']
    warnings = []
    for socket in sockets:
        try:
            done = subprocess.run(['kitty', '@', '--to', 'unix:'+socket, *command], capture_output=True, text=True, timeout=5)
            if done.returncode:
                warnings.append('kitty @: '+(done.stderr.strip() or 'falhou'))
        except (OSError, subprocess.SubprocessError) as exc:
            warnings.append('kitty @: '+str(exc))
    return warnings


def kitty_command(key, values):
    """O kitty @ que aplica a chave ao vivo (None: só ao gravar)."""
    if key == 'kitty.size':
        return ['set-font-size', '--all', str(values[key])]
    if key == 'kitty.opacity':
        return ['set-background-opacity', '--all', str(values[key])]
    if key == 'kitty.padding':
        return ['set-spacing', '--all', f'padding={values[key]}']
    if key == 'colors.scheme':
        return ['set-colors', '--all', str(schemes()[values[key]])]
    return None


def lua_value(value):
    """Um valor em Lua."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return repr(value)
    return json.dumps(value, ensure_ascii=False)


def hypr_lua(keys, values):
    """O Lua do Hyprland para estas chaves (o mesmo do arquivo e do ao vivo)."""
    tree, lines = {}, []
    for key in keys:
        item = control(key)[1]
        if 'hypr' not in item:
            continue
        value = values[key]
        if key == 'hypr.follow_mouse':
            value = 1 if value else 0
        node, *path = item['hypr'].split('.')
        here = tree.setdefault(node, {})
        for part in path[:-1]:
            here = here.setdefault(part, {})
        here[path[-1]] = value
    def table(node):
        return '{ '+', '.join(f'{k} = {table(v) if isinstance(v, dict) else lua_value(v)}' for k, v in node.items())+' }'
    if tree:
        lines.append('hl.config('+table(tree)+')')
    if any(k.startswith('anim.') for k in keys):
        x1, y1, x2, y2 = CURVES[values['anim.curve']]
        speed = lua_value(values['anim.speed'])
        lines.append(f'hl.curve("lwCurve", {{ type = "bezier", points = {{ {{{x1}, {y1}}}, {{{x2}, {y2}}} }} }})')
        lines.append(f'hl.animation({{ leaf = "windows", enabled = true, speed = {speed}, bezier = "lwCurve", style = {lua_value(values["anim.windows"])} }})')
        lines.append(f'hl.animation({{ leaf = "workspaces", enabled = true, speed = {speed}, bezier = "lwCurve", style = {lua_value(values["anim.workspaces"])} }})')
    return '\n'.join(lines)


def hypr_live(lua):
    """Manda o Lua para o Hyprland aberto; devolve os avisos."""
    try:
        done = subprocess.run(['hyprctl', 'eval', lua], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        return ['hyprctl: '+str(exc)]
    out = (done.stdout+done.stderr).strip()
    return [] if done.returncode == 0 and out in ('', 'ok') else ['hyprctl: '+(out or 'falhou')]


def apply(keys, values):
    """Aplica estas chaves ao vivo; devolve os avisos."""
    warnings = []
    for key in keys:
        command = kitty_command(key, values)
        if command:
            warnings += kitty_live(command)
    lua = hypr_lua(keys, values)
    if lua:
        warnings += hypr_live(lua)
    return list(dict.fromkeys(warnings))


def set_value(key, text):
    """lw term set CHAVE VALOR: valida, aplica ao vivo e anota (gravar é o w)."""
    base = current()
    values = effective(base)
    item = control(key)[1]
    value = parse(item, text, values)
    pending = live()
    pending['before'].setdefault(key, values[key])
    if value == pending['before'][key]:
        pending['values'].pop(key, None)
        pending['before'].pop(key, None)
    else:
        pending['values'][key] = value
    values[key] = value
    write_json(state_dir()/'terminal-ao-vivo.json', pending)
    warnings = apply([key], values)
    if key.startswith('anim.') and profile() != 'refined':
        warnings.append('no perfil minimal as animações ficam desligadas; a curva vale no refined')
    if key in CURSOR:
        warnings.append(CURSOR_NOTE)
    return state(base), warnings


# ---- gravar e desfazer

# O cursor só muda no kitty aberto depois do w: a variável da shell integration é lida quando o shell abre.
CURSOR = {'kitty.cursor', 'kitty.blink'}
CURSOR_NOTE = 'cursor: vale só no kitty aberto depois de gravar (w); o já aberto segue com o cursor da shell integration'


def kitty_text(saved):
    """O kitty.conf do LW."""
    lines = ['# kitty.conf — gerado pelo LW (TERMINAL); o w reescreve. Para voltar ao do rice, apague este arquivo.']
    for item in CONTROLS['kitty']:
        if item['key'] in saved:
            value = saved[item['key']]
            if item['key'] == 'kitty.blink':
                value = -1 if value else 0
            elif item['key'] == 'kitty.line':
                value = f'{value}%'
            lines.append(f"{item['kitty']} {value}")
    if CURSOR & set(saved):
        # A shell integration do kitty põe o cursor em barra no prompt do fish e, no reload, o kitty
        # só troca o cursor_shape se o programa não mexeu nele: sem no-cursor a escolha não aparece.
        base = kitty_base().get('shell_integration', 'enabled').split()
        if 'no-cursor' not in base and 'disabled' not in base:
            lines.append('shell_integration '+' '.join(base+['no-cursor']))
    if saved.get('colors.scheme', 'wallpaper') != 'wallpaper':
        lines.append(f"# cores: {saved['colors.scheme']}")
        lines += [line for line in schemes()[saved['colors.scheme']].read_text().splitlines() if line and not line.startswith('#')]
    return '\n'.join(lines)+'\n'


def fastfetch_text(saved):
    """O fastfetch.jsonc do LW, a partir do config.jsonc do rice."""
    text = (ROOT/'config/fastfetch/config.jsonc').read_text()
    data = json.loads('\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('//')))
    logo = saved.get('fastfetch.logo', 'lw')
    if logo == 'cachyos':
        data['logo'] = {'type': 'builtin', 'source': 'cachyos', 'padding': data['logo']['padding']}
    elif logo == 'pequeno':
        data['logo'] = {'type': 'builtin', 'source': 'cachyos_small', 'padding': data['logo']['padding']}
    elif logo == 'nenhum':
        data['logo'] = {'type': 'none'}
    if saved.get('fastfetch.color') == 'branco' and logo != 'nenhum':
        data['logo']['color'] = {'1': 'white', '2': 'white'}
        data['display']['color'] = {'keys': 'white', 'title': 'white'}
    size = saved.get('fastfetch.modules', 'padrão')
    if size == 'mínimo':
        data['modules'] = [m for m in data['modules'] if isinstance(m, dict) and m['type'] in ('title', 'os', 'wm', 'shell')]
    elif size == 'tudo':
        data['modules'] += [{'type': 'display', 'key': '[ TELA   ]'}, {'type': 'localip', 'key': '[ IP     ]'},
                            {'type': 'battery', 'key': '[ BAT    ]'}, 'break', 'colors']
    return '// fastfetch.jsonc — gerado pelo LW (TERMINAL); o w reescreve.\n'+json.dumps(data, indent=2, ensure_ascii=False)+'\n'


def fish_text(saved):
    """O terminal.fish do LW: prompt, saudação e o fastfetch com a config do LW."""
    lines = ['# terminal.fish — gerado pelo LW (TERMINAL); o w reescreve. O config.fish carrega no fim.']
    if any(k.startswith('fastfetch.') for k in saved):
        path = fish_quote(str(generated()['fastfetch']))
        accent = saved.get('fastfetch.color', 'accent') == 'accent'
        lines += ['function fastfetch --wraps fastfetch --description "fastfetch com a config do LW"',
                  '    if set -q rice_accent_sgr' if accent else '    if false',
                  f'        command fastfetch -c {path} --logo-color-1 $rice_accent_sgr --color-keys $rice_accent_sgr --color-title $rice_accent_sgr $argv',
                  '    else', f'        command fastfetch -c {path} $argv', '    end', 'end']
    style = saved.get('prompt.style', 'rice')
    if style != 'rice':
        lines += ['function fish_prompt', '    set -l last_status $status', '    rice_theme_refresh',
                  '    '+PROMPT_FISH[style], '    set_color normal', 'end']
    if 'greet.mode' in saved or 'greet.when' in saved:
        command = greet_command(saved.get('greet.mode', 'nada'))
        lines.append('function fish_greeting')
        if command and saved.get('greet.when') == 'dia':
            lines += ['    # só no primeiro terminal do dia', '    set -l day (date +%F)', '    set -l mark ~/.cache/lw/greet-dia',
                      '    test -f $mark; and test (cat $mark) = $day; and return',
                      '    mkdir -p ~/.cache/lw; and echo $day > $mark']
        if command:
            lines.append('    '+command)
        lines.append('end')
    return '\n'.join(lines)+'\n'


def hypr_text(saved):
    """O hyprland.lua do LW."""
    keys = [k for k in saved if k.startswith(('hypr.', 'anim.'))]
    return '-- hyprland.lua — gerado pelo LW (TERMINAL); o w reescreve. O rice-appearance.lua carrega no fim.\n'+hypr_lua(keys, {**current(), **saved})+'\n'


def save():
    """lw term save (w): grava o ao vivo junto do que já estava, com backup de cada arquivo."""
    pending = live()
    if not pending['values']:
        return state(), ['nada ao vivo para gravar']
    # Não compara com o valor do sistema: o do Hyprland é lido ao vivo e já é o novo.
    saved = {**choices(), **pending['values']}
    base = current()
    files = generated()
    texts = {files['kitty']: kitty_text(saved), files['fish']: fish_text(saved), files['fastfetch']: fastfetch_text(saved),
             files['hypr']: hypr_text(saved), files['choices']: json.dumps(saved, indent=2, ensure_ascii=False)+'\n'}
    stamp = time.strftime('%Y%m%d-%H%M%S')+f'.{time.time_ns() % 1000000000:09d}'
    folder = state_dir()/'backups'/'terminal'/stamp
    # O valor de antes de cada chave: o u deste w volta a ele ao vivo.
    record = {'stamp': stamp, 'files': {}, 'before': pending['before']}
    for path, text in texts.items():
        if path.exists():
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, folder/path.name)
        record['files'][str(path)] = path.exists()
    for path, text in texts.items():
        settings.write(path, text)
    write_json(state_dir()/'terminal-ultimo-w.json', record)
    (state_dir()/'terminal-ao-vivo.json').unlink(missing_ok=True)
    warnings = reload(list(pending['values']))
    if CURSOR & set(pending['values']):
        warnings.append(CURSOR_NOTE)
    return state(base), warnings


def reload(keys):
    """Depois de gravar: o kitty relê a config (SIGUSR1) e o Hyprland roda o arquivo do LW."""
    warnings = []
    if any(k.startswith(('kitty.', 'colors.')) for k in keys):
        subprocess.run(['pkill', '-USR1', '-x', 'kitty'], capture_output=True)
    if any(k.startswith(('hypr.', 'anim.')) for k in keys):
        warnings += hypr_live('dofile('+json.dumps(str(generated()['hypr']))+')')
    return warnings


def undo():
    """lw term undo (u): volta o ao vivo; sem nada ao vivo, devolve os arquivos do último w."""
    pending = live()
    if pending['values']:
        base = current()
        values = {**effective(base), **pending['before']}
        (state_dir()/'terminal-ao-vivo.json').unlink(missing_ok=True)
        return dict(state(base), undone='ao vivo'), apply(list(pending['before']), values)
    record = read_json(state_dir()/'terminal-ultimo-w.json', {})
    if not record.get('stamp'):
        return dict(state(), undone=''), ['nada para desfazer']
    before = choices()
    folder = state_dir()/'backups'/'terminal'/record['stamp']
    for name, existed in record['files'].items():
        path = Path(name)
        if existed:
            settings.write(path, (folder/path.name).read_text())
        else:
            path.unlink(missing_ok=True)
    (state_dir()/'terminal-ultimo-w.json').unlink()
    keys = sorted(set(before) | set(choices()))
    warnings = reload(keys)
    # O que o arquivo restaurado não tem mais continuaria ao vivo: volta ao valor de antes do w.
    back = record.get('before', {})
    values = {**effective(), **back, **choices()}
    warnings += apply([k for k in back if k not in choices()], values)
    return dict(state(), undone='último w'), list(dict.fromkeys(warnings))


# ---- estado e prévia

def roles(colors, scheme):
    """Papel → cor da prévia (A destaque, D apagado, B azul, M magenta, G verde, R vermelho, Y amarelo)."""
    c = colors['colors']
    accent = c[3] if scheme != 'wallpaper' else (theme_accent() or c[3])
    return {'A': accent, 'D': c[8], 'B': c[4], 'M': c[5], 'G': c[2], 'R': c[1], 'Y': c[3], '': colors['foreground'], 'F': colors['foreground']}


def theme_accent():
    """A cor de destaque do tema atual (a do prompt do rice)."""
    try:
        text = (theme.STATE/'current'/'colors.fish').read_text()
    except OSError:
        return ''
    found = re.search(r'rice_prompt_color\s+([0-9a-fA-F]{6})', text)
    return '#'+found.group(1) if found else ''


def lines_of(pieces, role):
    """Peças (texto, papel) → linhas de [texto, cor]."""
    out = [[]]
    for text, kind in pieces:
        parts = text.split('\n')
        for i, part in enumerate(parts):
            if i:
                out.append([])
            if part:
                out[-1].append([part, role[kind]])
    return out


FETCH_INFO = [('os', 'CachyOS x86_64'), ('wm', 'Hyprland'), ('shell', 'fish'), ('term', 'kitty'), ('cpu', '—'),
              ('ram', '5.1 / 16 GB'), ('disk', '38%'), ('pkgs', '1204'), ('up', '4h 12m')]
FETCH_LOGOS = {'lw': [' _    __        __', '| |   \\ \\      / /', '| |    \\ \\ /\\ / /', '| |___  \\ V  V /', '|_____|  \\_/\\_/'],
               'cachyos': ['   /\\     cachy', '  /  \\      os', ' /____\\'], 'pequeno': [' ▲ cachyos'], 'nenhum': []}
BONSAI = ['      &&& &&  &', '    && &&&& &&&&', '   &&&& && &&& &&', '     &&&\\|/&&', '        ||', '    :_______:', '     (     )']


def preview_greet(values, role):
    """A prévia da saudação (o pedaço de cima do terminal)."""
    mode = values['greet.mode']
    if mode == 'fastfetch':
        logo = FETCH_LOGOS[values['fastfetch.logo']]
        count = {'mínimo': 3, 'padrão': 7, 'tudo': 9}[values['fastfetch.modules']]
        tint = 'A' if values['fastfetch.color'] == 'accent' else 'F'
        pieces = []
        for i in range(max(len(logo), count)):
            pieces.append(((logo[i] if i < len(logo) else '').ljust(20 if logo else 0), tint))
            if i < count:
                pieces += [(f'[ {FETCH_INFO[i][0].upper():6} ]', tint), (' '+FETCH_INFO[i][1], 'D')]
            pieces.append(('\n', ''))
        return lines_of(pieces, role), ''
    if mode == 'pokemon':
        return lines_of([('┌──────────────────┐\n│  sprite colorido │\n│  aparece aqui    │\n└──────────────────┘\n', 'D'), ('pikachu', 'A')], role), ''
    if mode == 'vaca':
        text = 'O backup que você não testou não existe.'
        return lines_of([(' '+'_'*(len(text)+2)+'\n< '+text+' >\n '+'-'*(len(text)+2)+'\n', 'Y'),
                         ('        \\   ^__^\n         \\  (oo)\\_______\n            (__)\\       )\\/\\\n                ||----w |\n                ||     ||', 'D')], role), ''
    if mode == 'bonsai':
        return lines_of([('\n'.join(BONSAI[:4])+'\n', 'G'), ('\n'.join(BONSAI[4:]), 'Y')], role), ''
    if mode == 'sorteio':
        return lines_of([('▶ cada terminal novo sorteia uma das saudações da lista', 'D')], role), ''
    if mode.startswith('modelo:'):
        m = next((m for m in models() if 'modelo:'+m['id'] == mode), None)
        if not m:
            return [], ''
        if m['kind'] == 'img':
            return lines_of([(m['file'], 'D')], role), str(greet_dir()/m['file'])
        if m['kind'] == 'txt':
            try:
                text = (greet_dir()/m['file']).read_text(errors='replace')
            except OSError:
                text = ''
            text = re.sub(r'\x1b\[[0-9;]*m', '', text)
            return lines_of([('\n'.join(text.splitlines()[:14]), 'F')], role), ''
        shown = m['value'] if m['kind'] in ('cmd', 'dir') else m['file']
        note = 'sorteia uma imagem de '+shown if m['kind'] == 'dir' else '(a saída aparece aqui no terminal de verdade)'
        return lines_of([('$ ', 'A'), (shown+'\n', 'F'), (note, 'D')], role), ''
    return [], ''


def preview(values):
    """O terminal de mentira da prévia: cores, fonte, prompt e saudação, já resolvidos."""
    colors = scheme_colors(schemes()[values['colors.scheme']])
    role = roles(colors, values['colors.scheme'])
    prompt = lines_of(next(p[2] for p in PROMPTS if p[0] == values['prompt.style']), role)
    greet, image = preview_greet(values, role)
    c = colors['colors']
    body = []
    def command(text):
        lines = [list(line) for line in prompt]
        lines[-1].append([text, colors['foreground']])
        body.extend(lines)
    command('ls')
    body.append([['config/', c[4]], ['  extras/', c[4]], ['  gui/', c[4]], ['  modules/', c[4]], ['  README.md', colors['foreground']], ['  instalar.sh*', c[2]]])
    command('git log --oneline -2')
    body.append([['a1c9e2f', c[3]], [' lw: módulo TERMINAL', colors['foreground']]])
    body.append([['7f02b1d', c[3]], [' docs: plano da noite', colors['foreground']]])
    command('')
    return {'background': colors['background'], 'foreground': colors['foreground'], 'colors': c, 'accent': role['A'],
            'opacity': values['kitty.opacity'], 'padding': values['kitty.padding'], 'font': values['kitty.font'],
            'size': values['kitty.size'], 'line': values['kitty.line'], 'cursor': values['kitty.cursor'],
            'blink': values['kitty.blink'], 'greet': greet, 'image': image, 'body': body,
            'curve': CURVES[values['anim.curve']]}


def commands(values, keys):
    """Os comandos que as mudanças ao vivo rodam (o rodapé da prévia)."""
    out = []
    for key in keys:
        command = kitty_command(key, values)
        if command:
            out.append('kitty @ '+' '.join(shlex.quote(c) for c in command))
    terminal = [k for k in keys if k.startswith(('kitty.', 'colors.')) and not kitty_command(k, values) and k not in CURSOR]
    if terminal:
        out.append('# '+', '.join(control(k)[1]['name'] for k in terminal)+': só ao gravar (w), o kitty relê a config')
    cursor = [k for k in keys if k in CURSOR]
    if cursor:
        out.append('# '+', '.join(control(k)[1]['name'] for k in cursor)+': só no kitty aberto depois do w (shell_integration no-cursor)')
    lua = hypr_lua(keys, values)
    if lua:
        out += ['hyprctl eval '+shlex.quote(line) for line in lua.splitlines()]
    fish = [k for k in keys if k.startswith(('prompt.', 'greet.', 'fastfetch.'))]
    if fish:
        out.append('# '+', '.join(sorted({control(k)[1]['name'] for k in fish}))+': vale no próximo terminal depois do w')
    return out


def state(base=None):
    """lw term state: as abas, os controles com valor e opções, o ao vivo, a prévia e os comandos."""
    base = base or current()
    values = effective(base)
    pending = live()
    tabs = []
    for tab, label in TABS:
        items = []
        for item in CONTROLS[tab]:
            entry = {k: v for k, v in item.items() if k in ('key', 'name', 'kind', 'min', 'max', 'step', 'unit')}
            entry['value'] = values[item['key']]
            entry['changed'] = item['key'] in pending['values']
            if item['kind'] == 'opts':
                entry['opts'] = options(item, values)
            items.append(entry)
        tabs.append({'id': tab, 'name': label, 'hyprland': tab in HYPR_TABS, 'controls': items})
    names = {p[0]: p[1] for p in PROMPTS}
    return {'tabs': tabs, 'live': sorted(pending['values']), 'saved': sorted(choices()), 'profile': profile(),
            'kitty_remote': len(kitty_sockets()), 'prompts': names,
            'greets': greet_options(), 'kinds': [{'id': k[0], 'name': k[1], 'help': k[2]} for k in KINDS],
            'models': models(), 'schemes': {name: scheme_colors(path)['colors'][:8] for name, path in schemes().items()},
            'preview': preview(values), 'commands': commands(values, sorted(pending['values'])),
            'undo': 'ao vivo' if pending['values'] else 'último w' if (state_dir()/'terminal-ultimo-w.json').exists() else ''}
