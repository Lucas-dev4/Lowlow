"""Backup dos saves dos jogos (lw game saves…): uma pasta por jogo, uma cópia por data e hora."""
# saves.py — cada jogo tem uma pasta de save, confirmada uma vez pela pessoa (find só sugere). Quando o
# jogo fecha, o vigia (games.py watch) chama auto(), que copia a pasta para games.saves_dir se algo mudou:
#   <saves_dir>/<jogo>/onde-fica.txt         de onde veio e como recuperar à mão
#   <saves_dir>/<jogo>/2026-12-22 21h40/     os arquivos como são, sem zip
#   <saves_dir>/<jogo>/.lw.json              as cópias feitas por aqui, com o hash de cada uma
# Só as cópias listadas no .lw.json são apagadas (as mais velhas que as games.saves_keep últimas).
# Restaurar guarda antes o save atual e troca a pasta inteira de uma vez. Jogos da Steam ficam de fora.
import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import games
import settings

INDEX, NOTE = '.lw.json', 'onde-fica.txt'
COPYING = '.copiando-'
MAX_BYTES = 2*1024**3       # pasta maior que isso não é um save: provavelmente é a pasta errada
FICLONE = 0x40049409

# ---- procurar: o que não é save, o que parece save
SKIP_DIRS = {'temp', 'tmp', 'cache', 'caches', 'gpucache', 'code cache', 'inetcache', 'crashdumps', 'crashes', 'logs', 'log', 'dxvk',
             'microsoft', 'shadercache', 'shader_cache', 'romfs', 'steam', 'trash', 'lw', 'node_modules', '.git', 'containers', 'umu',
             'nvidia', 'nvidia corporation', '_commonredist', 'redist'}
SKIP_EXT = {'.log', '.txt', '.ini', '.cfg', '.dll', '.exe', '.so', '.png', '.jpg', '.desktop', '.lnk', '.tmp', '.html', '.url'}
SAVE_EXT = {'.sav', '.save', '.sl2', '.srm', '.ess', '.savegame', '.sgm'}
SAVE_WORD = re.compile(r'save|slot|profile|userdata|player', re.I)
FIND_DEPTH, FIND_ENTRIES, FIND_SECONDS = 7, 20000, 10


def saves_dir():
    """A pasta de todos os backups."""
    return Path(games.config()['saves_dir']).expanduser()


def keep():
    """Quantas cópias guardar por jogo."""
    return max(1, games.config()['saves_keep'])


def game_of(gid):
    """O jogo, recusando os que ficam de fora."""
    game = next((g for g in games.load()['games'] if g['id'] == gid), None)
    if not game:
        raise ValueError('jogo não encontrado: ' + gid)
    if game['source'] == 'steam':
        raise ValueError('jogos da Steam ficam de fora: muitos já usam a nuvem dela')
    return game


