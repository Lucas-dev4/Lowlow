#!/usr/bin/env python3
"""Supervise Waybar: start it once per session and restart it whenever it exits."""
# session.py — a Waybar do LW. A barra do Noctalia fica desligada de vez (config/noctalia/rice-bar.toml),
# então não há barra de reserva: se a Waybar cair, este supervisor só a sobe de novo.
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from waybar_ipc import compatible_environment
import install

ROOT = Path(__file__).resolve().parents[1]
# Pausa antes de subir de novo: 1 s, dobrando a cada queda seguida, até 30 s.
# Se a Waybar ficou no ar 60 s ou mais, a queda seguinte volta a esperar 1 s.
RESTART_FIRST, RESTART_MAX, HEALTHY = 1, 30, 60

def waybar_files(directory):
    """Config e estilo da Waybar com os caminhos deste usuário e desta pasta, gravados em directory."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in ('config.jsonc', 'style.css'):
        target = directory/name
        temporary = directory/('.'+name+'.tmp')
        temporary.write_text(install.render((ROOT/'config/waybar'/name).read_text()))
        os.replace(temporary, target)
        paths.append(target)
    return paths

def supervise(start, stopping, pause=time.sleep, clock=time.monotonic):
    """Roda start() (um Popen) e, quando ele sai sem stopping(), espera e roda de novo."""
    delay = RESTART_FIRST
    while not stopping():
        began = clock()
        code = start().wait()
        if stopping():
            return
        if clock() - began >= HEALTHY:
            delay = RESTART_FIRST
        print(f'lw: a Waybar saiu (código {code}); sobe de novo em {delay} s', file=sys.stderr, flush=True)
        pause(delay)
        delay = min(delay * 2, RESTART_MAX)

def main():
    """Inicia a Waybar do rice uma única vez por sessão (trava em XDG_RUNTIME_DIR) e a mantém rodando."""
    runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    with (runtime / 'rice-minimal.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        # O autostart do Hyprland sobe o Noctalia; o wallpaper é dele, então espera um pouco por ele.
        for _ in range(60):
            if subprocess.run(['noctalia', 'msg', 'status'], capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        else:
            print('lw: o Noctalia não respondeu; a Waybar sobe mesmo assim', file=sys.stderr, flush=True)
        subprocess.run(['python3', str(ROOT/'extras/theme/theme.py'),
                        'cached', '--restore-wallpaper'], check=False)
        if subprocess.run(['pgrep', '-x', 'waybar'], capture_output=True).returncode == 0:
            raise RuntimeError('Another Waybar is already running')
        # O repositório guarda os caminhos do autor (/home/lucas); a Waybar recebe os deste HOME.
        config, style = waybar_files(runtime/'lw-waybar')
        with compatible_environment() as waybar_environment:
            current = []
            stopped = []
            def start():
                current[:] = [subprocess.Popen(['waybar', '-c', str(config), '-s', str(style)], env=waybar_environment)]
                return current[0]
            def stop(*_):
                stopped.append(True)
                if current and current[0].poll() is None:
                    current[0].terminate()
            signal.signal(signal.SIGTERM, stop)
            signal.signal(signal.SIGINT, stop)
            try:
                # A pausa olha o sinal a cada meio segundo, para o SIGTERM não esperar os 30 s.
                def pause(seconds):
                    end = time.monotonic() + seconds
                    while not stopped and time.monotonic() < end:
                        time.sleep(0.5)
                supervise(start, lambda: bool(stopped), pause)
            finally:
                child = current[0] if current else None
                if child and child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()

if __name__ == '__main__':
    main()
