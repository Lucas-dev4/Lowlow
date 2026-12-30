#!/usr/bin/env python3
"""Instala o LowLow a partir deste repositório, tudo ou nada.

Sem --apply só lista o que mudaria. Com --apply confere cada arquivo novo, guarda
um backup que o scripts/restore.py desfaz, grava tudo e volta atrás se algo falhar.
Os caminhos saem para o usuário e a pasta atuais: não precisa existir /home/lucas.
"""
# install.py — instala o LowLow a partir deste repositório (python3 scripts/install.py [--apply|--check]).
# Sem --apply só mostra o que mudaria. Com --apply: valida cada arquivo, faz backup em backups/install-*,
# grava tudo e desfaz se algo falhar. Pacotes do sistema e a tela de login (sudo) ficam de fora.
import argparse
import configparser
import datetime
import getpass
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
STATE = HOME/'.local/state/rice-minimal/theme'

# Repository file -> installed path (relative to HOME). Copied as they are.
FILES = [
    ('config/hypr/rice-minimal.lua', '.config/hypr/config/rice-minimal.lua'),
    ('config/hypr/rice-integration.lua', '.config/hypr/config/rice-integration.lua'),
    ('config/hypr/rice-appearance.lua', '.config/hypr/config/rice-appearance.lua'),
    ('extras/theme/rice-adaptive-hypr.lua', '.config/hypr/config/rice-adaptive.lua'),
    ('config/fish/config.fish', '.config/fish/config.fish'),
    ('extras/theme/rice-adaptive.fish', '.config/fish/conf.d/rice-adaptive.fish'),
    ('config/fish/conf.d/zoxide.fish', '.config/fish/conf.d/zoxide.fish'),
    ('config/fish/conf.d/lw-notify.fish', '.config/fish/conf.d/lw-notify.fish'),
    ('config/fish/functions/y.fish', '.config/fish/functions/y.fish'),
    ('config/fish/functions/vim.fish', '.config/fish/functions/vim.fish'),
    ('config/fish/functions/fastfetch.fish', '.config/fish/functions/fastfetch.fish'),
    ('config/fastfetch/config.jsonc', '.config/fastfetch/config.jsonc'),
    ('config/nvim/init.lua', '.config/nvim/init.lua'),
    ('config/nvim/nvim-pack-lock.json', '.config/nvim/nvim-pack-lock.json'),
    ('config/yazi/yazi.toml', '.config/yazi/yazi.toml'),
    ('config/nemo/actions/rice-neovim.nemo_action', '.local/share/nemo/actions/rice-neovim.nemo_action'),
    ('config/autostart/rice-minimal.desktop', '.config/autostart/rice-minimal.desktop'),
    ('config/autostart/goocat.desktop', '.config/autostart/goocat.desktop'),
    ('config/noctalia/rice-bar.toml', '.config/noctalia/rice-bar.toml'),
    ('config/noctalia/rice-notifications.toml', '.config/noctalia/rice-notifications.toml'),
    # O autostart XDG vira a unidade app-rice\x2dminimal@autostart.service; o drop-in a reinicia se cair.
    ('config/systemd/lw-restart.conf', '.config/systemd/user/app-rice\\x2dminimal@autostart.service.d/lw-restart.conf'),
]
# Written once; the program rewrites them with the user's own preferences.
SEEDS = [('config/cliamp/config.toml', '.config/cliamp/config.toml')]
# `lw` is the name; `rice` stays so shortcuts and scripts keep working.
LAUNCHERS = [('lw', 'extras/rice.py'), ('rice', 'extras/rice.py'), ('supers', 'extras/supers/Supers'),
             ('wallpapers', 'extras/wallpapers/wallpaper_tui.py'), ('goocat', 'extras/goocat/goocat.py')]
