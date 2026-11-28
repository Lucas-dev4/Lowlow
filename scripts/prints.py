#!/usr/bin/env python3
# prints.py — gera os prints das telas principais do LW para o README (docs/prints/*.png).
# Abre o gui/ no Quickshell sem tela (QT_QPA_PLATFORM=offscreen), num HOME e num
# XDG_RUNTIME_DIR temporários, com dados inventados: wallpapers gerados, jogos de mentira e um
# cliamp falso tocando uma faixa que não existe. Não encosta na sessão, no som, no cliamp real
# nem no ~/.config de verdade; só lê a paleta atual do Noctalia (as cores do print).
#
#   python3 scripts/prints.py              grava em docs/prints/
#   python3 scripts/prints.py PASTA        grava em outra pasta
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PALETTE = Path.home()/'.config/noctalia/palettes/RiceMinimal.json'
WIDTH, HEIGHT = 1440, 900

# (seção, tela, arquivo): as telas que aparecem no README.
SHOTS = [
    ('system', 0, 'sistema-wallpapers.png'),
    ('music', 0, 'musica-tocando.png'),
    ('music', 2, 'musica-equalizador.png'),
    ('games', 0, 'jogos-biblioteca.png'),
    ('games', 1, 'jogos-backlog.png'),
    ('games', 2, 'jogos-desempenho.png'),
    # (…, (ação, argumento)): uma ação do gancho antes do print (aqui, a aba de TERMINAL).
    ('terminal', 0, 'terminal-kitty.png'),
    ('terminal', 0, 'terminal-janelas.png', ('terminalTab', '6')),
    ('devices', 0, 'dispositivos.png'),
    ('devices', 0, 'dispositivos-bluetooth.png', ('devicesTab', '1')),
    ('devices', 0, 'dispositivos-hardware.png', ('devicesTab', '2')),
    ('send', 0, 'enviar.png', ('sendFiles', '1:{home}/Vídeos/viagem.mp4')),
    # IA: o ollama falso dos testes segura a resposta (fake:hold) para PROCESSOS mostrar a fila, e solta depois.
    ('ai', 1, 'ia-processos.png', ('fake:hold', ''), ('aiAsk', 'por que a waybar não sobe depois do reload?')),
    ('ai', 0, 'ia-chat.png', ('fake:go', '')),
    ('menus', 0, 'menus-secao.png'),
    ('ai', 2, 'ia-modelos.png'),
]

# IA: a resposta inventada do ollama falso (tests/test_cli_json.py).
AI_REPLY = ["No log anexado: \"style.css:42: unknown property 'gap'\". O GTK3 não tem gap; ",
            "a Waybar sai com erro antes de desenhar.\n\nTroque por margem no módulo:\n",
            "```\nsed -i 's/^\\(\\s*\\)gap: 6px;/\\1margin: 0 3px;/' ~/.config/waybar/style.css\n```\n"]

