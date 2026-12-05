"""Wallpaper em vídeo: quadro da paleta, cópia leve e o mpvpaper que toca por baixo."""
# video.py — o que o tema precisa de um vídeo (MP4, WebM, MKV, MOV ou GIF animado).
#
# O Noctalia não mostra vídeo. Quem toca é o mpvpaper (uma superfície de fundo própria); o theme.py
# tira o wallpaper do Noctalia com "noctalia msg config-set wallpaper.enabled false" e devolve com
# "true". Este arquivo não sabe nada do estado do tema: recebe caminhos e tamanhos e devolve caminhos.
#
#   probe()     duração, tamanho e codec (ffprobe), com cache
#   frame()     o quadro da paleta em PNG (ffmpeg), já no tamanho que cobre o monitor
#   playable()  o próprio arquivo, ou uma cópia H.264 que cobre o monitor quando o original é maior
#   start()     abre o mpvpaper (pausado no quadro, ou tocando) com um socket de controle do mpv
#   play()      tira a pausa pelo socket (JSON IPC do mpv, direto do Python: sem socat)
#   stop()      fecha o mpvpaper aberto por start()
#
# Cache em ~/.cache/rice-minimal/video/: probe/<hash>.json, frames/<hash>.png e <hash>.mp4. O hash usa
# o caminho real, o tamanho e a data do arquivo (e o segundo e o tamanho do monitor, quando contam).
# Tudo é escrito num temporário e renomeado: quem lê nunca vê um arquivo pela metade.
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import time

CACHE = Path(os.environ.get('XDG_CACHE_HOME', Path.home()/'.cache'))/'rice-minimal/video'
EXTENSIONS = {'.mp4', '.webm', '.mkv', '.mov'}   # e o GIF, quando é animado
KINDS = ('imagem (PNG, JPG, WebP, BMP, GIF ou TIFF) ou vídeo (MP4, WebM, MKV, MOV ou GIF animado)')
# Pausa automática do mpvpaper: off, full (janela em tela cheia) ou max (também maximizada).
AUTO_PAUSE = ('off', 'full', 'max')
# A cópia leve: H.264 rápido de decodificar, sem áudio (o wallpaper é mudo).
ENCODE = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
          '-an', '-movflags', '+faststart']
ENCODE_TIMEOUT = 900   # segundos; um 4K de 30 s leva bem menos


def tool(name):
    """Caminho de um programa do ffmpeg/mpvpaper, ou erro dizendo o que instalar."""
    found = shutil.which(name)
    if not found:
        package = 'mpvpaper' if name == 'mpvpaper' else 'ffmpeg'
        raise RuntimeError(f'{name} não está instalado: sudo pacman -S {package}')
    return found


def animated(path):
    """True se o GIF tem mais de um quadro (lê o cabeçalho com o Pillow)."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            return bool(getattr(image, 'is_animated', False))
    except Exception:
        return False


def is_video(path):
    """Pela extensão: MP4, WebM, MKV, MOV ou GIF animado (o GIF parado continua imagem)."""
    suffix = Path(path).suffix.lower()
    return suffix in EXTENSIONS or (suffix == '.gif' and animated(path))


def key(path, *extra):
    """Hash do arquivo (caminho real, tamanho, data) mais o que mudar o resultado."""
    path = Path(path)
    info = path.stat()
    text = ':'.join([str(path.resolve()), str(info.st_size), str(info.st_mtime_ns), *map(str, extra)])
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def atomic(target, write):
    """Chama write(temporário) e renomeia para target de uma vez (a pasta é criada se faltar)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix='.tmp-', suffix=target.suffix)
    os.close(handle)
    try:
        write(Path(temporary))
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def ffmpeg(*args, timeout=60):
    """Roda o ffmpeg (sem perguntas, só erros); falha com o que ele disse."""
    result = subprocess.run([tool('ffmpeg'), '-v', 'error', '-nostdin', '-y', *map(str, args)],
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'ffmpeg falhou: {result.stderr.strip() or result.returncode}')


def probe(path):
    """{duration, width, height, codec} do vídeo, com cache; recusa o que não for vídeo legível."""
    path = Path(path)
    target = CACHE/'probe'/(key(path)+'.json')
    try:
        return json.loads(target.read_text())
    except (OSError, ValueError):
        pass
    refused = ValueError(f'Não é imagem nem vídeo: {path.name}. O wallpaper precisa ser {KINDS}.')
    try:
        result = subprocess.run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0',
                                 '-show_entries', 'stream=width,height,codec_name:format=duration',
                                 '-of', 'json', str(path)], capture_output=True, text=True, timeout=30)
        data = json.loads(result.stdout or '{}')
        stream = data['streams'][0]
        info = {'duration': round(float(data['format']['duration']), 3), 'width': int(stream['width']),
                'height': int(stream['height']), 'codec': stream.get('codec_name', '')}
    except (subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError):
        raise refused from None
    if result.returncode or info['duration'] <= 0 or info['width'] <= 0:
        raise refused
    atomic(target, lambda temporary: temporary.write_text(json.dumps(info)))
    return info


