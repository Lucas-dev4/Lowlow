"""Módulo IA: conversa, prompts e modelos do ollama, com uma fila do lw na frente de todo pedido."""
# ai.py — a lógica das telas CHAT, PROCESSOS, MODELOS e PROMPTS (contrato em docs/modulos.md; comandos em cmd_ai.py).
#
# Fala com a API HTTP do ollama ([ai] url no ~/.config/lw/config.toml, padrão http://localhost:11434), só com urllib.
# O ollama só conta quais modelos estão carregados (/api/ps): não diz o que cada um está fazendo. Por isso todo
# pedido que gera texto ou mexe em modelo passa por uma fila do lw: cada pedido é um arquivo em
# ~/.local/share/lw/ai/fila/<id>.json (tipo, modelo, título, pid, estado, tokens) e espera a vez da sua faixa.
#   gerar  — chat, prompt e carregar: um por vez, na ordem de chegada
#   baixar — pull: outra faixa, para um download grande não travar o chat
# PROCESSOS é a soma dos dois: o /api/ps (o que está na memória) e a fila (o que o lw mandou). Pedido cujo
# processo morreu sai da fila na próxima leitura.
#
# Conversas em ~/.local/share/lw/ai/conversas/<id>.json; quantos pedidos cada modelo recebeu e o último tok/s
# em ~/.local/share/lw/ai/uso.json. Prompts salvos em ~/.config/lw/ai/prompts.json (sem o arquivo, valem os
# de exemplo daqui); gravar faz backup antes e troca o arquivo por temp + rename.
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import agents
import settings

LANES = {'chat': 'gerar', 'prompt': 'gerar', 'load': 'gerar', 'pull': 'baixar'}
INSTALL = ['sudo pacman -S --needed ollama',
           'sudo pacman -S --needed ollama-cuda   # placa NVIDIA',
           'sudo pacman -S --needed ollama-rocm   # placa AMD']
START = ['sudo systemctl enable --now ollama', 'ollama serve   # ou só nesta sessão, num terminal']
CONTEXT_LIMIT = 16000           # caracteres de cada contexto anexado (o fim, que é onde está o erro)
SAFE_ID = re.compile(r'^[\w-]{1,80}$')
INPUT = '{{entrada}}'

# Prompts de exemplo: valem enquanto não existe ~/.config/lw/ai/prompts.json.
EXAMPLES = [
    {'id': 'explicar', 'name': 'explicar erro',
     'template': 'Explique o erro abaixo em 3 linhas e dê o comando que corrige.\n' + INPUT,
     'input': 'o que vier pelo pipe (o erro de um comando)', 'example': 'meu-comando 2>&1 | lw ai run explicar'},
    {'id': 'commit', 'name': 'mensagem de commit',
     'template': 'Escreva uma mensagem de commit curta (pt-BR, imperativo) para:\n' + INPUT,
     'input': 'o diff', 'example': 'git diff --staged | lw ai run commit | wl-copy'},
    {'id': 'resumir', 'name': 'resumir log',
     'template': 'Resuma o log, só erros e avisos, com a linha:\n' + INPUT,
     'input': 'o log', 'example': 'journalctl -b -p 4 | lw ai run resumir'},
    {'id': 'traduzir', 'name': 'traduzir',
     'template': 'Traduza para pt-BR mantendo termos técnicos:\n' + INPUT,
     'input': 'o texto', 'example': 'wl-paste --primary | lw ai run traduzir'},
]


class Offline(RuntimeError):
    """O servidor do ollama não respondeu."""


def which(name):
    """O programa está no PATH (ou em ~/.local/bin)?"""
    return shutil.which(name, path=os.environ.get('PATH', '') + ':' + str(settings.home()/'.local/bin'))


# ---- pastas e arquivos ------------------------------------------------------------------------

def data_dir():
    """~/.local/share/lw/ai."""
    return Path(os.environ.get('XDG_DATA_HOME', settings.home()/'.local'/'share'))/'lw'/'ai'