# DISPOSITIVOS: impressora, áudio, monitor, pendrive, Bluetooth e hardware inventados (programas falsos).
DEVICES = {
    'lpstat': '''case "$*" in
-p) echo "printer Impressora_Exemplo is idle.  enabled since Thu";;
-d) echo "system default destination: Impressora_Exemplo";;
-v) echo "device for Impressora_Exemplo: usb://Exemplo/Impressora";;
esac''',
    'pactl': '''case "$*" in
"-f json list sinks") echo '[{"name":"saida.exemplo","description":"Caixa de som (P2)","sample_specification":"s32le 2ch 48000Hz","volume":{"l":{"value_percent":"40%"}},"properties":{"device.bus":"pci"}},{"name":"fone.exemplo","description":"Headset USB","sample_specification":"s16le 2ch 48000Hz","volume":{"l":{"value_percent":"55%"}},"properties":{"device.bus":"usb"}}]';;
"-f json list sources") echo '[{"name":"mic.exemplo","description":"Microfone do headset","sample_specification":"s16le 1ch 48000Hz","volume":{"m":{"value_percent":"80%"}},"properties":{"device.bus":"usb"}}]';;
get-default-sink) echo saida.exemplo;;
get-default-source) echo mic.exemplo;;
*) exit 1;;
esac''',
    'hyprctl': '''[ "$*" = "monitors -j" ] || exit 1
echo '[{"name":"HDMI-A-1","make":"Exemplo","model":"Monitor 24","width":1920,"height":1080,"refreshRate":74.97,"x":0,"y":0,"scale":1.0,"focused":true,"dpmsStatus":true,"disabled":false}]' ''',
    'lsblk': '''echo '{"blockdevices":[{"name":"nvme0n1","path":"/dev/nvme0n1","type":"disk","rm":false,"hotplug":false,"tran":"nvme","size":1000204886016,"model":"SSD de Exemplo","serial":"EXEMPLO123","rota":false,"children":[{"name":"nvme0n1p2","type":"part","mountpoints":["/"],"fssize":990000000000,"fsused":412000000000,"fsavail":578000000000}]},{"name":"sdc","path":"/dev/sdc","type":"disk","rm":true,"hotplug":true,"tran":"usb","size":32000000000,"model":"Pendrive","vendor":"Exemplo","children":[{"name":"sdc1","path":"/dev/sdc1","type":"part","fstype":"exfat","label":"PEN","mountpoints":["/run/media/voce/PEN"],"fsavail":21400000000}]}]}' ''',
    'bluetoothctl': '''case "$*" in
devices) echo "Device AC:80:0A:00:00:01 Fone de exemplo"; echo "Device E4:17:D8:00:00:02 Controle de exemplo";;
show) printf "Controller 00:00:00:00:00:00 pc\\n\\tAlias: pc\\n\\tPowered: yes\\n";;
"info AC:80:0A:00:00:01") printf "\\tAlias: Fone de exemplo\\n\\tIcon: audio-headset\\n\\tPaired: yes\\n\\tTrusted: yes\\n\\tConnected: yes\\n\\tBattery Percentage: 0x46 (70)\\n";;
"info E4:17:D8:00:00:02") printf "\\tAlias: Controle de exemplo\\n\\tIcon: input-gaming\\n\\tPaired: yes\\n\\tConnected: no\\n";;
esac''',
    'lscpu': '''echo '{"lscpu":[{"field":"CPU(s):","data":"12"},{"field":"Model name:","data":"CPU de Exemplo 6 núcleos","children":[{"field":"Core(s) per socket:","data":"6"},{"field":"Socket(s):","data":"1"},{"field":"CPU max MHz:","data":"4400.0000"},{"field":"CPU min MHz:","data":"800.0000"},{"field":"L3 cache:","data":"32 MiB (1 instance)"}]}]}' ''',
    'lspci': '''printf "Slot:\\t01:00.0\\nClass:\\tVGA compatible controller\\nVendor:\\tExemplo\\nDevice:\\tGPU 8 GB\\nDriver:\\tamdgpu\\n"''',
    'sysbench': 'exit 0',
}

# ENVIAR: um celular no KDE Connect e um rsync que para no meio (programas falsos).
SEND = {
    'kdeconnect-cli': '''[ "$*" = "--list-available --id-name-only" ] && echo "abc123 Celular de exemplo"; exit 0''',
    'rsync': '''printf "       1,000  35%%   12.40MB/s    0:00:20\\r"; sleep 20''',
}

