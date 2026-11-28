"""Agentes de IA rodando na máquina (Claude Code, Antigravity, Gemini CLI, Codex…), descobertos pelo /proc."""
# agents.py — a parte AGENTES da tela PROCESSOS e a pasta dos modelos da tela MODELOS (comandos em cmd_ai.py).
#
# Só leitura do /proc, sem falar com a API de nenhum agente: o programa é reconhecido pelo nome (comm, o nome de
# argv[0] ou, quando argv[0] é node/bun/deno/python, o do script). Procurar o nome na linha de comando inteira
# não serve: os shells que o Claude Code abre têm ".claude/shell-snapshots" na linha. A linha de comando também
# carrega o prompt (--append-system-prompt …), então só o programa e as opções (o que começa com -) saem no JSON.
#
# O que dá para ver de cada um: pid, pasta de trabalho (cwd), há quanto tempo roda, CPU e RAM da árvore (o agente
# e os processos que ele abriu, como os comandos que ele roda; outro agente aberto por ele conta à parte) e
# "ocupado"/"parado" pela CPU recente. O que o agente está fazendo por dentro não aparece em lugar nenhum.
# Pai e filho direto do mesmo agente (o codex é um script node que abre o binário nativo; o gemini se relança)
# viram um.
#
# A CPU recente é a diferença entre duas leituras: a anterior fica em $XDG_RUNTIME_DIR/lw/agentes.json, e a
# janela é o intervalo entre as leituras da tela; sem leitura recente, espera 0,4 s e lê de novo.
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import time

import settings

PROC = Path('/proc')
TICK = os.sysconf('SC_CLK_TCK')
PAGE = os.sysconf('SC_PAGE_SIZE')
WINDOW = (0.5, 30)          # leitura anterior entre 0,5 e 30 s atrás: vale como janela
INTERPRETERS = ('node', 'nodejs', 'bun', 'deno', 'python', 'python3')
SCRIPT_EXT = ('.js', '.mjs', '.cjs', '.ts', '.py')

# (id, nome, nomes do programa, pedaços do caminho do script, quando roda por node/python)
KNOWN = [
    ('claude', 'Claude Code', ('claude', 'claude-code'), ('@anthropic-ai/claude-code/',)),
    ('antigravity', 'Antigravity', ('agy', 'antigravity'), ()),
    ('gemini', 'Gemini CLI', ('gemini', 'gemini-cli'), ('@google/gemini-cli/',)),
    ('codex', 'Codex', ('codex',), ('@openai/codex/',)),
    ('aider', 'Aider', ('aider',), ()),
    ('opencode', 'OpenCode', ('opencode',), ('opencode-ai/',)),
    ('copilot', 'Copilot CLI', ('copilot',), ('@github/copilot/',)),
    ('cursor', 'Cursor Agent', ('cursor-agent',), ()),
    ('qwen', 'Qwen Code', ('qwen',), ('@qwen-code/',)),
    ('goose', 'Goose', ('goose',), ()),
    ('crush', 'Crush', ('crush',), ()),
    ('amp', 'Amp', ('amp',), ('@sourcegraph/amp/',)),
]


def wait(seconds):
    """A pausa entre as duas leituras (o teste troca)."""
    time.sleep(seconds)


def cache_path():
    run = os.environ.get('XDG_RUNTIME_DIR') or os.environ.get('XDG_DATA_HOME') or str(settings.home()/'.local/share')
    return Path(run)/'lw'/'agentes.json'


def read(path):
    try:
        return path.read_text()
    except OSError:
        return None


def stem(path):
    name = os.path.basename(path)
    for ext in SCRIPT_EXT:
        if name.endswith(ext):
            return name[:-len(ext)]
    return name


def identify(comm, argv):
    """(id, nome) do agente, ou None."""
    if not argv:
        return None
    first = os.path.basename(argv[0])
    if first.rstrip('0123456789.') in INTERPRETERS:
        script = next((a for a in argv[1:] if not a.startswith('-')), '')
        names, path = {stem(script)}, script
    else:
        names, path = {comm, first}, ''
    for ident, label, programs, parts in KNOWN:
        if names & set(programs) or (path and any(p in path for p in parts)):
            return ident, label
    return None