def queue_dir():
    return data_dir()/'fila'


def chats_dir():
    return data_dir()/'conversas'


def prompts_path():
    return Path(os.environ.get('XDG_CONFIG_HOME', settings.home()/'.config'))/'lw'/'ai'/'prompts.json'


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path, value):
    settings.write(Path(path), json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def ago(stamp):
    """Há quanto tempo, curto: agora, 5 min, 3 h, ontem, 4d."""
    if not stamp:
        return ''
    s = max(0, time.time() - stamp)
    if s < 60:
        return 'agora'
    if s < 3600:
        return f'{int(s // 60)} min'
    if s < 86400:
        return f'{int(s // 3600)} h'
    return 'ontem' if s < 2 * 86400 else f'{int(s // 86400)}d'


# ---- a API do ollama --------------------------------------------------------------------------

def base():
    return settings.get('ai', 'url').rstrip('/')


def request(path, body=None, method=None, timeout=5):
    """Abre a chamada; devolve a resposta (o chamador lê). Erro de rede vira Offline; erro da API, RuntimeError."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base() + path, data=data, method=method or ('POST' if body is not None else 'GET'),
                                 headers={'Content-Type': 'application/json'})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read().decode()).get('error') or str(exc)
        except ValueError:
            message = str(exc)
        raise RuntimeError(f'ollama: {message}') from None
    except (urllib.error.URLError, OSError) as exc:
        raise Offline(f'o ollama não responde em {base()} ({getattr(exc, "reason", exc)})') from None


def api(path, body=None, method=None, timeout=5):
    """Uma chamada com resposta única; devolve o JSON (vazio: {})."""
    with request(path, body, method, timeout) as resp:
        text = resp.read().decode()
    return json.loads(text) if text.strip() else {}


def lines(path, body, timeout=600):
    """Uma chamada com resposta em linhas (stream do ollama); cada linha vira um dict."""
    with request(path, body, timeout=timeout) as resp:
        for raw in resp:
            raw = raw.strip()
            if not raw:
                continue
            item = json.loads(raw)
            if item.get('error'):
                raise RuntimeError('ollama: ' + item['error'])
            yield item


def seconds_until(stamp):
    """expires_at do /api/ps → segundos até descarregar (None: não dá para ler)."""
    if not stamp:
        return None
    text = re.sub(r'(\.\d{6})\d+', r'\1', str(stamp)).replace('Z', '+00:00')
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0, int(when.timestamp() - time.time()))


def loaded():
    """Os modelos na memória (/api/ps), só com o que o ollama dá."""
    found = []
    for m in api('/api/ps').get('models', []):
        size, vram = m.get('size') or 0, m.get('size_vram') or 0
        details = m.get('details') or {}
        found.append({'name': m.get('name') or m.get('model'), 'size': size, 'vram': vram,
                      'gpu': round(100 * vram / size) if size else None,
                      'ctx': m.get('context_length'), 'expires_at': m.get('expires_at'),
                      'expires_in': seconds_until(m.get('expires_at')),
                      'params': details.get('parameter_size'), 'quant': details.get('quantization_level')})
    return found


def installed():
    """Os modelos baixados (/api/tags)."""
    return api('/api/tags').get('models', [])


def context_length(name):
    """O contexto máximo do modelo, do /api/show (None se o ollama não disser)."""
    try:
        info = api('/api/show', {'model': name}).get('model_info') or {}
    except RuntimeError:
        return None
    return next((v for k, v in info.items() if k.endswith('.context_length')), None)


def chosen(models=None):
    """O modelo de [ai] model; vazio: o carregado, senão o primeiro instalado (None: nenhum)."""
    pick = settings.get('ai', 'model')
    if pick:
        return pick
    models = loaded() if models is None else models
    if models:
        return models[0]['name']
    names = [m.get('name') for m in installed()]
    return names[0] if names else None


# ---- uso ---------------------------------------------------------------------------------------

def usage():
    return read_json(data_dir()/'uso.json', {})


def count_use(model, tps=None):
    """Mais um pedido do lw para o modelo; guarda o último tok/s medido pelo ollama."""
    data = usage()
    data.setdefault('models', {})[model] = data.get('models', {}).get(model, 0) + 1
    if tps:
        data['last'] = {'model': model, 'tps': tps, 'at': time.time()}
    write_json(data_dir()/'uso.json', data)


def live_speed(pieces, begin):
    """tok/s enquanto a resposta chega: cada pedaço do stream do ollama é um token. Só depois de 1 s
    (antes disso a conta engana)."""
    spent = time.monotonic() - begin
    return round(pieces / spent, 1) if spent >= 1 else None


def tokens_per_second(item):
    """tok/s do fim da resposta (eval_count / eval_duration, que o ollama manda)."""
    count, ns = item.get('eval_count'), item.get('eval_duration')
    return round(count / (ns / 1e9), 1) if count and ns else None


# ---- a fila ------------------------------------------------------------------------------------

def alive(pid):
    try:
        os.kill(pid, 0)
    except (OSError, TypeError):
        return False
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
    except (OSError, IndexError):
        return True


def tasks():
    """Os pedidos na fila, na ordem de chegada; os de processo morto saem."""
    found = []
    for path in sorted(queue_dir().glob('*.json')) if queue_dir().exists() else []:
        task = read_json(path, None)
        if not isinstance(task, dict):
            continue
        if not alive(task.get('pid')):
            path.unlink(missing_ok=True)
            continue
        task['age'] = int(time.time() - (task.get('started') or task.get('queued') or time.time()))
        found.append(task)
    return sorted(found, key=lambda t: (t.get('queued', 0), t.get('id', '')))


class Task:
    """Um pedido na fila: entra ao abrir o with, espera a vez da faixa e sai ao fechar (até com erro ou x)."""

    def __init__(self, kind, model, title):
        self.lane = LANES[kind]
        now = time.time()
        self.info = {'id': f'{time.time_ns()}-{os.getpid()}', 'kind': kind, 'lane': self.lane, 'model': model,
                     'title': title, 'pid': os.getpid(), 'state': 'na fila', 'queued': now, 'started': None,
                     'tokens': 0, 'tps': None, 'percent': None}
        self.path = queue_dir()/f'{self.info["id"]}.json'
        self.lock = None
        self.saved = 0.0

    def save(self, force=True):
        """Grava o andamento (no máximo a cada 0,4 s, salvo force)."""
        now = time.monotonic()
        if force or now - self.saved >= 0.4:
            self.saved = now
            write_json(self.path, self.info)

    def update(self, **values):
        first = bool(values.get('tokens')) and not self.info.get('tokens')     # o primeiro pedaço aparece na hora
        self.info.update(values)
        self.save(force=first)

    def __enter__(self):
        queue_dir().mkdir(parents=True, exist_ok=True)
        self.save()
        self.lock = open(queue_dir()/f'.{self.lane}.lock', 'w')
        mine = (self.info['queued'], self.info['id'])
        while True:
            try:
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                time.sleep(0.1)
                continue
            # Quem chegou antes passa na frente (o flock sozinho não garante a ordem).
            if not any(t['lane'] == self.lane and t['state'] == 'na fila' and (t['queued'], t['id']) < mine
                       for t in tasks()):
                break
            fcntl.flock(self.lock, fcntl.LOCK_UN)
            time.sleep(0.1)
        self.info.update(state='rodando', started=time.time())
        self.save()
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)
        if self.lock:
            self.lock.close()
        return False


def cancel(ident):
    """lw ai cancel ID: para o pedido (SIGTERM no processo dele; o with tira da fila)."""
    task = next((t for t in tasks() if t['id'] == ident), None)
    if not task:
        raise FileNotFoundError(f'nenhum pedido {ident} na fila')
    os.kill(task['pid'], 15)
    return {'id': ident, 'title': task['title'], 'model': task['model']}


# ---- status, processos e modelos ---------------------------------------------------------------

def status():
    """lw ai status: instalado?, o servidor responde?, os carregados, a fila, os processos (modelo + pedidos) e os
    agentes de IA rodando na máquina (agents.py, pelo /proc)."""
    data = {'url': base(), 'installed': bool(which('ollama')), 'running': False, 'version': None,
            'error': None, 'install': INSTALL, 'start': START, 'model': settings.get('ai', 'model') or None,
            'loaded': [], 'tasks': tasks(), 'processes': [], 'last': usage().get('last')}
    try:
        data['version'] = api('/api/version').get('version')
        data['loaded'] = loaded()
        data['running'] = True
        data['model'] = data['model'] or chosen(data['loaded'])
    except (Offline, RuntimeError) as exc:
        data['error'] = str(exc)
    # Um cartão por modelo carregado; modelo com pedido e fora da memória também (carregando ou na fila).
    names = [m['name'] for m in data['loaded']]
    names += [t['model'] for t in data['tasks'] if t['model'] not in names and t['kind'] != 'pull']
    for name in dict.fromkeys(names):
        mine = [t for t in data['tasks'] if t['model'] == name and t['kind'] != 'pull']
        memory = next((m for m in data['loaded'] if m['name'] == name), None)
        state = 'ocupada' if any(t['state'] == 'rodando' for t in mine) else 'na fila' if mine else 'ociosa'
        data['processes'].append({'model': name, 'loaded': memory, 'tasks': mine, 'state': state})
    data['agents'] = agents.agents()
    return data


def models():
    """lw ai models: os instalados (/api/tags) com o que está na memória, o contexto e quantos pedidos do lw."""
    memory = {m['name']: m for m in loaded()}
    uses = usage().get('models', {})
    pulling = [t for t in tasks() if t['kind'] == 'pull']
    found = []
    for m in installed():
        name = m.get('name') or m.get('model')
        details = m.get('details') or {}
        found.append({'name': name, 'size': m.get('size'), 'params': details.get('parameter_size'),
                      'quant': details.get('quantization_level'), 'family': details.get('family'),
                      'ctx': context_length(name), 'loaded': name in memory, 'uses': uses.get(name, 0),
                      'modified': m.get('modified_at')})
    for t in pulling:
        if not any(f['name'] == t['model'] for f in found):
            found.append({'name': t['model'], 'size': None, 'params': None, 'quant': None, 'family': None, 'ctx': None,
                          'loaded': False, 'uses': uses.get(t['model'], 0), 'modified': None})
    for f in found:
        task = next((t for t in pulling if t['model'] == f['name']), None)
        f['pulling'] = task['percent'] if task and task['percent'] is not None else (0 if task else None)
        f['task'] = task['id'] if task else None
    top = max([f['uses'] for f in found] + [1])
    for f in found:
        f['share'] = round(100 * f['uses'] / top)
    return {'models': found, 'url': base(), 'store': agents.store()}


def need_name(model):
    if not model or not re.match(r'^[\w./:-]+$', model):
        raise ValueError(f'nome de modelo inválido: {model!r}')
    return model


def load(model):
    """lw ai load MODELO: carrega na memória sem conversar (um /api/generate sem prompt), pela fila."""
    need_name(model)
    with Task('load', model, 'carregar ' + model):
        api('/api/generate', {'model': model}, timeout=600)
    return {'model': model, 'loaded': True}


def unload(model):
    """lw ai unload MODELO: o mesmo que ollama stop (keep_alive 0); direto, sem esperar a fila."""
    api('/api/generate', {'model': need_name(model), 'keep_alive': 0}, timeout=30)
    return {'model': model, 'loaded': False}


def remove(model):
    """lw ai rm MODELO: apaga o modelo do disco (ollama rm)."""
    api('/api/delete', {'model': need_name(model)}, method='DELETE', timeout=30)
    return {'model': model, 'removed': True}


def emit(item):
    print(json.dumps(item, ensure_ascii=False), flush=True)


def pull(model):
    """lw ai pull MODELO: baixa, uma linha JSON por andamento (o % vem do completed/total do ollama)."""
    need_name(model)
    try:
        with Task('pull', model, 'baixar ' + model) as task:
            emit({'model': model, 'state': 'rodando', 'task': task.info['id']})
            for item in lines('/api/pull', {'model': model, 'stream': True}, timeout=3600):
                percent = None
                if item.get('total'):
                    percent = int(100 * (item.get('completed') or 0) / item['total'])
                    task.update(percent=percent)
                emit({'model': model, 'status': item.get('status', ''), 'percent': percent})
        emit({'model': model, 'done': True})
        return 0
    except (Offline, RuntimeError) as exc:
        emit({'model': model, 'error': str(exc)})
        return 1


# ---- contexto anexado --------------------------------------------------------------------------

def kitty_socket():
    """O kitty com controle remoto usado por último (o listen_on do kitty.conf do rice)."""
    run = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))
    sockets = [p for p in run.glob('lw-kitty-*')]
    return str(max(sockets, key=lambda p: p.stat().st_mtime)) if sockets else None


def contexts():
    """O que dá para anexar agora, e por que não quando não dá."""
    kitty = bool(which('kitty')) and kitty_socket() is not None
    return [
        {'id': 'kitty', 'label': 'saída do último comando (kitty)', 'ready': kitty,
         'note': '' if kitty else 'nenhum kitty com controle remoto aberto' if which('kitty') else 'sem kitty'},
        {'id': 'hypr', 'label': 'hyprctl configerrors', 'ready': bool(which('hyprctl')),
         'note': '' if which('hyprctl') else 'sem hyprctl'},
        {'id': 'file', 'label': 'um arquivo', 'ready': True, 'note': ''},
    ]


def context(name):
    """O texto de um contexto: kitty, hypr ou file:CAMINHO. Levanta ValueError se não der."""
    if name == 'hypr':
        if not which('hyprctl'):
            raise ValueError('sem hyprctl')
        done = subprocess.run(['hyprctl', 'configerrors'], capture_output=True, text=True, timeout=10)
        text = done.stdout.strip()
        return {'id': name, 'label': '$ hyprctl configerrors', 'text': text or '(vazio)'}
    if name == 'kitty':
        socket = kitty_socket()
        if not which('kitty') or not socket:
            raise ValueError('nenhum kitty com controle remoto aberto')
        done = subprocess.run(['kitty', '@', '--to', 'unix:' + socket, 'get-text', '--extent', 'last_non_empty_output'],
                              capture_output=True, text=True, timeout=10)
        if done.returncode:
            raise ValueError('kitty @ get-text: ' + (done.stderr.strip() or 'falhou'))
        return {'id': name, 'label': 'saída do último comando · ' + Path(socket).name, 'text': done.stdout.strip()[-CONTEXT_LIMIT:]}
    if name.startswith('file:'):
        path = Path(settings.expand(name[5:]))
        try:
            text = path.read_bytes()[:CONTEXT_LIMIT * 4].decode(errors='replace')
        except OSError as exc:
            raise ValueError(f'{path}: {exc.strerror}') from None
        return {'id': name, 'label': str(path), 'text': text[:CONTEXT_LIMIT]}
    raise ValueError(f'contexto desconhecido: {name} (kitty, hypr ou file:CAMINHO)')


def with_context(text, attached):
    """A pergunta com os contextos embaixo, cada um num bloco."""
    blocks = [f'### {c["label"]}\n```\n{c["text"]}\n```' for c in attached]
    return '\n\n'.join([text] + blocks)


def last_code(text):
    """O último bloco de código da resposta (o y da tela copia)."""
    found = re.findall(r'```[^\n]*\n(.*?)```', text, re.S)
    return found[-1].strip() if found else ''


# ---- conversas ---------------------------------------------------------------------------------

def chat_path(ident):
    if not SAFE_ID.match(ident or ''):
        raise ValueError(f'conversa inválida: {ident!r}')
    return chats_dir()/f'{ident}.json'


def chat(ident):
    """lw ai chat ID: a conversa inteira."""
    path = chat_path(ident)
    if not path.exists():
        raise FileNotFoundError(f'nenhuma conversa {ident}')
    return read_json(path, {})


def chats():
    """lw ai chats: as conversas (a mais nova primeiro) e o que dá para anexar."""
    found = []
    for path in chats_dir().glob('*.json') if chats_dir().exists() else []:
        c = read_json(path, None)
        if isinstance(c, dict) and c.get('id'):
            found.append({'id': c['id'], 'title': c.get('title', ''), 'model': c.get('model'),
                          'updated': c.get('updated'), 'ago': ago(c.get('updated')), 'count': len(c.get('messages', []))})
    found.sort(key=lambda c: c['updated'] or 0, reverse=True)
    return {'chats': found, 'contexts': contexts()}


def ask(ident, text, model=None, attach=()):
    """lw ai ask: uma pergunta na conversa (new: nova), pela fila; uma linha JSON por pedaço da resposta."""
    try:
        attached = [context(a) for a in attach]
        model = model or chosen()
        if not model:
            raise ValueError('nenhum modelo instalado · lw ai pull NOME (ex.: llama3.2:3b)')
        need_name(model)
        if ident in (None, '', 'new'):
            ident = time.strftime('c%Y%m%d-%H%M%S-') + f'{time.time_ns() % 1000000:06d}'
            convo = {'id': ident, 'title': ' '.join(text.split())[:48], 'model': model, 'created': time.time(), 'messages': []}
        else:
            convo = chat(ident)
    except (Offline, RuntimeError, ValueError, FileNotFoundError) as exc:
        emit({'error': str(exc)})
        return 1
    convo['model'] = model
    convo['messages'].append({'role': 'user', 'content': text, 'context': [c['label'] for c in attached],
                              'sent': with_context(text, attached), 'at': time.time()})
    history = [{'role': m['role'], 'content': m.get('sent', m['content'])} for m in convo['messages']]
    answer, end, code = [], {}, 0
    emit({'chat': ident, 'model': model, 'state': 'na fila', 'context': [c['label'] for c in attached]})
    try:
        with Task('chat', model, 'chat · ' + convo['title']) as task:
            emit({'chat': ident, 'state': 'rodando', 'task': task.info['id']})
            begin = time.monotonic()
            for item in lines('/api/chat', {'model': model, 'messages': history, 'stream': True}):
                piece = (item.get('message') or {}).get('content', '')
                if piece:
                    answer.append(piece)
                    task.update(tokens=len(answer), tps=live_speed(len(answer), begin))
                    emit({'token': piece})
                if item.get('done'):
                    end = item
    except (Offline, RuntimeError) as exc:
        emit({'chat': ident, 'error': str(exc)})
        code = 1
    except KeyboardInterrupt:
        code = 130
    finally:
        reply = ''.join(answer)
        if reply or code == 0:
            convo['messages'].append({'role': 'assistant', 'content': reply, 'model': model, 'at': time.time(),
                                      **({'cut': True} if code else {})})
        convo['updated'] = time.time()
        write_json(chat_path(ident), convo)
    if code == 0:
        tps = tokens_per_second(end)
        count_use(model, tps)
        emit({'chat': ident, 'done': True, 'tps': tps, 'tokens': end.get('eval_count'),
              'seconds': round(end['total_duration'] / 1e9, 1) if end.get('total_duration') else None,
              'code': last_code(reply)})
    return code


# ---- prompts -----------------------------------------------------------------------------------

def prompts():
    """lw ai prompt list: os salvos (sem o arquivo, os de exemplo)."""
    data = read_json(prompts_path(), None)
    saved = data.get('prompts') if isinstance(data, dict) else None
    items = saved if isinstance(saved, list) else EXAMPLES
    found = [dict(p, command=f'lw ai run {p["id"]}') for p in items if isinstance(p, dict) and SAFE_ID.match(str(p.get('id', '')))]
    return {'prompts': found, 'file': str(prompts_path()), 'examples': not isinstance(saved, list)}


def write_prompts(items):
    """Grava a lista inteira, com backup do arquivo de antes."""
    target = prompts_path()
    backup = settings.backup(target) if target.exists() else None
    clean = [{k: p[k] for k in ('id', 'name', 'template', 'input', 'example') if k in p} for p in items]
    write_json(target, {'prompts': clean})
    return backup


def save_prompt(ident, name=None, template=None, input_text=None):
    """lw ai prompt save ID: cria ou muda um prompt."""
    if not SAFE_ID.match(ident or ''):
        raise ValueError(f'id inválido: {ident!r} (letras, números, - e _)')
    items = prompts()['prompts']
    old = next((p for p in items if p['id'] == ident), None)
    if old is None and not template:
        raise ValueError('prompt novo precisa de --template')
    new = dict(old or {'id': ident, 'name': name or ident, 'input': '', 'example': f'… | lw ai run {ident}'})
    for key, value in (('name', name), ('template', template), ('input', input_text)):
        if value is not None:
            new[key] = value
    items = [new if p['id'] == ident else p for p in items] if old else items + [new]
    backup = write_prompts(items)
    return {'prompt': dict(new, command=f'lw ai run {ident}'), 'created': old is None, 'backup': backup}


def remove_prompt(ident):
    """lw ai prompt remove ID."""
    items = prompts()['prompts']
    if not any(p['id'] == ident for p in items):
        raise FileNotFoundError(f'nenhum prompt {ident}')
    backup = write_prompts([p for p in items if p['id'] != ident])
    return {'id': ident, 'removed': True, 'backup': backup}


def run_prompt(ident, text=None, model=None, as_lines=False):
    """lw ai run ID [TEXTO]: o prompt com a entrada (sem TEXTO, a entrada padrão), pela fila.
    Sem --lines imprime só a resposta (para o pipe: | wl-copy); com --lines, JSON como o ask."""
    def say(item):
        if as_lines:
            emit(item)
        elif 'token' in item:
            sys.stdout.write(item['token'])
            sys.stdout.flush()
        elif item.get('error'):
            print('lw: ' + item['error'], file=sys.stderr)
    try:
        prompt = next((p for p in prompts()['prompts'] if p['id'] == ident), None)
        if not prompt:
            raise FileNotFoundError(f'nenhum prompt {ident} · lw ai prompt list')
        if text is None:
            text = '' if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
        model = model or chosen()
        if not model:
            raise ValueError('nenhum modelo instalado · lw ai pull NOME')
        need_name(model)
    except (Offline, RuntimeError, ValueError, FileNotFoundError) as exc:
        say({'error': str(exc)})
        return 1
    full = prompt['template'].replace(INPUT, text.strip()) if INPUT in prompt['template'] else prompt['template'] + '\n' + text.strip()
    answer, end = [], {}
    say({'prompt': ident, 'model': model, 'state': 'na fila'})
    try:
        with Task('prompt', model, 'prompt · ' + prompt.get('name', ident)) as task:
            say({'prompt': ident, 'state': 'rodando', 'task': task.info['id']})
            begin = time.monotonic()
            for item in lines('/api/generate', {'model': model, 'prompt': full, 'stream': True}):
                piece = item.get('response', '')
                if piece:
                    answer.append(piece)
                    task.update(tokens=len(answer), tps=live_speed(len(answer), begin))
                    say({'token': piece})
                if item.get('done'):
                    end = item
    except (Offline, RuntimeError) as exc:
        say({'prompt': ident, 'error': str(exc)})
        return 1
    except KeyboardInterrupt:
        return 130
    tps = tokens_per_second(end)
    count_use(model, tps)
    if not as_lines and answer and not answer[-1].endswith('\n'):
        sys.stdout.write('\n')
    say({'prompt': ident, 'done': True, 'tps': tps, 'code': last_code(''.join(answer))})
    return 0
