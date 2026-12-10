"""Wallpaper em vídeo: quadro da paleta, cópia leve e o mpvpaper que toca por baixo."""
# video.py — o que o tema precisa de um vídeo (MP4, WebM, MKV, MOV ou GIF animado).
#
# O Noctalia não mostra vídeo. Quem toca é o mpvpaper (uma superfície de fundo própria); o theme.py
# tira o wallpaper do Noctalia com "noctalia msg config-set wallpaper.enabled false" e devolve com
# "true". Este arquivo não sabe nada do estado do tema: recebe caminhos e tamanhos e devolve caminhos.
#
#   probe()     duração, tamanho e codec (ffprobe), com cache
#   frame()     o quadro da paleta em PNG (ffmpeg), já no tamanho que cobre o monitor
#   playable()  o próprio arquivo, ou uma cópia H.264 na altura do monitor quando o original é maior
#   background_copy()  faz essa cópia num processo solto (nice/ionice), sem duplicar; best() devolve
#               a cópia se já existe, senão o original: ninguém espera a cópia ficar pronta
#   start()     abre o mpvpaper (pausado no quadro, ou tocando) com um socket de controle do mpv
#   play()      tira a pausa pelo socket (JSON IPC do mpv, direto do Python: sem socat)
#   stop()      fecha o mpvpaper aberto por start()
#
# Cache em ~/.cache/rice-minimal/video/: probe/<hash>.json, frames/<hash>.png e <hash>.mp4. O hash usa
# o caminho real, o tamanho e a data do arquivo (e o segundo e o tamanho do monitor, quando contam).
# Tudo é escrito num temporário e renomeado: quem lê nunca vê um arquivo pela metade.
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

# RICE_VIDEO_CACHE: a pasta que o processo da cópia solta herda de quem o abriu.
CACHE = Path(os.environ.get('RICE_VIDEO_CACHE') or
             Path(os.environ.get('XDG_CACHE_HOME', Path.home()/'.cache'))/'rice-minimal/video')
EXTENSIONS = {'.mp4', '.webm', '.mkv', '.mov'}   # e o GIF, quando é animado
KINDS = ('imagem (PNG, JPG, WebP, BMP, GIF ou TIFF) ou vídeo (MP4, WebM, MKV, MOV ou GIF animado)')
# Pausa automática do mpvpaper: off, full (janela em tela cheia) ou max (também maximizada).
AUTO_PAUSE = ('off', 'full', 'max')
# A cópia leve: H.264 rápido de decodificar, sem áudio (o wallpaper é mudo). Pela placa NVIDIA
# (h264_nvenc) quando o ffmpeg a oferece e ela abre; senão libx264 veryfast no processador.
ENCODERS = {
    'h264_nvenc': ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', '21', '-b:v', '0'],
    'libx264': ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20'],
}
ENCODE_COMMON = ['-pix_fmt', 'yuv420p', '-an', '-movflags', '+faststart']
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


def scale(info, size):
    """O filtro de redução do ffmpeg para a altura do monitor (vazio se o vídeo não é mais alto)."""
    if info['height'] <= size[1]:
        return []
    return ['-vf', f'scale=-2:{size[1]}:flags=lanczos']


def frame(path, at, size):
    """O quadro do segundo `at` em PNG, reduzido como a cópia leve, para o quadro e o vídeo baterem."""
    path = Path(path)
    info = probe(path)
    target = CACHE/'frames'/(key(path, f'{at:.3f}', f'{size[0]}x{size[1]}')+'.png')
    if target.is_file():
        return target
    return atomic(target, lambda temporary: ffmpeg('-ss', f'{at:.3f}', '-i', path, '-frames:v', '1',
                                                   *scale(info, size), '-f', 'image2', temporary))


@functools.lru_cache(maxsize=1)
def encoders():
    """Os codificadores de ENCODERS que o ffmpeg daqui oferece, na ordem de preferência."""
    try:
        listed = subprocess.run([tool('ffmpeg'), '-hide_banner', '-encoders'], capture_output=True,
                                text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        listed = ''
    names = {line.split()[1] for line in listed.splitlines() if len(line.split()) > 1}
    return [name for name in ENCODERS if name in names or name == 'libx264']


def copy_target(path, size):
    """Onde fica a cópia leve do vídeo para este monitor, ou None se o original já serve."""
    path = Path(path)
    if not scale(probe(path), size):
        return None
    return CACHE/(key(path, f'{size[0]}x{size[1]}', 'h264')+'.mp4')


def encode(path, size, temporary):
    """Grava a cópia em `temporary`: tenta cada codificador (o NVENC pode estar listado e não abrir)."""
    filters = scale(probe(path), size)
    failure = None
    for name in encoders():
        try:
            return ffmpeg('-i', path, *filters, *ENCODERS[name], *ENCODE_COMMON, '-f', 'mp4', temporary,
                          timeout=ENCODE_TIMEOUT)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            failure = exc
    raise failure


def playable(path, size):
    """O arquivo que o mpvpaper toca: o original, ou a cópia leve (feita aqui, esperando, se faltar)."""
    path = Path(path)
    target = copy_target(path, size)
    if target is None:
        return path
    if target.is_file():
        return target
    return atomic(target, lambda temporary: encode(path, size, temporary))


def best(path, size):
    """A cópia leve se já está pronta, senão o original (o mpv decodifica pela placa: hwdec=auto)."""
    target = copy_target(path, size)
    return target if target is not None and target.is_file() else Path(path)


def copy_lock(target):
    """O arquivo de trava de uma cópia: quem segura está fazendo a cópia agora."""
    return target.with_name(target.name+'.lock')


def copying(target):
    """True se outro processo está fazendo esta cópia (segura a trava dela)."""
    try:
        with copy_lock(target).open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False


def background_copy(path, size):
    """Começa a cópia leve num processo solto e com prioridade baixa (nice/ionice), se faltar.

    Devolve 'not-needed' (o original já serve), 'ready' (já existe), 'running' (outro processo já
    está fazendo) ou 'started'. Não espera: o desenho e o mpvpaper seguem com o original."""
    target = copy_target(path, size)
    if target is None:
        return 'not-needed'
    if target.is_file():
        return 'ready'
    target.parent.mkdir(parents=True, exist_ok=True)
    if copying(target):
        return 'running'
    low = (['nice', '-n', '19'] if shutil.which('nice') else []) + \
          (['ionice', '-c', '3'] if shutil.which('ionice') else [])
    subprocess.Popen([*low, sys.executable, str(Path(__file__).resolve()), 'copy', str(Path(path).resolve()),
                      str(size[0]), str(size[1])], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True, env={**os.environ, 'RICE_VIDEO_CACHE': str(CACHE)})
    return 'started'


def copy_worker(path, size):
    """O processo solto de background_copy(): segura a trava e faz a cópia (sai se outro já faz)."""
    target = copy_target(path, size)
    if target is None or target.is_file():
        return 0
    with copy_lock(target).open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        playable(path, size)
    return 0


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


if __name__ == '__main__':
    # python3 video.py copy VIDEO LARGURA ALTURA  (aberto por background_copy)
    if len(sys.argv) == 5 and sys.argv[1] == 'copy':
        sys.exit(copy_worker(sys.argv[2], (int(sys.argv[3]), int(sys.argv[4]))))
    sys.exit('uso: video.py copy VIDEO LARGURA ALTURA')