@contextmanager
def locked():
    """Uma cópia ou restauração por vez (a janela e o vigia podem pedir juntos)."""
    games.data_dir().mkdir(parents=True, exist_ok=True)
    with open(games.data_dir()/'saves.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


# ---- a pasta do save ------------------------------------------------------------------------
def compact(text):
    """Só letras e números, para comparar nomes."""
    return re.sub(r'[\W_]+', '', str(text).lower())


def is_windows(game):
    return (game.get('exe') or '').lower().endswith('.exe')


def roots(game):
    """Onde um jogo costuma salvar: as pastas do usuário no prefixo (ou as do Linux) e a pasta do jogo."""
    found = []
    if is_windows(game):
        if game.get('prefix'):
            prefix = Path(game['prefix'])
        elif game.get('proton'):
            # Sem WINEPREFIX, o umu cria um prefixo por GAMEID aqui.
            appid = games.steam_appid(game)
            prefix = games.home()/'Games/umu'/(f'umu-{appid}' if appid else 'umu-default')
        else:
            prefix = games.home()/'.wine'
        for user in sorted((prefix/'drive_c/users').glob('*')):
            found += [user/'AppData/Local', user/'AppData/LocalLow', user/'AppData/Roaming', user/'Documents', user/'Saved Games']
    else:
        found += [Path(os.environ.get('XDG_DATA_HOME', games.home()/'.local/share')),
                  Path(os.environ.get('XDG_CONFIG_HOME', games.home()/'.config')), Path(settings.user_dir('DOCUMENTS'))]
    if game.get('workdir'):
        found.append(Path(game['workdir']))
    return list(dict.fromkeys(p.resolve() for p in found if p.is_dir()))


def find(gid):
    """Pastas prováveis do save, da melhor para a pior. Conta quem tem pelo menos dois sinais de três:
    mudou durante uma sessão, tem nome de save, tem o nome do jogo no caminho."""
    game = game_of(gid)
    names = {n for n in (compact(game['title']), compact(Path(game.get('exe') or '').stem), compact(Path(game.get('workdir') or '').name)) if len(n) >= 5}
    spans = [(s['start'] - 5, (s.get('end') or s['start']) + 90) for s in game.get('sessions') or []]
    limit = time.monotonic() + FIND_SECONDS
    out = {}
    for root in roots(game):
        entries = 0
        for folder, dirs, files in os.walk(root):
            inside = Path(folder).relative_to(root).parts
            dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS) if len(inside) < FIND_DEPTH else []
            entries += len(files)
            if entries > FIND_ENTRIES or time.monotonic() > limit:
                break
            if not inside:
                continue
            named = any(n in compact(part) or (len(compact(part)) >= 5 and compact(part) in n) for part in inside for n in names)
            savey = any(SAVE_WORD.search(part) for part in inside)
            best = latest = 0
            for name in files:
                ext = Path(name).suffix.lower()
                if ext in SKIP_EXT:
                    continue
                try:
                    changed = os.lstat(os.path.join(folder, name)).st_mtime
                except OSError:
                    continue
                signs = named + (savey or ext in SAVE_EXT or bool(SAVE_WORD.search(name))) + any(a <= changed <= b for a, b in spans)
                if (signs, changed) > (best, latest):
                    best, latest = signs, changed
            if best < 2:
                continue
            target = Path(folder)
            # Uma pasta por conta ou por espaço (1456989692, save_0): o save é a de cima.
            while re.fullmatch(r'\d+|(save|slot|profile)[ _-]?\d+', target.name, re.I) and target.parent != root:
                target = target.parent
            if why_not(target, game) is None and (best, latest) > out.get(target, (0, 0)):
                out[target] = (best, latest)
    ranked = sorted(out, key=lambda p: out[p], reverse=True)
    # Uma subpasta de outra sugestão não acrescenta nada.
    ranked = [p for p in ranked if not any(o != p and o in p.parents for o in ranked)]
    return {'candidates': [{'dir': str(p), 'changed': int(out[p][1])} for p in ranked[:6]]}


def why_not(path, game):
    """Por que essa pasta não serve (None se serve). Restaurar troca a pasta inteira: ela tem que ser só do save."""
    real = Path(path).resolve()
    if not real.is_dir():
        return 'a pasta não existe'
    base = saves_dir().resolve()
    if real == base or base in real.parents:
        return 'essa é a pasta dos backups'
    shared = [games.home(), games.data_dir(), base, Path(os.environ.get('XDG_DATA_HOME', games.home()/'.local/share')),
              Path(os.environ.get('XDG_CONFIG_HOME', games.home()/'.config'))]
    shared += [Path(settings.user_dir(n)) for n in ('DOCUMENTS', 'DOWNLOAD', 'DESKTOP', 'MUSIC', 'PICTURES', 'VIDEOS')]
    shared += [Path(game[k]) for k in ('exe', 'prefix', 'workdir') if game.get(k)]
    for other in (p.resolve() for p in shared):
        if real == other or real in other.parents:
            return 'essa pasta tem mais coisas que o save: escolha a pasta só dele'
    parts = [p.lower() for p in real.parts]
    if 'drive_c' in parts:
        inside = parts[parts.index('drive_c') + 1:]
        # users/<nome>/Documents/<jogo> e users/<nome>/AppData/Local/<jogo> para baixo.
        if len(inside) < 2 or inside[0] == 'windows' or (inside[0] == 'users' and len(inside) < (5 if 'appdata' in inside[2:3] else 4)):
            return 'essa pasta é do Windows inteiro: escolha a pasta só do jogo'
    return None


def choose(gid, path):
    """Confirma a pasta do save desse jogo e já faz a primeira cópia."""
    game = game_of(gid)
    folder = Path(path).expanduser()
    if not folder.is_absolute():
        raise ValueError('use o caminho inteiro da pasta')
    problem = why_not(folder, game)
    if problem:
        raise ValueError(problem)
    snapshot(folder.resolve())          # recusa a grande demais e a vazia antes de gravar
    set_game(gid, save_dir=str(folder.resolve()))
    return copy(gid)


