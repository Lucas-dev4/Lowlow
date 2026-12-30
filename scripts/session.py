#!/usr/bin/env python3
"""Supervise Waybar: start it once per session and restart it whenever it exits."""
# session.py — a Waybar do LW. A barra do Noctalia fica desligada de vez (config/noctalia/rice-bar.toml),
# então não há barra de reserva: se a Waybar cair, este supervisor só a sobe de novo.
# Quem o sobe é o autostart XDG (config/autostart/rice-minimal.desktop, unidade app-rice\x2dminimal@autostart
# do systemd); o drop-in config/systemd/lw-restart.conf o sobe de novo se ele mesmo cair.
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from waybar_ipc import compatible_environment
import install

ROOT = Path(__file__).resolve().parents[1]
# Pausa antes de subir de novo: 1 s, dobrando a cada queda seguida, até 30 s.
# Se a Waybar ficou no ar 60 s ou mais, a queda seguinte volta a esperar 1 s.
RESTART_FIRST, RESTART_MAX, HEALTHY = 1, 30, 60
# De quanto em quanto tempo o servidor de notificações escolhido no lw setup é conferido.
NOTIFICATIONS_EVERY = 15
# Quanto o wallpaper do mês espera o chaveiro abrir; depois disso, fica para o próximo login.
KEYRING_EVERY, KEYRING_LIMIT = 2, 600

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

def supervise(start, stopping, pause=time.sleep, clock=time.monotonic, busy=lambda: False):
    """Roda start() (um Popen) e, quando ele sai sem stopping(), espera e roda de novo.
    Com outra Waybar no ar (busy(), ex.: uma aberta na mão), espera ela sair e assume."""
    delay = RESTART_FIRST
    while not stopping():
        if busy():
            print('lw: já há uma Waybar rodando; esta sobe quando ela sair', file=sys.stderr, flush=True)
            while busy() and not stopping():
                pause(1)
            continue
        began = clock()
        code = start().wait()
        if stopping():
            return
        if clock() - began >= HEALTHY:
            delay = RESTART_FIRST
        print(f'lw: a Waybar saiu (código {code}); sobe de novo em {delay} s', file=sys.stderr, flush=True)
        pause(delay)
        delay = min(delay * 2, RESTART_MAX)

def keep_notifications(stopping, pause, every=NOTIFICATIONS_EVERY):
    """Deixa as notificações com quem o lw setup escolheu (lw notifications apply): no modo LW sobe o
    gui/notifications.qml e, se ele cair, sobe de novo na próxima volta."""
    while not stopping():
        try:
            subprocess.run([sys.executable, str(ROOT/'extras/rice.py'), 'notifications', 'apply', '--json'],
                           capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
        pause(every)

def secrets(*arguments):
    """Uma chamada ao chaveiro (org.freedesktop.secrets) pelo busctl; None se ele não respondeu."""
    try:
        done = subprocess.run(['busctl', '--user', '--timeout=5', *arguments],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None

def wait_keyring(stopping, pause, ask=secrets, clock=time.monotonic):
    """Espera o chaveiro padrão ficar aberto (a senha pedida logo depois do login). True se abriu.
    Só olha o estado: nunca pede, lê nem guarda senha."""
    service = ('org.freedesktop.secrets', '/org/freedesktop/secrets')
    end = clock() + KEYRING_LIMIT
    tried = False
    while not stopping() and clock() < end:
        alias = ask('call', *service, 'org.freedesktop.Secret.Service', 'ReadAlias', 's', 'default')
        if alias == 'o "/"':
            return True     # não há chaveiro padrão: não há segunda senha para esperar
        if alias:
            path = alias.split('"')[1]
            if not tried:
                # Um chaveiro sem senha abre só com este pedido; com senha, nada aparece na tela
                # (a janela só viria com o Prompt, que ninguém chama aqui).
                tried = True
                ask('call', *service, 'org.freedesktop.Secret.Service', 'Unlock', 'ao', '1', path)
            if ask('get-property', service[0], path, 'org.freedesktop.Secret.Collection', 'Locked') == 'b false':
                return True
        pause(KEYRING_EVERY)
    return False

def monthly_wallpaper(stopping, pause):
    """Depois do chaveiro aberto, pede o wallpaper do mês (lw wallpaper monthly decide se é hora)."""
    if not wait_keyring(stopping, pause):
        return
    try:
        done = subprocess.run([sys.executable, str(ROOT/'extras/rice.py'), 'wallpaper', 'monthly', '--json'],
                              capture_output=True, text=True, timeout=180)
        if done.returncode:
            print('lw: o wallpaper do mês falhou: '+(done.stdout or done.stderr).strip(), file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f'lw: o wallpaper do mês falhou: {exc}', file=sys.stderr, flush=True)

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
                threading.Thread(target=keep_notifications, args=(lambda: bool(stopped), pause), daemon=True).start()
                threading.Thread(target=monthly_wallpaper, args=(lambda: bool(stopped), pause), daemon=True).start()
                def busy():
                    return subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', 'waybar'], capture_output=True).returncode == 0
                supervise(start, lambda: bool(stopped), pause, busy=busy)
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