# O cliamp falso: sempre tocando a mesma faixa inventada, com o EQ num preset.
CLIAMP = '''#!{python}
import json, os, sys, time
args = sys.argv[1:]
track = {{'path': {song!r}, 'title': 'Faixa de Exemplo', 'artist': 'Artista Inventado', 'album': 'Álbum de Teste'}}
state = {{'state': 'playing', 'playlist_revision': 1, 'duration': 214, 'position': 81, 'volume': 0,
          'seekable': True, 'shuffle': False, 'repeat': 'off', 'speed': 1,
          'eq_preset': 'Rock', 'eq_bands': [4, 3, 1, -1, -2, 0, 2, 3, 4, 4], 'track': track}}
if args[:1] == ['--daemon']:
    time.sleep(60)
elif args[:2] == ['remote', 'events']:
    print(json.dumps({{'event': 'runtime.state', 'data': state}}), flush=True)
    window = os.getppid()
    while os.getppid() == window: time.sleep(0.2)
elif args[:2] == ['remote', 'call']:
    op = args[2]
    result = {{}}
    if op == 'queue.list':
        names = ['Faixa de Exemplo', 'Outra Faixa', 'Terceira Faixa', 'Mais Uma', 'A Última']
        result = {{'tracks': [dict(track, title=n, path=track['path'].replace('a.mp3', f'{{i}}.mp3'))
                              for i, n in enumerate(names)], 'total': len(names)}}
    elif op == 'runtime.snapshot':
        result = {{'snapshot': state}}
    print(json.dumps({{'ok': True, 'result': result}}))
'''

# Jogos inventados: títulos que não existem, horas e sessões para o DESEMPENHO ter o que mostrar.
GAMES = [
    ('Cavernas de Sal', 'playing', 31.5, 60),
    ('Rota Nove', 'done', 18.2, 100),
    ('Pequeno Farol', 'want', 0, 0),
    ('Lua de Ferro', 'want', 0, 0),
    ('Jardim Quadrado', 'done', 7.4, 100),
    ('Deriva', 'dropped', 2.1, 15),
    ('Torre do Relógio', 'playing', 12.0, 35),
    ('Neve Baixa', 'want', 0, 0),
]


def fake_home(home):
    """Monta o HOME de mentira: programas falsos, wallpapers, jogos e a config do LW."""
    bin_dir = home/'bin'
    for name in ('bin', 'run', '.config/lw', '.config/waypaper', 'Músicas', 'Imagens/Wallpapers', 'Jogos'):
        (home/name).mkdir(parents=True, exist_ok=True)
    (home/'run').chmod(0o700)
    # Nada daqui chega ao som, ao Noctalia nem ao Hyprland.
    for name in ('pactl', 'wpctl', 'noctalia', 'cava', 'playerctl', 'ffprobe', 'hyprctl', 'waypaper', 'notify-send'):
        (bin_dir/name).write_text('#!/bin/sh\nexit 1\n')
        (bin_dir/name).chmod(0o755)
    for name, body in {**DEVICES, **SEND}.items():
        (bin_dir/name).write_text('#!/bin/sh\n' + body + '\n')
        (bin_dir/name).chmod(0o755)
    # HARDWARE: um histórico inventado do teste de CPU.
    (home/'.local/share/lw').mkdir(parents=True, exist_ok=True)
    now = int(time.time())
    (home/'.local/share/lw/hardware.json').write_text(json.dumps({'tests': {'cpu': [
        {'at': now - (5 - i) * 86400 * 3, 'value': v, 'unit': 'eventos/s'} for i, v in enumerate([17650.2, 17712.8, 17590.4, 17801.1])]}}))
    # HARDWARE: o registro do smartd de um NVMe saudável (o -A do smartd), numa pasta da config.
    (home/'smartd').mkdir()
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    (home/'smartd/SSD_de_Exemplo-EXEMPLO123.nvme.csv').write_text(
        f'{stamp}\tcritical-warning;0;\ttemperature;311;\tavailable-spare;100;\tavailable-spare-threshold;10;'
        '\tpercentage-used;3;\tmedia-errors;0;\tpower-on-hours;2140;\n')
    song = home/'Músicas/a.mp3'
    song.write_text('')
    (bin_dir/'cliamp').write_text(CLIAMP.format(python=sys.executable, song=str(song)))
    (bin_dir/'cliamp').chmod(0o755)
    (home/'.config/lw/config.toml').write_text('[system]\nfullscreen = true\n\n[modules]\nsend = true\nai = true\nmenus = true\n\n'
                                               f'[devices]\nsmartd_dir = "{home}/smartd"\n\n'
                                               '[send.destinations]\n"Pasta da casa" = "pasta:~/Casa"\n'
                                               '"Servidor de exemplo" = "rsync:servidor:/srv/entrada"\n')
    # ENVIAR: a pasta da casa, um vídeo para mandar e uma foto que chegou do celular.
    for name in ('Casa', 'Vídeos', 'Downloads/Recebidos', '.config/kdeconnect/abc123/kdeconnect_share'):
        (home/name).mkdir(parents=True, exist_ok=True)
    (home/'Vídeos/viagem.mp4').write_bytes(b'0' * 2000000)
    (home/'Downloads/Recebidos/IMG_2041.jpg').write_bytes(b'0' * 4200000)
    (home/'.config/kdeconnect/trusted_devices').write_text('[abc123]\nname=Celular de exemplo\n')
    (home/'.config/kdeconnect/abc123/kdeconnect_share/config').write_text(f'[General]\nincoming_path="{home}/Downloads/Recebidos"\n')
    # TERMINAL: a saudação fastfetch na prévia e um ajuste de janela já gravado.
    (home/'.config/lw/terminal').mkdir(parents=True)
    (home/'.config/lw/terminal/escolhas.json').write_text(json.dumps({'greet.mode': 'fastfetch', 'hypr.gaps_in': 8, 'hypr.gaps_out': 14}))
    walls = home/'Imagens/Wallpapers'
    (home/'.config/waypaper/config.ini').write_text(f'[Settings]\nfolder = {walls}\nbackend = none\n')
    wallpapers(walls)
    games(home)
    shutil.copy(PALETTE, home/'palette.json') if PALETTE.exists() else None
    # A tela offscreen: sem ela a janela fica com 1×1 px.
    (home/'telas.json').write_text(json.dumps({'screens': [{'name': 'LW', 'x': 0, 'y': 0, 'width': WIDTH, 'height': HEIGHT,
                                                           'logicalDpi': 96, 'logicalBaseDpi': 96, 'dpr': 1}]}))
    return bin_dir