def set_game(gid, **fields):
    """Grava campos do save no games.json."""
    def change(data):
        for game in data['games']:
            if game['id'] == gid:
                game.update(fields)
    games.update(change)


# ---- cópias ---------------------------------------------------------------------------------
def snapshot(folder):
    """{hash, files, bytes} do conteúdo de uma pasta; recusa a vazia e a grande demais."""
    entries, total = [], 0
    def broken(error):
        raise error                     # pasta que não abre: melhor falhar que copiar pela metade
    for base, dirs, files in os.walk(folder, onerror=broken):
        dirs.sort()
        links = [d for d in dirs if os.path.islink(os.path.join(base, d))]
        for name in sorted(files + links):
            path = Path(base)/name
            entries.append(path)
            total += path.lstat().st_size
            if total > MAX_BYTES:
                raise ValueError('a pasta passa de 2 GB: não parece ser só o save')
    if not entries:
        raise ValueError('a pasta do save está vazia')
    digest = hashlib.sha256()
    for path in entries:
        digest.update(str(path.relative_to(folder)).encode(errors='surrogateescape') + b'\0')
        if path.is_symlink():
            digest.update(os.readlink(path).encode(errors='surrogateescape'))
        elif path.is_file():
            with open(path, 'rb') as stream:
                digest.update(hashlib.file_digest(stream, 'sha256').digest())
    return {'hash': digest.hexdigest(), 'files': len(entries), 'bytes': total}


def clone(src, dst):
    """Copia um arquivo; no btrfs, sem ocupar espaço de novo até ele mudar."""
    with open(src, 'rb') as a, open(dst, 'wb') as b:
        try:
            fcntl.ioctl(b.fileno(), FICLONE, a.fileno())
        except OSError:
            shutil.copyfileobj(a, b, 1024*1024)
    shutil.copystat(src, dst)
    return dst


def copy_tree(src, dst, expected):
    """Copia a pasta e confere que chegou igual."""
    shutil.copytree(src, dst, symlinks=True, copy_function=clone)
    if snapshot(dst)['hash'] != expected:
        raise ValueError('a cópia não saiu igual ao save: o jogo ainda está gravando?')


