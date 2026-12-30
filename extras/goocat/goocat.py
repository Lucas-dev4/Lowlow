#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Abre o gato do Goo Shell na borda de baixo da tela (extras/goocat/README.md).

  goocat          abre (ou reabre) o gato preto
  goocat snow     o branco
  goocat awake    sem hora de dormir
  goocat show     mostra todas as brincadeiras em seguida e volta à rotina; ou só as que você disser:
                  goocat novelo · vagalume · corrida · chama · danca · comida · paozinho
  goocat stop     fecha
  goocat login    o que o autostart roda: respeita system.cat e não mexe num gato já aberto
"""
# goocat.py — launcher do hypr.js: confere os pacotes, garante um gato só e abre o gjs com o layer-shell.
# O gtk4-layer-shell precisa ser carregado antes do GTK, daí o LD_PRELOAD.
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import settings  # noqa: E402

LIB = Path('/usr/lib/libgtk4-layer-shell.so')
RUNNING = r'gjs -m .*/goocat/hypr\.js'
WORDS = {'snow', 'awake', 'stop', 'login', 'show',
         'novelo', 'vagalume', 'corrida', 'chama', 'danca', 'comida', 'paozinho'}      # as do SHOWS, no hypr.js


def lock(wait):
    """A trava de um gato só, que o gjs herda e solta ao fechar; None se outro a segura depois de `wait` segundos."""
    stream = open(Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))/'goocat.lock', 'w')
    end = time.monotonic()+wait
    while True:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.set_inheritable(stream.fileno(), True)
            return stream
        except BlockingIOError:
            if time.monotonic() >= end:
                return None
            time.sleep(0.05)


def main(argv):
    """Confere o pedido, fecha o gato antigo e vira o gjs."""
    if set(argv) - WORDS:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    login = 'login' in argv
    if login and settings.get('system', 'cat') != 'on':
        return 0
    if login and subprocess.run(['pgrep', '-f', RUNNING], stdout=subprocess.DEVNULL).returncode == 0:
        return 0
    if 'stop' not in argv and not (shutil.which('gjs') and LIB.exists()):
        print('goocat: faltam pacotes: sudo pacman -S --needed gjs gtk4-layer-shell', file=sys.stderr)
        return 1
    if not login:
        subprocess.run(['pkill', '-f', RUNNING])
    if 'stop' in argv:
        return 0
    held = lock(0 if login else 3)
    if held is None:            # outro goocat abriu ao mesmo tempo: fica o dele
        return 0
    env = dict(os.environ, LD_PRELOAD=str(LIB))
    env.setdefault('GSK_RENDERER', 'cairo')
    pause = max(1, settings.get('system', 'cat_pause'))
    os.execvpe('gjs', ['gjs', '-m', str(HERE/'hypr.js'), f'pause={pause}', *(a for a in argv if a != 'login')], env)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