HYPR_MODULES = ['rice-minimal', 'rice-integration', 'rice-adaptive', 'rice-appearance']
# Minimal, nearly monochrome themes that ship with the system (adwaita-icon-theme).
ICON_THEME = 'Adwaita'
CURSOR_THEME = 'Adwaita'
# Existing files where the themes are named: (file, [(pattern, replacement)]).
THEME_KEYS = [
    ('.config/uwsm/env', [(r'^export HYPRCURSOR_THEME=.*$', f'export HYPRCURSOR_THEME="{CURSOR_THEME}"'),
                          (r'^export XCURSOR_THEME=.*$', f'export XCURSOR_THEME="{CURSOR_THEME}"')]),
    ('.icons/default/index.theme', [(r'^Inherits=.*$', f'Inherits={CURSOR_THEME}')]),
    ('.local/share/icons/default/index.theme', [(r'^Inherits=.*$', f'Inherits={CURSOR_THEME}')]),
    ('.config/gtk-3.0/settings.ini', [(r'^gtk-icon-theme-name=.*$', f'gtk-icon-theme-name={ICON_THEME}'),
                                      (r'^gtk-cursor-theme-name=.*$', f'gtk-cursor-theme-name={CURSOR_THEME}')]),
    ('.config/gtk-4.0/settings.ini', [(r'^gtk-icon-theme-name=.*$', f'gtk-icon-theme-name={ICON_THEME}'),
                                      (r'^gtk-cursor-theme-name=.*$', f'gtk-cursor-theme-name={CURSOR_THEME}')]),
    ('.config/qt5ct/qt5ct.conf', [(r'^icon_theme=.*$', f'icon_theme={ICON_THEME}')]),
    ('.config/qt6ct/qt6ct.conf', [(r'^icon_theme=.*$', f'icon_theme={ICON_THEME}')]),
]
# As variáveis da NVIDIA do /etc/profile.d/Hyprland.sh (pacote cachyos-hypr-noctalia), com o mesmo teste,
# para a sessão não depender do pacote (docs/historico/sem-noctalia.md, S2). O uwsm lê este arquivo com sh.
UWSM_ENV = '.config/uwsm/env'
NVIDIA_ENV = ('# lw: variáveis da NVIDIA, as mesmas do /etc/profile.d/Hyprland.sh (cachyos-hypr-noctalia).\n'
              'if [ -d /sys/module/nvidia ] && [ ! -d /sys/module/i915 ] && [ ! -d /sys/module/amdgpu ]; then\n'
              '    export GBM_BACKEND=nvidia-drm\n'
              '    export EGL_PLATFORM=wayland\n'
              'fi\n')


def nvidia_env(text):
    """O env do uwsm com o bloco da NVIDIA no fim; igual se já houver um GBM_BACKEND fora de comentário."""
    if any('GBM_BACKEND' in line.split('#', 1)[0] for line in text.splitlines()):
        return text
    return (text.rstrip('\n')+'\n\n' if text.strip() else '')+NVIDIA_ENV


def render(text):
    # The repository records the author's paths; install them for this user and checkout.
    # A placeholder keeps the checkout path from being rewritten twice.
    """Troca os caminhos do autor (/home/lucas/...) pelos do usuário e da pasta atuais."""
    marker = '\0ROOT\0'
    # /home/lucas/lowlow é o clone do autor; o nome antigo (rice-minimal) continua aceito.
    return (text.replace('/home/lucas/lowlow', marker).replace('/home/lucas/Projetos/rice-minimal', marker)
            .replace('/home/lucas', str(HOME)).replace(marker, str(ROOT)))


def greeter(user=None):
    """greeter.toml do repositório com o usuário atual no lugar do do autor ([user] default)."""
    text = (ROOT/'config/greeter/greeter.toml').read_text()
    name = json.dumps(user or getpass.getuser())
    return re.sub(r'^(\[user\]\ndefault = ).*$', lambda m: m.group(1)+name, text, count=1, flags=re.M)


def read(path):
    """Conteúdo do arquivo, ou None se não existir."""
    return path.read_text() if path.exists() else None


def hook_installed(command):
    """True se o post_command do Waypaper já é o gancho do tema."""
    return 'extras/theme/theme.py' in command and command.rstrip().endswith(' wallpaper')


def wallpaper_folder():
    """A pasta dos wallpapers do LW: system.wallpapers da config (padrão xdg:PICTURES/Wallpapers)."""
    sys.path.insert(0, str(ROOT/'extras'))
    import settings
    return Path(settings.get('system', 'wallpapers'))


