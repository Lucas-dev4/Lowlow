#!/usr/bin/env python3
"""Supervise Waybar while keeping Noctalia services and a fallback bar."""
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from waybar_ipc import compatible_environment
import install

ROOT = Path(__file__).resolve().parents[1]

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

def main():
    """Inicia a Waybar do rice uma única vez por sessão (trava em XDG_RUNTIME_DIR) e a mantém rodando."""
    runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    with (runtime / 'rice-minimal.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        # The existing Hyprland autostart remains responsible for Noctalia.
        for _ in range(60):
            if subprocess.run(['noctalia', 'msg', 'status'], capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError('Noctalia IPC unavailable; keeping its bar unchanged')
        subprocess.run(['python3', str(ROOT/'extras/theme/theme.py'),
                        'cached', '--restore-wallpaper'], check=True)
        if subprocess.run(['pgrep', '-x', 'waybar'], capture_output=True).returncode == 0:
            raise RuntimeError('Another Waybar is already running')
        # O repositório guarda os caminhos do autor (/home/lucas); a Waybar recebe os deste HOME.
        config, style = waybar_files(runtime/'lw-waybar')
        with compatible_environment() as waybar_environment:
            child = subprocess.Popen(['waybar', '-c', str(config), '-s', str(style)], env=waybar_environment)
            def stop(*_):
                child.terminate()
            signal.signal(signal.SIGTERM, stop)
            signal.signal(signal.SIGINT, stop)
            try:
                for _ in range(40):
                    if child.poll() is not None:
                        raise RuntimeError('Waybar exited before becoming ready')
                    layers = subprocess.check_output(['hyprctl', '-j', 'layers'], text=True)
                    if 'waybar' in layers.lower():
                        subprocess.run(['noctalia', 'msg', 'bar-hide'], check=True)
                        break
                    time.sleep(0.25)
                else:
                    raise RuntimeError('Waybar layer did not appear')
                child.wait()
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
                subprocess.run(['noctalia', 'msg', 'bar-show'], check=False)

if __name__ == '__main__':
    main()