def wallpapers(folder):
    """Seis wallpapers gerados: degradês em tons diferentes (precisa do Pillow)."""
    try:
        from PIL import Image
    except ImportError:
        return
    tones = [((18, 24, 38), (70, 90, 140)), ((30, 18, 22), (150, 70, 60)), ((14, 28, 22), (60, 130, 90)),
             ((26, 22, 34), (120, 90, 160)), ((20, 20, 20), (110, 110, 110)), ((34, 28, 16), (170, 130, 60))]
    for i, (a, b) in enumerate(tones):
        image = Image.new('RGB', (640, 360))
        for y in range(360):
            t = y / 359
            image.paste(tuple(int(a[c] + (b[c] - a[c]) * t) for c in range(3)), (0, y, 640, y + 1))
        image.save(folder/f'degrade-{i + 1}.png')


def games(home):
    """O games.json de mentira, com um executável vazio para cada jogo (o scan não os marca sumidos)."""
    now = int(time.time())
    out = []
    for i, (title, status, hours, progress) in enumerate(GAMES):
        exe = home/'Jogos'/f'jogo{i}.exe'
        exe.write_text('')
        sessions, left = [], hours * 3600
        day = 0
        while left > 0:
            length = min(left, 5400)
            start = now - (day * 2 + 1) * 86400
            sessions.append({'start': int(start), 'end': int(start + length)})
            left -= length
            day += 1
        game = {'id': f'wine:exemplo{i}', 'title': title, 'source': 'wine', 'exe': str(exe),
                'launch': f'wine {exe}', 'cover': '', 'status': status, 'hours': hours, 'progress': progress,
                'est_hours': max(25, round(hours * 1.6)), 'fav': i == 0, 'order': i, 'sessions': sessions, 'notes': '',
                'last_played': sessions[0]['end'] if sessions else None, 'missing': False, 'proton': False}
        if status == 'done':
            game['done_at'] = now - (i + 2) * 86400
        out.append(game)
    data = home/'.local/share/lw'
    data.mkdir(parents=True, exist_ok=True)
    (data/'games.json').write_text(json.dumps({'games': out, 'scanned_at': now}, ensure_ascii=False))


