"""The installer renders paths, never clobbers user files and is transactional."""
# Testes do scripts/install.py: plano, caminhos trocados para outro usuário, backup e desfazer.
import configparser
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
install = load('rice_install', ROOT/'scripts/install.py')
sys.path.insert(0, str(ROOT/'scripts'))
session = load('rice_session', ROOT/'scripts/session.py')
restore = load('rice_restore', ROOT/'scripts/restore.py')


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)/'bob'
        self.home.mkdir()
        for name, value in (('HOME', self.home), ('STATE', self.home/'.local/state/rice-minimal/theme')):
            patcher = patch.object(install, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_fresh_home_gets_every_file_with_its_own_paths(self):
        changes = install.plan()
        targets = {str(p.relative_to(self.home)) for p in changes}
        for _, target in install.FILES + install.SEEDS:
            self.assertIn(target, targets)
        self.assertIn('.local/bin/rice', targets)
        integration = changes[self.home/'.config/hypr/config/rice-integration.lua'][0]
        self.assertIn(f'{self.home}/.local/bin/lw gui', integration)
        self.assertNotIn('/home/lucas/.local', integration)
        self.assertIn(str(ROOT), changes[self.home/'.local/bin/rice'][0])
        # As cores do wallpaper e, por cima delas, o que o LW grava em TERMINAL.
        last = changes[self.home/'.config/kitty/kitty.conf'][0].rstrip().splitlines()[-2:]
        self.assertTrue(last[0].endswith('/current/kitty.conf'))
        self.assertEqual(last[1], f'include {self.home}/.config/lw/terminal/kitty.conf')

    def test_checkout_path_is_not_rewritten_twice(self):
        with patch.object(install, 'ROOT', Path('/home/lucas/lowlow')):
            self.assertEqual(install.render('/home/lucas/lowlow/x /home/lucas/y'),
                             f'/home/lucas/lowlow/x {self.home}/y')

    def test_the_checkout_folder_name_does_not_matter(self):
        # O repositório é achado pela própria localização; o nome antigo também é reescrito.
        with patch.object(install, 'ROOT', Path('/srv/qualquer-nome')):
            self.assertEqual(install.render('/home/lucas/lowlow/a /home/lucas/Projetos/rice-minimal/b'),
                             '/srv/qualquer-nome/a /srv/qualquer-nome/b')

    def test_apply_is_idempotent_and_keeps_user_seeds(self):
        install.apply(install.plan(), backups=self.home/'backups')
        seed = self.home/'.config/cliamp/config.toml'
        seed.write_text('theme = "mine"\n')
        self.assertEqual(install.plan(), {})
        self.assertEqual(seed.read_text(), 'theme = "mine"\n')

    def test_theme_names_change_only_their_own_lines(self):
        env = self.home/'.config/uwsm/env'
        env.parent.mkdir(parents=True)
        env.write_text('export EDITOR=nvim\nexport XCURSOR_THEME="Bibata"\nexport XCURSOR_SIZE=24\n')
        env.chmod(0o600)
        qt = self.home/'.config/qt6ct/qt6ct.conf'
        qt.parent.mkdir(parents=True)
        qt.write_text('[Appearance]\ncolor_scheme_path=/x/noctalia.conf\nicon_theme=breeze\nstyle=Fusion\n')
        changes = install.plan()
        self.assertEqual(changes[env], ('export EDITOR=nvim\nexport XCURSOR_THEME="Adwaita"\nexport XCURSOR_SIZE=24\n\n'
                                        + install.NVIDIA_ENV, 0o600))
        self.assertIn('icon_theme=Adwaita\nstyle=Fusion', changes[qt][0])
        self.assertNotIn(self.home/'.config/gtk-3.0/settings.ini', changes)  # absent files are not created

    def test_uwsm_env_gets_the_nvidia_block_once_and_keeps_the_users_own(self):
        env = self.home/'.config/uwsm/env'
        self.assertEqual(install.plan()[env], (install.NVIDIA_ENV, 0o644))  # sem arquivo: só o bloco
        env.parent.mkdir(parents=True)
        env.write_text('export EDITOR=nvim\n# export GBM_BACKEND=nvidia-drm # comentado não conta\n')
        text = install.plan()[env][0]
        self.assertEqual(text, 'export EDITOR=nvim\n# export GBM_BACKEND=nvidia-drm # comentado não conta\n\n'+install.NVIDIA_ENV)
        self.assertIn('[ -d /sys/module/nvidia ] && [ ! -d /sys/module/i915 ] && [ ! -d /sys/module/amdgpu ]', text)
        install.apply(install.plan(), backups=self.home/'backups')
        self.assertEqual((env.read_text().count('GBM_BACKEND=nvidia-drm'), env.read_text().count('EGL_PLATFORM=wayland')), (2, 1))
        self.assertNotIn(env, install.plan())
        env.write_text('export GBM_BACKEND=meu\n')
        self.assertNotIn(env, install.plan())  # o GBM_BACKEND do usuário fica como está

    def test_broken_uwsm_env_stops_before_any_write(self):
        env = self.home/'.config/uwsm/env'
        with self.assertRaises(Exception):
            install.validate(env, 'if [ -d /x ]; then\n  export A=1\n')
        install.validate(env, install.NVIDIA_ENV)

    def test_noctalia_bar_is_turned_off_by_its_own_file(self):
        bar = self.home/'.config/noctalia/rice-bar.toml'
        text = install.plan()[bar][0]
        self.assertIn('[bar.default]\nenabled = false\n', text)
        install.apply({bar: install.plan()[bar]}, backups=self.home/'backups')
        self.assertNotIn(bar, install.plan())

    def test_noctalia_warning_stops_the_write(self):
        bar = self.home/'.config/noctalia/rice-bar.toml'
        bar.parent.mkdir(parents=True)
        (bar.parent/'config.toml').write_text('[bar.default]\nposition = "top"\n')
        seen = []
        def run(args, **kwargs):
            seen.append(sorted(p.name for p in Path(args[-1]).iterdir()))
            out = 'WARN  rice-bar.toml:2:1: bar.default.enabld: unknown setting\n\n✓ Config is valid (1 warning(s))'
            return type('P', (), {'returncode': 0, 'stdout': out, 'stderr': ''})()
        with patch.object(install.shutil, 'which', return_value='/usr/bin/noctalia'), patch.object(install.subprocess, 'run', side_effect=run):
            with self.assertRaises(ValueError):
                install.apply({bar: ('[bar.default]\nenabld = false\n', 0o644)}, backups=self.home/'backups')
        self.assertEqual(seen, [['config.toml', 'rice-bar.toml']])  # a config inteira, numa pasta à parte
        self.assertFalse(bar.exists())
        self.assertFalse((self.home/'backups').exists())

    def test_hyprland_requires_are_added_once(self):
        hypr = self.home/'.config/hypr/hyprland.lua'
        hypr.parent.mkdir(parents=True)
        hypr.write_text('require("config.binds")\nrequire("config.rice-minimal")\n')
        text = install.plan()[hypr][0]
        self.assertEqual(text.count('require("config.rice-minimal")'), 1)
        for module in install.HYPR_MODULES:
            self.assertIn(f'require("config.{module}")', text)

    def test_waypaper_keeps_the_user_settings_and_only_fixes_the_hook(self):
        config = self.home/'.config/waypaper/config.ini'
        config.parent.mkdir(parents=True)
        config.write_text('[Settings]\nfolder = ~/Imagens\nwallpaper = ~/mine.png\nnumber_of_columns = 3\npost_command = swww img $wallpaper\n'
                          'backend = none\nfill = fill\nsort = name\ncolor = #111111\nshow_hidden = False\nshow_gifs_only = False\n')
        result = configparser.ConfigParser(interpolation=None)
        result.read_string(install.waypaper(config))
        self.assertTrue(install.hook_installed(result['Settings']['post_command']))
        self.assertEqual((result['Settings']['wallpaper'], result['Settings']['number_of_columns']), ('~/mine.png', '3'))
        config.write_text(config.read_text().replace('swww img $wallpaper', f'/usr/bin/python3 {ROOT}/extras/theme/theme.py wallpaper'))
        self.assertIsNone(install.waypaper(config))

    def test_a_new_waypaper_gets_the_wallpapers_folder_of_the_user_dirs(self):
        with patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config')}):
            (self.home/'.config').mkdir()
            (self.home/'.config/user-dirs.dirs').write_text('XDG_PICTURES_DIR="$HOME/Fotos"\n')
            result = configparser.ConfigParser(interpolation=None)
            result.read_string(install.waypaper(self.home/'.config/waypaper/config.ini'))
            self.assertEqual(result['Settings']['folder'], f'{self.home}/Fotos/Wallpapers')
            self.assertEqual(result['Settings']['wallpaper'], f'{self.home}/Fotos/Wallpapers/default-wallpaper.png')
            # A config do LW manda mais que o user-dirs.
            (self.home/'.config/lw').mkdir()
            (self.home/'.config/lw/config.toml').write_text('[system]\nwallpapers = "~/W"\n')
            result.read_string(install.waypaper(self.home/'.config/waypaper/config.ini'))
            self.assertEqual(result['Settings']['folder'], f'{self.home}/W')

    def test_the_waybar_comes_back_in_this_session(self):
        calls = []
        run = lambda argv, **_: calls.append(argv) or type('R', (), {'returncode': 0})()
        spawn = lambda argv, **kw: calls.append(('spawn', argv, kw['start_new_session']))
        with patch.dict(os.environ, {'HYPRLAND_INSTANCE_SIGNATURE': 'x'}), patch.object(install.shutil, 'which', lambda _: '/usr/bin/waybar'):
            self.assertIn('OK', install.start_waybar(run, spawn))
            self.assertEqual(calls, [['systemctl', '--user', 'start', 'app-rice\\x2dminimal@autostart.service']])
            # Sem a unidade (systemd sem o gerador do autostart), o supervisor sobe à parte.
            calls.clear()
            install.start_waybar(lambda argv, **_: type('R', (), {'returncode': 5})(), spawn)
            self.assertEqual(calls, [('spawn', [sys.executable, str(ROOT/'scripts/session.py')], True)])
        with patch.dict(os.environ, {'HYPRLAND_INSTANCE_SIGNATURE': 'x'}), patch.object(install.shutil, 'which', lambda _: None):
            self.assertIn('pacman -S --needed waybar', install.start_waybar(run, spawn))
        with patch.dict(os.environ, {}, clear=True):
            calls.clear()
            self.assertIn('próximo login', install.start_waybar(run, spawn))
            self.assertEqual(calls, [])
        # E é o último passo do post_install, depois do sync que mexe nas cores.
        source = Path(install.__file__).read_text()
        body = source[source.index('def post_install'):source.index('class Ajuda')]
        self.assertTrue(body.rstrip().endswith('steps.append(start_waybar())\n    return steps'))

    def test_invalid_file_stops_everything_before_any_write(self):
        broken = {self.home/'.config/nvim/init.lua': ('if then end end', 0o644),
                  self.home/'.config/yazi/yazi.toml': ('[ok]\n', 0o644)}
        with self.assertRaises(Exception):
            install.apply(broken, backups=self.home/'backups')
        self.assertFalse((self.home/'.config/yazi/yazi.toml').exists())
        self.assertFalse((self.home/'backups').exists())

    def test_failed_write_rolls_back_and_backup_restores(self):
        kitty = self.home/'.config/kitty/kitty.conf'
        kitty.parent.mkdir(parents=True)
        kitty.write_text('mine\n')
        changes = {kitty: ('new kitty\n', 0o644), self.home/'.config/yazi/yazi.toml': ('[mgr]\n', 0o644)}
        real = os.replace
        calls = []
        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 2:
                raise OSError('disk full')
            return real(src, dst)
        with patch.object(install.os, 'replace', side_effect=flaky), self.assertRaises(OSError):
            install.apply(changes, backups=self.home/'backups')
        self.assertEqual(kitty.read_text(), 'mine\n')
        self.assertFalse((self.home/'.config/yazi/yazi.toml').exists())
        backup = install.apply(changes, backups=self.home/'backups')
        self.assertEqual(kitty.read_text(), 'new kitty\n')
        restore.restore(backup, home=self.home, reload=False)
        self.assertEqual(kitty.read_text(), 'mine\n')
        self.assertFalse((self.home/'.config/yazi/yazi.toml').exists())

    def test_waybar_gets_the_paths_of_this_home(self):
        with patch.object(session.install, 'HOME', self.home):
            config, style = session.waybar_files(self.home/'run/lw-waybar')
        for path in (config, style):
            self.assertNotIn('/home/lucas/', path.read_text().replace(str(ROOT), ''))
        self.assertIn(f'{ROOT}/extras/lwbar.py', config.read_text())
        self.assertIn(f'{self.home}/.local/bin/cliamp toggle', config.read_text())
        self.assertIn(f'{self.home}/.local/state/rice-minimal/theme/current/colors.css', style.read_text())

    def test_fish_puts_local_bin_in_path_without_cachyos(self):
        import shutil, subprocess
        if not shutil.which('fish'):
            self.skipTest('sem fish')
        (self.home/'.local/bin').mkdir(parents=True)
        # Sem a config do CachyOS (Arch puro): só a do repositório.
        text = '\n'.join(l for l in (ROOT/'config/fish/config.fish').read_text().splitlines() if 'cachyos-config' not in l)
        config = self.home/'config.fish'
        config.write_text(text+'\n')
        env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home/'.config'),
                   XDG_DATA_HOME=str(self.home/'.local/share'), PATH='/usr/bin:/bin')
        done = subprocess.run(['fish', '--no-config', '-c', f'source {config}; string join \\n $PATH'],
                              env=env, capture_output=True, text=True)
        self.assertIn(str(self.home/'.local/bin'), done.stdout.split(), done.stderr)

    def test_session_restarts_waybar_when_it_exits(self):
        starts, pauses, now = [], [], [0]
        lives = [1, 1, 1, 100, 1]  # segundos no ar a cada vez; a quarta ficou de pé (zera a pausa)
        def start():
            starts.append(1)
            class Child:
                def wait(self):
                    now[0] += lives[len(starts)-1]
                    return 1
            return Child()
        with patch('sys.stderr'):
            session.supervise(start, lambda: len(starts) >= len(lives), pause=pauses.append, clock=lambda: now[0])
        self.assertEqual(len(starts), 5)
        self.assertEqual(pauses, [1, 2, 4, 1])
        # Quedas seguidas: a pausa dobra até 30 s e para aí.
        pauses.clear()
        count = []
        class Quick:
            def wait(self):
                return 1
        with patch('sys.stderr'):
            session.supervise(lambda: count.append(1) or Quick(), lambda: len(count) > 7, pause=pauses.append, clock=lambda: 0)
        self.assertEqual(pauses, [1, 2, 4, 8, 16, 30, 30])

    def test_session_waits_for_a_waybar_opened_by_hand_and_takes_over(self):
        others = [True, True, False]  # uma Waybar de fora no ar por duas olhadas
        starts, pauses = [], []
        class Child:
            def wait(self):
                return 0
        with patch('sys.stderr'):
            session.supervise(lambda: starts.append(1) or Child(), lambda: len(starts) >= 1, pause=pauses.append,
                              clock=lambda: 0, busy=lambda: others.pop(0) if others else False)
        self.assertEqual((len(starts), pauses), (1, [1]))  # viu duas vezes, esperou uma, subiu a sua

    def keyring(self, locked, alias='o "/org/freedesktop/secrets/collection/Chaveiro"'):
        """Roda wait_keyring com um chaveiro falso; devolve (abriu, chamadas, pausas)."""
        now, calls, pauses = [0], [], []
        def ask(*arguments):
            calls.append(arguments)
            if 'ReadAlias' in arguments:
                return alias
            if 'Locked' in arguments:
                return locked.pop(0) if len(locked) > 1 else locked[0]
        def pause(seconds):
            pauses.append(seconds)
            now[0] += seconds
        return session.wait_keyring(lambda: False, pause, ask=ask, clock=lambda: now[0]), calls, pauses

    def test_monthly_wallpaper_waits_for_the_keyring(self):
        opened, calls, pauses = self.keyring(['b true', 'b true', 'b false'])
        self.assertEqual((opened, len(pauses)), (True, 2))
        # Um pedido só, e nunca o Prompt (que abriria a janela de senha).
        self.assertEqual(sum('Unlock' in c for c in calls), 1)
        self.assertFalse(any('Prompt' in c for c in calls))
        self.assertEqual(self.keyring(['b false'], alias='o "/"')[0], True)

    def test_monthly_wallpaper_gives_up_when_the_keyring_stays_locked(self):
        opened, _, pauses = self.keyring(['b true'])
        self.assertEqual((opened, sum(pauses)), (False, session.KEYRING_LIMIT))
        self.assertFalse(self.keyring(['b false'], alias=None)[0])   # sem resposta
        with patch.object(session, 'wait_keyring', return_value=False), patch.object(session.subprocess, 'run') as run:
            session.monthly_wallpaper(lambda: False, lambda s: None)
        run.assert_not_called()

    def test_the_supervisor_unit_restarts_when_it_fails(self):
        target = dict(install.FILES)['config/systemd/lw-restart.conf']
        self.assertEqual(target, '.config/systemd/user/app-rice\\x2dminimal@autostart.service.d/lw-restart.conf')
        text = (ROOT/'config/systemd/lw-restart.conf').read_text()
        self.assertIn('[Service]\nRestart=on-failure\n', text)
        self.assertIn('Exec=/usr/bin/python3 /home/lucas/lowlow/scripts/session.py',
                      (ROOT/'config/autostart/rice-minimal.desktop').read_text())

    def test_the_noctalia_bar_is_never_a_fallback(self):
        for path in ('scripts/session.py', 'extras/theme/theme.py'):
            text = (ROOT/path).read_text()
            self.assertNotIn('bar-hide', text, path)
            self.assertNotIn('bar-show', text, path)

    def test_greeter_suggests_the_current_user(self):
        import tomllib
        with patch.object(install.getpass, 'getuser', lambda: 'teste'):
            text = install.greeter()
        self.assertEqual(tomllib.loads(text)['user']['default'], 'teste')
        self.assertEqual(tomllib.loads(text)['session']['default'], 'Hyprland (uwsm-managed)')

    def test_greeter_restorer_has_no_fixed_user(self):
        import subprocess
        script = ROOT/'scripts/restore_greeter.sh'
        self.assertNotIn('lucas', script.read_text())
        # "id" falso diz root; sem SUDO_USER (ou com um usuário inexistente) para antes de mexer em algo.
        fake = self.home/'bin'
        fake.mkdir()
        (fake/'id').write_text('#!/bin/sh\necho 0\n')
        (fake/'id').chmod(0o755)
        env = dict(os.environ, PATH=f'{fake}:{os.environ["PATH"]}')
        env.pop('SUDO_USER', None)
        done = subprocess.run(['sh', str(script)], env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('nada foi alterado', done.stderr)
        done = subprocess.run(['sh', str(script)], env=dict(env, SUDO_USER='ninguem-lw-xyz'), capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('ninguem-lw-xyz sem pasta pessoal', done.stderr)

    def test_live_system_has_nothing_pending(self):
        if os.environ.get('LW_SKIP_LIVE') == '1':
            self.skipTest('LW_SKIP_LIVE=1: não compara o repositório com o ~/.config real')
        real = Path.home()/'.config/hypr/hyprland.lua'
        if not real.exists():
            self.skipTest('no live installation')
        with patch.object(install, 'HOME', Path.home()), patch.object(install, 'STATE', Path.home()/'.local/state/rice-minimal/theme'):
            self.assertEqual(install.plan(), {})


if __name__ == '__main__':
    unittest.main()