def seconds(at, duration):
    """O segundo do quadro: "auto" (ou None) é o meio do vídeo; senão um número entre 0 e a duração."""
    if at is None or at == 'auto':
        return round(duration/2, 3)
    try:
        value = float(at)
    except (TypeError, ValueError):
        raise ValueError(f'Segundo inválido: {at}. Use "auto" ou um número de 0 a {duration:g}') from None
    if not 0 <= value <= duration:
        raise ValueError(f'Segundo fora do vídeo: {value:g} (o vídeo tem {duration:g} s)')
    # O último instante exato pode não ter quadro: fica um pouco antes do fim.
    return round(min(value, max(0, duration-.05)), 3)


def cover(width, height, size):
    """O tamanho (par) que cobre o monitor mantendo o formato, ou None se o vídeo já não é maior."""
    if width <= size[0] or height <= size[1]:
        return None
    scale = max(size[0]/width, size[1]/height)
    return int(width*scale)//2*2, int(height*scale)//2*2


def scale(info, size):
    """O filtro de redução do ffmpeg para cobrir o monitor (vazio quando não precisa)."""
    target = cover(info['width'], info['height'], size)
    return ['-vf', f'scale={target[0]}:{target[1]}:flags=lanczos'] if target else []


def frame(path, at, size):
    """O quadro do segundo `at` em PNG, reduzido como a cópia leve, para o quadro e o vídeo baterem."""
    path = Path(path)
    info = probe(path)
    target = CACHE/'frames'/(key(path, f'{at:.3f}', f'{size[0]}x{size[1]}')+'.png')
    if target.is_file():
        return target
    return atomic(target, lambda temporary: ffmpeg('-ss', f'{at:.3f}', '-i', path, '-frames:v', '1',
                                                   *scale(info, size), '-f', 'image2', temporary))


def playable(path, size):
    """O arquivo que o mpvpaper toca: o original, ou a cópia H.264 que cobre o monitor (feita uma vez)."""
    path = Path(path)
    filters = scale(probe(path), size)
    if not filters:
        return path
    target = CACHE/(key(path, f'{size[0]}x{size[1]}', 'h264')+'.mp4')
    if target.is_file():
        return target
    return atomic(target, lambda temporary: ffmpeg('-i', path, *filters, *ENCODE, '-f', 'mp4', temporary,
                                                   timeout=ENCODE_TIMEOUT))


def pause_flags(mode):
    """As opções de pausa automática do mpvpaper; o 1.8 só tem --auto-pause (tela cheia)."""
    if mode not in AUTO_PAUSE or mode == 'off':
        return []
    try:
        help_text = subprocess.run([tool('mpvpaper'), '--help'], capture_output=True, text=True, timeout=5)
        newer = '--auto-mode' in help_text.stdout+help_text.stderr
    except (OSError, subprocess.SubprocessError):
        newer = False
    return ['--auto-pause', '--auto-mode', mode.upper()] if newer else ['--auto-pause']


def start(file, at, paused, mode, control, output='*'):
    """Abre o mpvpaper em todos os monitores (solto do LW) e devolve o pid.

    Começa no segundo `at`, pausado ou tocando, mudo, em loop, cobrindo a tela como o Noctalia corta;
    `control` é o socket do mpv que play() usa."""
    options = ' '.join(['no-audio', 'loop-file=inf', 'panscan=1.0', 'hwdec=auto', 'hr-seek=yes',
                        f'start={at:.3f}', f'pause={"yes" if paused else "no"}', f'input-ipc-server={control}'])
    Path(control).unlink(missing_ok=True)
    process = subprocess.Popen([tool('mpvpaper'), *pause_flags(mode), '-o', options, output, str(file)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    return process.pid


def running(pid):
    """True se o pid é um mpvpaper vivo (um zumbi ou outro programa com o mesmo pid não conta)."""
    try:
        return b'mpvpaper' in Path(f'/proc/{int(pid)}/cmdline').read_bytes()
    except (OSError, TypeError, ValueError):
        return False


def stop(pid, wait=1.0):
    """Fecha o mpvpaper: SIGTERM, e SIGKILL se ele não sair em `wait` segundos."""
    if not running(pid):
        return False
    os.kill(int(pid), signal.SIGTERM)
    deadline = time.monotonic()+wait
    while running(pid) and time.monotonic() < deadline:
        time.sleep(.05)
    if running(pid):
        os.kill(int(pid), signal.SIGKILL)
    return True


def send(control, *command, timeout=1.0):
    """Manda um comando ao mpv pelo socket JSON e devolve a resposta (dict)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(timeout)
        conn.connect(str(control))
        conn.sendall(json.dumps({'command': list(command)}).encode()+b'\n')
        data = b''
        while not data.endswith(b'\n'):
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
    # O mpv pode mandar eventos antes da resposta: vale a linha com "error".
    for line in data.decode(errors='replace').splitlines():
        reply = json.loads(line)
        if 'error' in reply:
            return reply
    raise RuntimeError('o mpv não respondeu')


def ready(control, pid, timeout=3.0):
    """Espera o mpv responder no socket (a superfície já existe); False se ele morrer ou demorar."""
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        if not running(pid):
            return False
        try:
            if send(control, 'get_property', 'pause').get('error') == 'success':
                return True
        except (OSError, ValueError, RuntimeError):
            pass
        time.sleep(.1)
    return False


def play(control):
    """Tira a pausa do vídeo."""
    reply = send(control, 'set_property', 'pause', False)
    if reply.get('error') != 'success':
        raise RuntimeError(f'o mpv recusou tirar a pausa: {reply.get("error")}')
    return True