def write(path, text):
    """Grava de forma atômica."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.lw-')
    with os.fdopen(fd, 'w') as stream:
        stream.write(text)
    os.replace(tmp, path)


def read_index(folder):
    """O .lw.json de uma pasta de jogo; None se não é nossa."""
    try:
        data = json.loads((folder/INDEX).read_text())
        return data if isinstance(data, dict) and isinstance(data.get('copies'), dict) else None
    except (OSError, ValueError):
        return None


def folder_of(game):
    """(pasta do jogo nos backups, índice). A dele, se já existe; senão um nome livre."""
    base = saves_dir()
    for folder in sorted(base.glob('*')):
        index = read_index(folder)
        if index and index.get('id') == game['id']:
            return folder, index
    # Sem o que o FAT e o Windows recusam: a pasta pode ir para um HD externo.
    name = re.sub(r'\s+', ' ', re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', game['title'])).strip(' .') or 'Jogo'
    folder, n = base/name, 2
    while folder.exists():
        folder, n = base/f'{name} ({n})', n + 1
    return folder, {'id': game['id'], 'copies': {}}


def existing(folder, index):
    """As cópias que ainda estão lá, da mais nova para a mais velha."""
    found = [dict(info, name=name) for name, info in index['copies'].items() if (folder/name).is_dir()]
    return sorted(found, key=lambda c: (c['at'], c['name']), reverse=True)


def note(game, source):
    """O onde-fica.txt."""
    return (f'{game["title"]}\n\nO save deste jogo fica em:\n{source}\n\n'
            'Cada pasta daqui é uma cópia completa, com a data e a hora em que foi feita.\n'
            'Pelo LW: JOGOS, abra a ficha do jogo e aperte b (SAVES).\n'
            'À mão: com o jogo fechado, copie o CONTEÚDO de uma das pastas para o caminho acima.\n')


def store(game, source, why, protect=None):
    """Guarda uma cópia (dentro da trava). Devolve o nome dela, ou None se nada mudou desde a última."""
    state = snapshot(source)
    folder, index = folder_of(game)
    copies = existing(folder, index)
    if copies and copies[0]['hash'] == state['hash']:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob(COPYING + '*'):        # sobra de uma cópia interrompida
        shutil.rmtree(stale)
    tmp = folder/f'{COPYING}{os.getpid()}'
    try:
        copy_tree(source, tmp, state['hash'])
        now = time.time()
        stamp = time.strftime('%Y-%m-%d %Hh%M', time.localtime(now))
        name, n = stamp, 2
        while (folder/name).exists():
            name, n = f'{stamp} ({n})', n + 1
        os.rename(tmp, folder/name)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    index.update(id=game['id'], title=game['title'], source=str(source))
    index['copies'][name] = dict(state, at=now, why=why)
    write(folder/INDEX, json.dumps(index, ensure_ascii=False, indent=1) + '\n')
    write(folder/NOTE, note(game, source))
    prune(folder, index, protect)
    return name


def prune(folder, index, protect=None):
    """Apaga as cópias nossas além das últimas; o resto da pasta não é tocado."""
    for old in existing(folder, index)[keep():]:
        if old['name'] != protect:
            shutil.rmtree(folder/old['name'])
    index['copies'] = {c['name']: index['copies'][c['name']] for c in existing(folder, index)}
    write(folder/INDEX, json.dumps(index, ensure_ascii=False, indent=1) + '\n')


def source_of(game):
    """A pasta do save confirmada."""
    if not game.get('save_dir'):
        raise ValueError('escolha antes a pasta do save deste jogo')
    return Path(game['save_dir'])


def copy(gid, why='manual', auto=False):
    """Copia o save agora, se mudou desde a última cópia."""
    game = game_of(gid)
    source = source_of(game)
    if not source.is_dir():
        raise ValueError(f'a pasta do save sumiu: {source}')
    with locked():
        name = store(game, source, why)
    set_game(gid, save_last={'at': int(time.time()), 'copied': name, 'auto': auto})
    return {'copied': name, **listing(gid)}


def auto(gid):
    """O jogo fechou (chamado pelo vigia): copia se há pasta confirmada. Um erro fica no jogo, para a janela contar."""
    try:
        game = next((g for g in games.load()['games'] if g['id'] == gid), {})
        if game.get('save_dir') and game.get('source') != 'steam':
            copy(gid, 'jogo fechou', auto=True)
    except Exception as exc:
        set_game(gid, save_last={'at': int(time.time()), 'error': str(exc), 'auto': True})


def listing(gid):
    """A pasta do save, onde ficam os backups e as cópias."""
    game = game_of(gid)
    folder, index = folder_of(game)
    return {'dir': game.get('save_dir'), 'folder': str(folder), 'keep': keep(),
            'copies': [{k: c[k] for k in ('name', 'at', 'why', 'files', 'bytes')} for c in existing(folder, index)]}


# ---- restaurar ------------------------------------------------------------------------------
def busy(gid):
    """O jogo está aberto ou abrindo?"""
    data = games.load()
    if any((data.get(k) or {}).get('id') == gid for k in ('open_session', 'launching')):
        return True
    return bool(games.pids_of(gid, session=games.lw_session(data, gid)))


def restore(gid, name):
    """Volta o save para uma cópia. O atual é copiado antes; a troca é da pasta inteira, de uma vez."""
    game = game_of(gid)
    source = source_of(game)
    if busy(gid):
        raise ValueError('feche o jogo antes de restaurar')
    with locked():
        folder, index = folder_of(game)
        chosen = next((c for c in existing(folder, index) if c['name'] == name), None)
        if not chosen:
            raise ValueError('cópia não encontrada: ' + name)
        if snapshot(folder/name)['hash'] != chosen['hash']:
            raise ValueError('essa cópia mudou depois de feita: confira os arquivos e restaure à mão')
        before = None
        if source.is_dir() and any(source.iterdir()):
            before = store(game, source, 'antes de restaurar', protect=name)
        source.parent.mkdir(parents=True, exist_ok=True)
        fresh, old = (source.with_name(f'.{source.name}.lw-{kind}-{os.getpid()}') for kind in ('novo', 'antigo'))
        try:
            copy_tree(folder/name, fresh, chosen['hash'])
            if source.exists():
                os.rename(source, old)
            try:
                os.rename(fresh, source)
            except OSError:
                if old.exists():
                    os.rename(old, source)
                raise
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)      # já está nas cópias
    return {'restored': name, 'before': before, **listing(gid)}