# MENUS: o processo dos menus (gui/menus.qml) num HOME à parte, sem servidor de notificações (LW_MENUS_NOTIFY=0)
# e com o histórico já escrito. Os programas do painel são falsos; nada encosta no som, na rede ou no D-Bus.
MENUS_FAKES = {
    'nmcli': '''case "$*" in "-t -f WIFI radio") echo disabled;; "-t -f TYPE,STATE,CONNECTION device") echo "ethernet:connected:Cabo";; esac''',
    'bluetoothctl': '''case "$*" in show) printf "Controller\\n\\tPowered: yes\\n";; "devices Connected") echo "Device AC:80 Fone de exemplo";; esac''',
    'wpctl': '''case "$*" in *SOURCE*) echo "Volume: 0.80";; *SINK*) echo "Volume: 0.55";; esac''',
    'brightnessctl': 'echo "backlight,backlight,336,70%,480"',
    'pactl': """case "$*" in "-f json list sinks") echo '[{"name":"p2","description":"Caixa de som (P2)"},{"name":"usb","description":"Headset USB"}]';; get-default-sink) echo p2;; esac""",
    'playerctl': '''printf "Playing\\tEstrela Cadente\\t\\t34000000\\t100000000\\n"''',
    'hyprctl': 'exit 1', 'busctl': 'exit 1',
}
MENUS_APPS = [('kitty', 'terminal', 'kitty'), ('Firefox', 'navegador', 'firefox'), ('Nemo', 'arquivos (janela)', 'nemo'),
              ('Neovim', 'editor', 'nvim'), ('Steam', 'jogos', 'steam'), ('OBS Studio', 'gravar tela', 'obs')]
MENUS_SHOTS = [('launcher', 'fi', 'menus-lancador.png'), ('panel', '', 'menus-painel.png'), ('center', '', 'menus-central.png')]


def menus_shots(target):
    """Os prints do lançador, do painel e da central (o processo dos menus, não a janela do LW)."""
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        for name in ('run', 'bin', '.config/lw', 'share/applications', '.local/share/lw/menus'):
            (home/name).mkdir(parents=True, exist_ok=True)
        (home/'run').chmod(0o700)
        (home/'.config/lw/config.toml').write_text('[modules]\nmenus = true\n')
        for name, about, cmd in MENUS_APPS:
            (home/f'share/applications/{cmd}.desktop').write_text(
                f'[Desktop Entry]\nType=Application\nName={name}\nGenericName={about}\nExec={cmd}\n')
        for name, body in MENUS_FAKES.items():
            (home/'bin'/name).write_text('#!/bin/sh\n' + body + '\n')
            (home/'bin'/name).chmod(0o755)
        now = time.time()
        history = [('JOGOS', 'Download do Centuries terminou', 'Demo · 1,2 GB', 1, 600),
                   ('lw doctor', 'Bateria do fone em 10%', 'Fone de exemplo vai desligar logo', 2, 1500),
                   ('cliamp', 'Tocando agora', 'Vento Norte · ~/Músicas', 1, 3000)]
        (home/'.local/share/lw/menus/notificacoes.json').write_text(json.dumps(
            [{'key': str(i), 'id': i, 'app': a, 'summary': s, 'body': b, 'urgency': u, 'time': now - ago}
             for i, (a, s, b, u, ago) in enumerate(history)], ensure_ascii=False))
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('LW_', 'RICE_', 'HYPRLAND_', 'XDG_')) and k not in ('WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS')}
        env.update(HOME=str(home), USER='voce', LOGNAME='voce', XDG_CONFIG_HOME=str(home/'.config'), XDG_RUNTIME_DIR=str(home/'run'),
                   XDG_DATA_DIRS=str(home/'share'), PATH=f'{home/"bin"}:{os.environ["PATH"]}', QT_QPA_PLATFORM='offscreen',
                   LW_MENUS_NOTIFY='0', LW_MENUS_BACKDROP='1', RICE_GUI_MOTION='0')
        if PALETTE.exists():
            env['RICE_GUI_PALETTE'] = str(PALETTE)
        log = open(home/'qs.log', 'w')
        qs = subprocess.Popen(['qs', '-p', str(ROOT/'gui/menus.qml')], env=env, stdout=log, stderr=subprocess.STDOUT)

        def ipc(*args):
            return subprocess.run(['qs', 'ipc', '--pid', str(qs.pid), 'call', 'menus', *args], env=env,
                                  capture_output=True, text=True, timeout=10).stdout.strip()

        try:
            end = time.time() + 20
            while time.time() < end and ipc('ping') != 'pong':
                time.sleep(0.2)
            for part, typed, name in MENUS_SHOTS:
                ipc('toggle', part)
                if typed:
                    ipc('act', 'type', typed)
                time.sleep(2.5)
                path = target/name
                path.unlink(missing_ok=True)
                ipc('shot', str(path))
                end = time.time() + 10
                while time.time() < end and not path.exists():
                    time.sleep(0.2)
                print(('ok   ' if path.exists() else 'falhou ') + str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path))
        finally:
            qs.kill()
            qs.wait()
            log.close()