def processes():
    """{pid: info} de todos os processos: ppid, tempos de CPU, início, RAM e, dos agentes, o resto."""
    found = {}
    for entry in PROC.iterdir() if PROC.exists() else []:
        if not entry.name.isdigit():
            continue
        stat = read(entry/'stat')
        if not stat or ')' not in stat:
            continue
        try:
            f = stat.rsplit(')', 1)[1].split()
            info = {'ppid': int(f[1]), 'ticks': int(f[11]) + int(f[12]), 'cticks': int(f[13]) + int(f[14]),
                    'start': int(f[19])}
        except (IndexError, ValueError):
            continue
        statm = (read(entry/'statm') or '').split()
        info['rss'] = int(statm[1]) * PAGE if len(statm) > 1 and statm[1].isdigit() else 0
        raw = read(entry/'cmdline') or ''
        argv = [a for a in raw.split('\0') if a]
        comm = (read(entry/'comm') or '').strip()
        info['agent'] = identify(comm, argv)
        if info['agent']:
            info['argv'] = argv
        found[int(entry.name)] = info
    return found


def uptime():
    try:
        return float((read(PROC/'uptime') or '0').split()[0])
    except (IndexError, ValueError):
        return 0.0


def scan():
    """Os agentes (o de cima de cada árvore do mesmo agente) com a árvore de cada um."""
    procs = processes()
    kids = {}
    for pid, info in procs.items():
        kids.setdefault(info['ppid'], []).append(pid)

    def merged(pid):
        """O pai direto é o mesmo agente? Aí este é parte dele (codex node → codex nativo, gemini relançado).
        Um claude aberto por um shell de outro claude é outro agente."""
        parent = procs.get(procs[pid]['ppid'])
        return bool(parent and parent['agent'] and parent['agent'][0] == procs[pid]['agent'][0])

    found = []
    for pid, info in sorted(procs.items()):
        if not info['agent'] or merged(pid):
            continue
        tree, todo = [], [pid]
        while todo:
            node = todo.pop()
            tree.append(node)
            for child in kids.get(node, []):
                if procs[child]['agent'] and not merged(child):
                    continue            # outro agente aberto por este: aparece sozinho
                todo.append(child)
        found.append({'pid': pid, 'info': info, 'tree': tree,
                      'ticks': sum(procs[n]['ticks'] + procs[n]['cticks'] for n in tree),
                      'rss': sum(procs[n]['rss'] for n in tree)})
    return found


def key(agent):
    return f'{agent["pid"]}:{agent["info"]["start"]}'


def sample(found):
    return {key(a): a['ticks'] for a in found}


def load_cache():
    try:
        data = json.loads(cache_path().read_text())
        return float(data['at']), dict(data['ticks'])
    except (OSError, ValueError, KeyError, TypeError):
        return None, {}


def save_cache(at, ticks):
    try:
        settings.write(cache_path(), json.dumps({'at': at, 'ticks': ticks}) + '\n')
    except OSError:
        pass


def command(argv):
    """O programa e as opções, sem os valores (que podem ser o prompt)."""
    head = os.path.basename(argv[0]) if argv else ''
    if head.rstrip('0123456789.') in INTERPRETERS:
        script = next((a for a in argv[1:] if not a.startswith('-')), '')
        head = f'{head} {stem(script)}'.strip()
        argv = argv[argv.index(script):] if script in argv else argv
    flags = [a.split('=', 1)[0] for a in argv[1:] if a.startswith('-')]
    return ' '.join([head] + flags)[:160]