def waypaper(target):
    """Only the hook belongs to the rice; every other Waypaper value is the user's."""
    folder = wallpaper_folder()
    source = render((ROOT/'config/waypaper/config.ini').read_text())
    # A pasta (e a imagem nela) vêm da config do LW, não do ~/Imagens do autor.
    source = re.sub(r'^folder = .*$', lambda _: f'folder = {folder}', source, count=1, flags=re.M)
    source = re.sub(r'^wallpaper = .*/', lambda _: f'wallpaper = {folder}/', source, count=1, flags=re.M)
    if not target.exists():
        return source
    expected, current = (configparser.ConfigParser(interpolation=None) for _ in range(2))
    for parser in (expected, current):
        parser.optionxform = str
    expected.read_string(source)
    current.read(target)
    changed = False
    for section in expected.sections():
        if not current.has_section(section):
            current.add_section(section)
        for key, value in expected.items(section):
            actual = current.get(section, key, fallback=None)
            if actual is None or (key == 'post_command' and not hook_installed(actual)):
                current.set(section, key, value)
                changed = True
    if not changed:
        return None
    text = io.StringIO()
    current.write(text)
    return text.getvalue()


def plan():
    """Every pending change as {target: (text, mode)}; empty when installed."""
    files = {}
    for source, target in FILES:
        files[HOME/target] = (render((ROOT/source).read_text()), 0o644)
    for source, target in SEEDS:
        if not (HOME/target).exists():
            files[HOME/target] = ((ROOT/source).read_text(), 0o644)
    kitty = render((ROOT/'config/kitty/kitty.conf').read_text()).rstrip('\n')
    # Depois das cores do wallpaper: o que o LW grava em TERMINAL (ausente, o kitty só ignora).
    files[HOME/'.config/kitty/kitty.conf'] = (kitty+f'\n\ninclude {STATE}/current/kitty.conf\n'
                                              f'include {HOME}/.config/lw/terminal/kitty.conf\n', 0o644)
    text = waypaper(HOME/'.config/waypaper/config.ini')
    if text is not None:
        files[HOME/'.config/waypaper/config.ini'] = (text, 0o644)
    for name, entry in LAUNCHERS:
        files[HOME/'.local/bin'/name] = ('#!/bin/sh\nexec /usr/bin/python3 '+shlex.quote(str(ROOT/entry))+' "$@"\n', 0o755)
    hypr = HOME/'.config/hypr/hyprland.lua'
    if hypr.exists():
        text = hypr.read_text()
        for module in HYPR_MODULES:
            line = f'require("config.{module}")'
            if line not in text:
                text = text.rstrip('\n')+f'\n\n{line}\n'
        files[hypr] = (text, 0o644)
    for qt in ('qt5ct', 'qt6ct'):
        path = HOME/f'.config/{qt}/{qt}.conf'
        if path.exists():
            # Noctalia regenerates this palette on every theme change.
            text = re.sub(r'^color_scheme_path=.*$', f'color_scheme_path={HOME}/.config/{qt}/colors/noctalia.conf',
                          path.read_text(), flags=re.M)
            files[path] = (text, 0o644)
    for relative, rules in THEME_KEYS:
        path = HOME/relative
        if path.exists():
            text = files[path][0] if path in files else path.read_text()
            for pattern, replacement in rules:
                text = re.sub(pattern, lambda _: replacement, text, flags=re.M)
            files[path] = (text, path.stat().st_mode & 0o777)
    env = HOME/UWSM_ENV
    text, mode = files.get(env) or (read(env) or '', env.stat().st_mode & 0o777 if env.exists() else 0o644)
    files[env] = (nvidia_env(text), mode)
    return {path: (text, mode) for path, (text, mode) in files.items()
            if read(path) != text or (path.stat().st_mode & 0o777) != mode}


def noctalia_validate(path, text):
    """A config do Noctalia inteira, com este arquivo novo, numa pasta temporária (como o lockscreen.py).
    O `noctalia config validate` sai com 0 mesmo com chave errada; qualquer WARN também recusa."""
    if not shutil.which('noctalia'):
        return
    with tempfile.TemporaryDirectory(prefix='rice-noctalia-validate-') as folder:
        for source in path.parent.glob('*.toml'):
            if source.name != path.name:
                shutil.copy2(source, Path(folder)/source.name)
        (Path(folder)/path.name).write_text(text)
        result = subprocess.run(['noctalia', 'config', 'validate', folder], capture_output=True, text=True)
    output = (result.stdout+result.stderr).strip()
    if result.returncode != 0 or 'WARN' in output:
        raise ValueError(f'Noctalia recusou {path.name}: {output}')


