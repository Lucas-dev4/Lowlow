#!/usr/bin/env python3
# avisos.py — prévia rápida dos avisos do rice: mostra cada tipo na tela de verdade, tira print do
# canto superior direito e junta tudo numa imagem só, que abre no visualizador padrão.
#
#   python3 scripts/avisos.py              grava em $XDG_RUNTIME_DIR/lw-avisos.png e abre
#   python3 scripts/avisos.py ARQUIVO.png  grava onde você mandar e abre
#   python3 scripts/avisos.py --sem-abrir  só grava e imprime o caminho
#
# Em cima: toasts do Noctalia (normal e crítico, como os lembretes da agenda), com a config de
# config/noctalia/rice-notifications.toml. Embaixo: o toast do terminal (gui/toast.qml, ✓ e ✗).
# Usa a sessão real (Noctalia, Hyprland, grim) e leva uns 5 s; fecha tudo o que abriu. Os dois
# toasts de teste do Noctalia ficam no histórico de notificações, com o app "teste".
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TOAST = ROOT/'gui/toast.qml'
WIDTH, HEIGHT = 460, 230       # o recorte do canto, em px


def run(*args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def corner():
    """"X,Y LxA" do canto superior direito do monitor em foco, no formato do grim."""
    monitors = json.loads(run('hyprctl', 'monitors', '-j').stdout)
    m = next((m for m in monitors if m.get('focused')), monitors[0])
    return f"{m['x'] + m['width'] - WIDTH},{m['y']} {WIDTH}x{HEIGHT}"


def shot(region, path):
    run('grim', '-g', region, str(path), check=True)


def main(argv):
    open_after = '--sem-abrir' not in argv
    argv = [a for a in argv if a != '--sem-abrir']
    for tool in ('notify-send', 'noctalia', 'hyprctl', 'grim', 'qs'):
        if not shutil.which(tool):
            print(f'avisos: falta o {tool}', file=sys.stderr)
            return 1
    if run('noctalia', 'msg', 'notification-dnd-status').stdout.strip() == 'on':
        print('avisos: o "não perturbe" está ligado; desligue com: noctalia msg notification-dnd-toggle',
              file=sys.stderr)
        return 1
    out = Path(argv[1]) if len(argv) > 1 else Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))/'lw-avisos.png'
    region = corner()
    with tempfile.TemporaryDirectory(prefix='lw-avisos-') as tmp:
        tmp = Path(tmp)
        # 1) Noctalia: normal e crítico.
        run('noctalia', 'msg', 'notification-clear-active')
        run('notify-send', '-a', 'teste', '-i', 'x-office-calendar-symbolic', 'Projetos / livre',
            'seg 30/11 · 19:30 · em 10 min')
        run('notify-send', '-a', 'teste', '-i', 'x-office-calendar-symbolic', '-u', 'critical', 'Prova N2-2 de Cálculo (4,0)',
            'ter 01/12 · 07:15 · em 10 min')
        time.sleep(1.2)
        shot(region, tmp/'noctalia.png')
        run('noctalia', 'msg', 'notification-clear-active')
        # 2) Toast do terminal: ✓ e ✗, empilhados.
        toasts = []
        for slot, (kind, text) in enumerate((('ok', 'sleep 11 · 11 s'),
                                             ('erro', 'cmake --build build · 48 s (código 2)'))):
            env = dict(os.environ, LW_TOAST_TEXT=text, LW_TOAST_KIND=kind, LW_TOAST_SLOT=str(slot))
            toasts.append(subprocess.Popen(['qs', '-p', str(TOAST)], env=env,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(1.5)
        try:
            shot(region, tmp/'terminal.png')
        finally:
            for p in toasts:
                p.terminate()
        # 3) Uma imagem só (com o ImageMagick); sem ele, ficam as duas separadas.
        if shutil.which('magick'):
            run('magick', str(tmp/'noctalia.png'), str(tmp/'terminal.png'), '-background', '#101010',
                '-splice', '0x6', '-append', str(out), check=True)
            images = [out]
        else:
            images = [out.with_name(out.stem + '-noctalia.png'), out.with_name(out.stem + '-terminal.png')]
            shutil.copy(tmp/'noctalia.png', images[0])
            shutil.copy(tmp/'terminal.png', images[1])
    for image in images:
        print(image)
        if open_after:
            subprocess.Popen(['xdg-open', str(image)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
