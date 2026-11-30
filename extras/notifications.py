"""Quem mostra as notificações (o LW ou o Noctalia), o "não perturbe" e o histórico."""
# notifications.py — a lógica dos avisos (comandos "lw notifications …" em cmd_system.py).
#
# Duas escolhas, em [system] notifications do config.toml (o lw setup troca):
# - "noctalia": o Noctalia recebe e desenha tudo, com a config de config/noctalia/rice-notifications.toml;
# - "lw": o Noctalia larga o org.freedesktop.Notifications (enable_daemon = false, em
#   ~/.config/noctalia/rice-avisos.toml, gerado aqui) e o gui/notifications.qml, um Quickshell que
#   fica rodando, recebe tudo e desenha no estilo do LW.
#
# No modo LW a tela só desenha: para cada notificação ela chama "lw notifications receive", que decide
# se mostra (apps silenciados, "não perturbe"), limpa o markup do corpo (fica só <b> e <i>) e grava o
# histórico: as últimas HISTORY_MAX em ~/.local/share/lw/notifications.jsonl (temp + rename).
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import settings

ROOT = Path(__file__).resolve().parents[1]
DAEMON = ROOT/'gui'/'notifications.qml'
CHOICES = {'lw': 'LW', 'noctalia': 'Noctalia'}
HISTORY_MAX = 50
URGENCY = ('low', 'normal', 'critical')
MARKS = ('✓', '✗')          # o lw-notify.fish começa o título com eles: viram a marca colorida


def data_dir():
    return Path(os.environ.get('XDG_DATA_HOME', settings.home()/'.local'/'share'))/'lw'


def history_path():
    return data_dir()/'notifications.jsonl'


def dnd_path():
    return data_dir()/'notifications-dnd'


def noctalia_file():
    """O .toml gerado que diz ao Noctalia se ele é o servidor de notificações."""
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'noctalia'/'rice-avisos.toml'


def run(*args, timeout=5):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


# ---- quem mostra ----------------------------------------------------------------------------------

def chosen():
    return settings.get('system', 'notifications')


def daemon_pids():
    """PIDs do gui/notifications.qml rodando (pela lista do Quickshell)."""
    out = run('qs', 'list', '--all', timeout=3)
    pids, pid = [], None
    for line in (out.stdout if out else '').splitlines():
        line = line.strip()
        if line.startswith('Process ID:'):
            pid = int(line.split(':', 1)[1])
        elif line.startswith('Config path:') and pid and line.split(':', 1)[1].strip() == str(DAEMON):
            pids.append(pid)
    return pids


def noctalia_text(enabled):
    return ('# lw: quem mostra as notificações (lw setup / lw notifications set). Gerado; não edite.\n'
            f'[notification]\nenable_daemon = {"true" if enabled else "false"}\n')


def apply():
    """Deixa a sessão como a escolha manda: quem segura o servidor de notificações e o daemon do LW.
    Idempotente: sem mudança, não toca em nada (o scripts/session.py chama de tempos em tempos)."""
    choice = chosen()
    if choice not in CHOICES:
        raise ValueError(f'notifications: valor desconhecido na config: {choice} (opções: {", ".join(CHOICES)})')
    lw = choice == 'lw'
    changed = []
    if not lw:
        for pid in daemon_pids():
            try:
                os.kill(pid, signal.SIGTERM)
                changed.append('daemon do LW parado')
            except ProcessLookupError:
                pass
    target = noctalia_file()
    text = noctalia_text(not lw)
    if shutil.which('noctalia') and (not target.exists() or target.read_text() != text):
        if target.exists():
            settings.backup(target)
        settings.write(target, text)
        run('noctalia', 'msg', 'config-reload')
        changed.append('Noctalia ' + ('largou' if lw else 'assumiu') + ' as notificações')
    if lw and not daemon_pids():
        if changed:
            time.sleep(0.5)          # o Noctalia solta o nome no D-Bus ao recarregar
        run('qs', '-n', '-d', '-p', str(DAEMON))
        changed.append('daemon do LW iniciado')
    return {**get(), 'applied': changed}


def get():
    choice = chosen()
    return {'daemon': choice, 'name': CHOICES.get(choice, choice),
            'choices': [{'id': key, 'name': name} for key, name in CHOICES.items()],
            'running': bool(daemon_pids()) if choice == 'lw' else None,
            'dnd': dnd_status(), 'quiet': settings.get('system', 'notifications_quiet')}


