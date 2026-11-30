#!/usr/bin/env python3
# avisos.py — prévia rápida das notificações do rice: manda um exemplo de cada tipo pela sessão real,
# tira print do canto superior direito e abre a imagem no visualizador padrão.
#
#   python3 scripts/avisos.py              grava em $XDG_RUNTIME_DIR/lw-avisos.png e abre
#   python3 scripts/avisos.py ARQUIVO.png  grava onde você mandar e abre
#   python3 scripts/avisos.py --sem-abrir  só grava e imprime o caminho
#
# Vale para os dois servidores (lw setup: LW ou Noctalia), porque tudo passa pelo notify-send:
# terminal ✓ e ✗ (uma linha), lembrete crítico da agenda, download com corpo em markup e tempo.
# Leva uns 3 s e fecha o que abriu (CloseNotification); os exemplos ficam no histórico, com o
# app "teste" (o ✓/✗ com "terminal", como o lw-notify.fish manda).
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

WIDTH, HEIGHT = 460, 330       # o recorte do canto, em px

# (argumentos do notify-send): na ordem em que aparecem, de cima para baixo.
SAMPLES = [
    ['-a', 'terminal', '✓ sleep 11 · 11 s'],
    ['-a', 'terminal', '-u', 'critical', '✗ cmake --build build · 48 s (código 2)'],
    ['-a', 'teste', '-u', 'critical', 'Prova N2-2 de Cálculo (4,0)', 'ter 01/12 · 07:15 · em 10 min'],
    ['-a', 'teste', '-t', '8000', 'Download concluído', '<b>noctalia-v5.6.0.tar.gz</b> · 4,2 MB'],
]


def run(*args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def corner():
    """"X,Y LxA" do canto superior direito do monitor em foco, no formato do grim."""
    monitors = json.loads(run('hyprctl', 'monitors', '-j').stdout)
    m = next((m for m in monitors if m.get('focused')), monitors[0])
    return f"{m['x'] + m['width'] - WIDTH},{m['y']} {WIDTH}x{HEIGHT}"


def close(ids):
    for nid in ids:
        run('gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications',
            '--object-path', '/org/freedesktop/Notifications',
            '--method', 'org.freedesktop.Notifications.CloseNotification', nid)


def main(argv):
    open_after = '--sem-abrir' not in argv
    argv = [a for a in argv if a != '--sem-abrir']
    for tool in ('notify-send', 'gdbus', 'hyprctl', 'grim'):
        if not shutil.which(tool):
            print(f'avisos: falta o {tool}', file=sys.stderr)
            return 1
    out = Path(argv[1]) if len(argv) > 1 else Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))/'lw-avisos.png'
    region = corner()
    ids = []
    try:
        for sample in SAMPLES:
            ids.append(run('notify-send', '-p', *sample).stdout.strip())
            time.sleep(0.15)       # chegam na ordem da lista
        time.sleep(1.5)
        run('grim', '-g', region, str(out), check=True)
    finally:
        close(ids)
    print(out)
    if open_after:
        subprocess.Popen(['xdg-open', str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