def main(argv):
    target = Path(argv[1]) if len(argv) > 1 else ROOT/'docs/prints'
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        bin_dir = fake_home(home)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('LW_', 'RICE_', 'HYPRLAND_', 'XDG_')) and k not in ('WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS')}
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(home/'.config'), XDG_RUNTIME_DIR=str(home/'run'),
                   PATH=f'{bin_dir}:{os.environ["PATH"]}', RICE_CLIAMP=str(bin_dir/'cliamp'),
                   RICE_MUSIC_VOLUME='cliamp', RICE_GUI_MOTION='0', QT_QPA_PLATFORM=f'offscreen:configfile={home/"telas.json"}')
        if (home/'palette.json').exists():
            env['RICE_GUI_PALETTE'] = str(home/'palette.json')
        sys.path.insert(0, str(ROOT/'tests'))
        from test_cli_json import FakeOllama
        ollama = FakeOllama()
        ollama.reply = AI_REPLY
        with open(home/'.config/lw/config.toml', 'a') as conf:
            conf.write(f'\n[ai]\nurl = "{ollama.url}"\n')
        log = open(home/'qs.log', 'w')
        qs = subprocess.Popen(['qs', '-p', str(ROOT/'gui')], env=dict(env, LW_START_GROUP='system'),
                              stdout=log, stderr=subprocess.STDOUT)

        def ipc(*args):
            # Sempre pelo PID desta janela: nunca alcança um LW aberto na sessão.
            return subprocess.run(['qs', 'ipc', '--pid', str(qs.pid), 'call', 'lw', *args], env=env,
                                  capture_output=True, text=True, timeout=10).stdout.strip()

        try:
            end = time.time() + 20
            while time.time() < end and not ipc('state').startswith('{'):
                time.sleep(0.2)
            for section, index, name, *act in SHOTS:
                ipc('go', section)
                ipc('open', str(index))
                for op, arg in act:
                    time.sleep(1)
                    if op == 'fake:hold':
                        ollama.hold.clear()
                    elif op == 'fake:go':
                        ollama.hold.set()
                    else:
                        ipc('act', op, arg.replace('{home}', str(home)))
                time.sleep(3)
                path = target/name
                path.unlink(missing_ok=True)
                ipc('shot', str(path))
                end = time.time() + 10
                while time.time() < end and not path.exists():
                    time.sleep(0.2)
                print(('ok   ' if path.exists() else 'falhou ') + str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path))
        finally:
            qs.kill()
            qs.wait()
            log.close()
            ollama.close()
    menus_shots(target)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