def set_daemon(name):
    """Grava a escolha (backup, temp + rename) e aplica na sessão."""
    result = settings.set_value('system', 'notifications', name)
    return {**apply(), 'changed': result['changed'], 'backup': result['backup']}


# ---- não perturbe ---------------------------------------------------------------------------------

def dnd_status():
    if chosen() == 'noctalia':
        out = run('noctalia', 'msg', 'notification-dnd-status')
        return bool(out) and out.stdout.strip() == 'on'
    try:
        return dnd_path().read_text().strip() == 'on'
    except OSError:
        return False


def dnd(operation, notify=False):
    """status | on | off | toggle, no daemon escolhido. notify: avisa o novo estado por 2 s (crítico,
    para passar pelo próprio não perturbe; é o que o atalho Super+Ctrl+N usa)."""
    if operation != 'status':
        on = not dnd_status() if operation == 'toggle' else operation == 'on'
        if chosen() == 'noctalia':
            run('noctalia', 'msg', 'notification-dnd-set', 'on' if on else 'off')
        else:
            settings.write(dnd_path(), 'on\n' if on else 'off\n')
    state = dnd_status()
    if notify and shutil.which('notify-send'):
        run('notify-send', '-a', 'lw', '-u', 'critical', '-t', '2000',
            'não perturbe: ' + ('ligado' if state else 'desligado'))
    return {'dnd': state, 'daemon': chosen()}


# ---- uma notificação (modo LW) --------------------------------------------------------------------

class _Body(HTMLParser):
    """Markup do corpo → StyledText do Qt só com <b> e <i>; o resto vira texto (tags somem)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.plain, self.open = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in ('b', 'i'):
            self.out.append(f'<{tag}>')
            self.open.append(tag)
        elif tag == 'br':
            self.out.append('<br>')
            self.plain.append('\n')

    def handle_endtag(self, tag):
        if tag in self.open:
            while self.open:
                last = self.open.pop()
                self.out.append(f'</{last}>')
                if last == tag:
                    break

    def handle_data(self, data):
        self.out.append(html.escape(data, quote=False).replace('\n', '<br>'))
        self.plain.append(data)

    def result(self):
        self.close()
        self.out += [f'</{tag}>' for tag in reversed(self.open)]
        return ''.join(self.out).strip(), ''.join(self.plain).strip()


def clean_body(text):
    """(corpo em StyledText com só <b>/<i>, corpo em texto puro)."""
    parser = _Body()
    parser.feed(text or '')
    return parser.result()


def quiet(app):
    """O app está na lista dos que só vão pro histórico (pedaço do nome, sem diferenciar maiúsculas)?"""
    name = (app or '').casefold()
    return any(word.casefold() in name for word in settings.get('system', 'notifications_quiet') if word.strip())


def log(entry):
    """Acrescenta ao histórico e mantém só as últimas HISTORY_MAX (temp + rename)."""
    target = history_path()
    try:
        lines = target.read_text().splitlines()
    except OSError:
        lines = []
    lines = (lines + [json.dumps(entry, ensure_ascii=False)])[-HISTORY_MAX:]
    settings.write(target, '\n'.join(lines) + '\n')


def receive(raw, replaced=False):
    """O que o gui/notifications.qml faz com uma notificação: {show, mark, title, body, critical}.
    raw: JSON {app, summary, body, urgency (0 baixa, 1 normal, 2 crítica)}. Substituída (replaces_id)
    não entra de novo no histórico."""
    note = json.loads(raw)
    app = str(note.get('app') or '')
    summary = str(note.get('summary') or '')
    urgency = note.get('urgency', 1)
    urgency = urgency if urgency in (0, 1, 2) else 1
    critical = urgency == 2
    body, plain = clean_body(str(note.get('body') or ''))
    silenced = quiet(app)
    show = not silenced and (critical or not dnd_status())
    mark, title = '', summary
    for symbol in MARKS:
        if summary.startswith(symbol + ' '):
            mark, title = symbol, summary[len(symbol) + 1:]
    if not replaced:
        log({'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'app': app, 'summary': summary, 'body': plain,
             'urgency': URGENCY[urgency], 'shown': show})
    return {'show': show, 'quiet': silenced, 'mark': mark, 'title': title, 'body': body, 'critical': critical,
            'app': app}