def validate(path, text):
    """Reject a broken file before anything is written."""
    suffix = path.suffix
    if path.parent == HOME/'.config/noctalia' and suffix == '.toml':
        tomllib.loads(text)
        noctalia_validate(path, text)
    elif path == HOME/UWSM_ENV:
        subprocess.run(['sh', '-n'], input=text, check=True, capture_output=True, text=True)
    elif suffix == '.toml':
        tomllib.loads(text)
    elif suffix == '.json':
        json.loads(text)
    elif suffix == '.ini':
        configparser.ConfigParser(interpolation=None).read_string(text)
    elif suffix in ('.lua', '.fish'):
        with tempfile.NamedTemporaryFile('w', suffix=suffix) as stream:
            stream.write(text)
            stream.flush()
            subprocess.run(['luac', '-p', stream.name] if suffix == '.lua' else ['fish', '-n', stream.name],
                           check=True, capture_output=True, text=True)


def apply(changes, backups=ROOT/'backups'):
    """Valida tudo, faz o backup e grava; em caso de erro devolve os arquivos originais."""
    for path, (text, _) in changes.items():
        validate(path, text)
    backup = backups/('install-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True)
    manifest = []
    for path in changes:
        saved = None
        if path.exists():
            saved = backup/'home'/path.relative_to(HOME)
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, saved, follow_symlinks=False)
        manifest.append({'path': str(path), 'backup': str(saved) if saved else None})
    # The manifest exists before the first write, so a crash is always restorable.
    (backup/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    written = []
    try:
        for path, (text, mode) in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix='.rice-', dir=path.parent)
            try:
                with os.fdopen(handle, 'w') as stream:
                    stream.write(text)
                os.chmod(temporary, mode)
                os.replace(temporary, path)
            finally:
                Path(temporary).unlink(missing_ok=True)
            written.append(path)
    except Exception:
        for item in manifest:
            path = Path(item['path'])
            if path in written:
                if item['backup']:
                    shutil.copy2(item['backup'], path, follow_symlinks=False)
                else:
                    path.unlink(missing_ok=True)
        raise
    return backup


WAYBAR_UNIT = 'app-rice\\x2dminimal@autostart.service'


def start_waybar(run=subprocess.run, spawn=subprocess.Popen):
    """Sobe o supervisor da Waybar (scripts/session.py) já nesta sessão, sem esperar o próximo login.
    O install desliga a barra do Noctalia (rice-bar.toml), e o autostart XDG só sobe o supervisor no login.
    Fora do Hyprland ou sem a waybar, não faz nada. A trava do session.py impede dois supervisores."""
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        return 'AVISO  Waybar: fora de uma sessão do Hyprland; ela sobe no próximo login'
    if not shutil.which('waybar'):
        return 'AVISO  Waybar não instalada: sem ela a sessão fica sem barra (sudo pacman -S --needed waybar)'
    try:
        if run(['systemctl', '--user', 'start', WAYBAR_UNIT], capture_output=True, text=True).returncode == 0:
            return 'OK  Waybar (supervisor no systemd)'
    except OSError:
        pass
    spawn([sys.executable, str(ROOT/'scripts/session.py')], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
          stderr=subprocess.DEVNULL, start_new_session=True, cwd=ROOT)
    return 'OK  Waybar (supervisor aberto à parte)'