def agents():
    """lw ai status → agents: um por agente rodando, com o que o /proc mostra."""
    limit = float(settings.get('ai', 'busy_cpu'))
    now = time.time()
    found = scan()
    at, before = load_cache()
    stale = at is None or not WINDOW[0] <= now - at <= WINDOW[1] or not set(sample(found)) <= set(before)
    if found and stale:
        before, at = sample(found), now
        wait(0.4)
        now = time.time()
        found = scan()
    save_cache(now, sample(found))
    spent = max(now - (at or now), 0.001)
    up = uptime()
    result = []
    for a in found:
        info, pid = a['info'], a['pid']
        old = before.get(key(a))
        cpu = round(100 * max(0, a['ticks'] - old) / TICK / spent, 1) if old is not None else None
        try:
            cwd = os.readlink(PROC/str(pid)/'cwd')
        except OSError:
            cwd = None
        result.append({'id': info['agent'][0], 'name': info['agent'][1], 'pid': pid, 'cwd': cwd,
                       'command': command(info['argv']), 'age': max(0, int(up - info['start'] / TICK)),
                       'cpu': cpu, 'ram': a['rss'], 'children': len(a['tree']) - 1,
                       'state': 'ocupado' if cpu is not None and cpu >= limit else 'parado',
                       'start': info['start']})
    return result


def find(pid):
    """O agente com esse pid, conferido agora (o pid pode ter virado outro processo)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise ValueError(f'pid inválido: {pid!r}') from None
    agent = next((a for a in scan() if a['pid'] == pid), None)
    if not agent:
        raise FileNotFoundError(f'nenhum agente de IA com pid {pid}')
    return agent


def open_terminal(pid):
    """lw ai agent open PID: um kitty na pasta de trabalho do agente."""
    agent = find(pid)
    try:
        cwd = os.readlink(PROC/str(agent['pid'])/'cwd')
    except OSError:
        raise PermissionError(f'não dá para ler a pasta do pid {agent["pid"]}') from None
    if not os.path.isdir(cwd):
        raise FileNotFoundError(f'a pasta {cwd} não existe mais')
    terminal = shutil.which('kitty', path=os.environ.get('PATH', '') + ':' + str(settings.home()/'.local/bin'))
    if not terminal:
        raise FileNotFoundError('kitty não instalado: sudo pacman -S kitty')
    argv = ['kitty', '--directory', cwd]
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, cwd=cwd)
    return {'pid': agent['pid'], 'name': agent['info']['agent'][1], 'cwd': cwd, 'command': ' '.join(argv)}


def stop(pid, start=None):
    """lw ai agent stop PID: SIGTERM no agente (o pedido de sair, não o kill -9). Com --start, confere que o pid
    é o mesmo processo que a tela mostrou."""
    agent = find(pid)
    if start is not None and int(start) != agent['info']['start']:
        raise FileNotFoundError(f'o pid {agent["pid"]} já é outro processo')
    os.kill(agent['pid'], signal.SIGTERM)
    return {'pid': agent['pid'], 'name': agent['info']['agent'][1], 'signal': 'SIGTERM'}


# ---- a pasta dos modelos do ollama ------------------------------------------------------------

def service_env():
    """O Environment= do serviço ollama (systemctl show), como dict; vazio sem systemctl ou sem serviço."""
    if not shutil.which('systemctl'):
        return None
    try:
        r = subprocess.run(['systemctl', 'show', 'ollama', '-p', 'Environment', '--value'], capture_output=True,
                           text=True, timeout=5, env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        words = shlex.split(r.stdout.strip())
    except ValueError:
        words = r.stdout.split()
    return dict(w.split('=', 1) for w in words if '=' in w)


def store():
    """lw ai models → store: a pasta dos modelos (OLLAMA_MODELS do serviço; sem ele, o padrão do ollama) e o
    espaço livre do disco dela."""
    env = service_env()
    if env and env.get('OLLAMA_MODELS'):
        path, origin = env['OLLAMA_MODELS'], 'OLLAMA_MODELS do serviço ollama'
    elif env and env.get('HOME'):
        path, origin = os.path.join(env['HOME'], '.ollama', 'models'), 'padrão do ollama (HOME do serviço)'
    elif os.environ.get('OLLAMA_MODELS'):
        path, origin = os.environ['OLLAMA_MODELS'], 'OLLAMA_MODELS do ambiente'
    else:
        path, origin = str(settings.home()/'.ollama'/'models'), 'padrão do ollama (~/.ollama/models)'
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        st = os.statvfs(probe)
        free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
    except OSError:
        free = total = None
    return {'path': path, 'origin': origin, 'exists': Path(path).exists(), 'free': free, 'total': total}