def post_install():
    """Publish the palette and bring the running session up to date (best effort)."""
    steps = []
    def run(label, args):
        """Roda um passo pós-instalação e anota OK/AVISO (com o motivo: o hyprctl, por exemplo, escreve
        o erro no stdout e sai com 7)."""
        result = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
        reason = (result.stdout+result.stderr).strip().splitlines()
        steps.append(f"OK  {label}" if result.returncode == 0 else
                     f"AVISO  {label}" + (f": {reason[0]}" if reason else f" (saiu com {result.returncode})"))
    run('arquivos do tema', [sys.executable, str(ROOT/'extras/theme/theme.py'), 'cached'])
    # O rice-bar.toml (barra do Noctalia desligada) vale no Noctalia que já está rodando.
    run('Noctalia relê a config', ['noctalia', 'msg', 'config-reload'])
    run('unidades do systemd do usuário', ['systemctl', '--user', 'daemon-reload'])
    palette = HOME/'.config/noctalia/palettes/RiceMinimal.json'
    if not palette.exists() and (STATE/'current/noctalia.json').exists():
        palette.parent.mkdir(parents=True, exist_ok=True)
        palette.write_text((STATE/'current/noctalia.json').read_text())
        steps.append('OK  paleta RiceMinimal do Noctalia')
    folder = wallpaper_folder()
    if not folder.exists() and str(folder) in (read(HOME/'.config/waypaper/config.ini') or ''):
        folder.mkdir(parents=True)
        steps.append('OK  pasta dos wallpapers criada: '+str(folder).replace(str(HOME), '~'))
    run('tema de ícones (GNOME/GTK4)', ['gsettings', 'set', 'org.gnome.desktop.interface', 'icon-theme', ICON_THEME])
    run('tema do cursor (GNOME/GTK4)', ['gsettings', 'set', 'org.gnome.desktop.interface', 'cursor-theme', CURSOR_THEME])
    if shutil.which('nemo'):
        # Nemo: preferências do rice, Kitty como terminal e padrão para abrir pastas.
        result = subprocess.run(['dconf', 'load', '/org/nemo/'], input=(ROOT/'config/nemo/nemo.dconf').read_text(),
                                capture_output=True, text=True)
        steps.append(f"{'OK' if result.returncode == 0 else 'AVISO'}  preferências do Nemo")
        run('Nemo abre o terminal no Kitty', ['gsettings', 'set', 'org.cinnamon.desktop.default-applications.terminal', 'exec', 'kitty'])
        run('Nemo abre as pastas', ['xdg-mime', 'default', 'nemo.desktop', 'inode/directory'])
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        run('cursor nesta sessão', ['hyprctl', 'setcursor', CURSOR_THEME, os.environ.get('XCURSOR_SIZE', '24')])
        run('sessão atual sincronizada', [sys.executable, str(ROOT/'extras/rice.py'), 'sync', '--json'])
    # Por último: o sync acima não pode encontrar a barra no meio da subida.
    steps.append(start_waybar())
    return steps


class Ajuda(argparse.RawDescriptionHelpFormatter):
    """A ajuda do argparse com 'uso:' no lugar de 'usage:'."""
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix='uso: ')


def main():
    """Mostra o plano; com --apply instala, com --check só diz se falta algo (código de saída 1)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=Ajuda, add_help=False)
    parser._optionals.title = 'opções'
    parser.add_argument('-h', '--help', action='help', help='mostra esta ajuda e sai')
    parser.add_argument('--apply', action='store_true', help='grava as mudanças (sem ele, só lista)')
    parser.add_argument('--check', action='store_true', help='sai com 1 se faltar instalar algo')
    parser.add_argument('--greeter', action='store_true', help='mostra o greeter.toml do usuário atual e sai')
    parser.add_argument('--waybar', action='store_true', help='só sobe a Waybar nesta sessão, se ela não estiver no ar')
    args = parser.parse_args()
    if args.greeter:
        sys.stdout.write(greeter())
        return 0
    if args.waybar:
        print(start_waybar())
        return 0
    changes = plan()
    for path in changes:
        print(('novo     ' if not path.exists() else 'muda     ')+str(path).replace(str(HOME), '~'))
    if not changes:
        print('Já está tudo instalado; nada a mudar.')
    if args.check:
        return 1 if changes else 0
    if not args.apply:
        if changes:
            print('\nRode de novo com --apply para instalar. Antes ele faz um backup.')
        return 0
    if changes:
        backup = apply(changes)
        print('\nBackup:', backup.relative_to(ROOT))
        print('Para desfazer: python3 scripts/restore.py', backup.relative_to(ROOT), '--apply')
    for line in post_install():
        print(line)
    print('\nFica de fora (precisa de sudo): pacotes (Nemo: sudo pacman -S nemo nemo-fileroller cinnamon-translations) e a tela de login.')
    print('Tela de login para este usuário: python3 scripts/install.py --greeter | '
          'sudo install -m 644 /dev/stdin /var/lib/noctalia-greeter/greeter.toml')
    return 0


if __name__ == '__main__':
    sys.exit(main())
