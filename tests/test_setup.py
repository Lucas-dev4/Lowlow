# Testes da TUI do "lw setup" (extras/setup_tui.py): tela de curses falsa, lw falso, nada é instalado.
# Uma lista só (módulos e, embaixo, as dependências): w/s e setas andam, e (ou Espaço) marca, t troca o editor,
# i instala em lote.
import curses
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'extras'))
import setup_tui  # noqa: E402
import ui  # noqa: E402

DOWN, UP, TAB, SPACE, ENTER = curses.KEY_DOWN, curses.KEY_UP, 9, ord(' '), 10
W, S, E, T = ord('w'), ord('s'), ord('e'), ord('t')


class Screen:
    """Uma tela de curses na memória: guarda as linhas desenhadas e entrega as teclas da lista."""
    def __init__(self, keys, size=(30, 140)):
        self.keys, self.size = list(keys), size
        self.erase()

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.rows = [' ' * self.size[1] for _ in range(self.size[0])]

    def addnstr(self, y, x, text, n, attr=0):
        text = text[:n]
        self.rows[y] = self.rows[y][:x] + text + self.rows[y][x + len(text):]

    def getch(self):
        return self.keys.pop(0) if self.keys else ord('q')

    def text(self):
        return '\n'.join(row.rstrip() for row in self.rows)


def dep(name, key, optional=False, found='', manual=''):
    return {'name': name, 'key': key, 'optional': optional, 'why': 'para ' + name, 'found': found,
            'package': '' if manual else key, 'aur': '', 'manual': manual}


class FakeLw:
    """Responde como o lw: dois módulos, dependências fixas; anota cada chamada."""
    def __init__(self):
        self.calls = []
        self.editor = 'neovim'
        self.notes = 'noctalia'
        self.modules = [{'id': 'system', 'name': 'SISTEMA', 'description': 'A base.', 'enabled': True, 'required': True},
                        {'id': 'music', 'name': 'MÚSICA', 'description': 'Toca músicas.', 'enabled': True, 'required': False}]
        self.deps = {'system': [dep('kitty', 'kitty', found='/usr/bin/kitty'), dep('matugen', 'matugen')],
                     'music': [dep('cliamp', '', manual='ver o README'), dep('pactl', 'libpulse'),
                               dep('cava', 'cava', optional=True), dep('gio', 'glib2', optional=True, found='/usr/bin/gio')]}

    def __call__(self, *argv):
        self.calls.append(argv)
        if argv[0] == 'editor':
            if argv[1] == 'set':
                self.editor = argv[2]
                self.deps['system'] = [dep('code' if self.editor == 'vscode' else 'nvim',
                                           'code' if self.editor == 'vscode' else 'neovim')]
            names = {'neovim': 'Neovim', 'vscode': 'VSCode'}
            return {'ok': True, 'data': {'editor': self.editor, 'name': names[self.editor],
                                         'choices': [{'id': k, 'name': v} for k, v in names.items()]}}
        if argv[0] == 'notifications':
            if argv[1] == 'set':
                self.notes = argv[2]
            names = {'lw': 'LW', 'noctalia': 'Noctalia'}
            return {'ok': True, 'data': {'daemon': self.notes, 'name': names[self.notes],
                                         'choices': [{'id': k, 'name': v} for k, v in names.items()]}}
        if argv[1] in ('enable', 'disable'):
            return {'ok': True, 'data': {'enabled': argv[1] == 'enable'}}
        picks = [argv[i + 1] for i, a in enumerate(argv) if a == '--pick']
        return {'ok': True, 'data': {
            'modules': [dict(m, dependencies=self.deps[m['id']]) for m in self.modules], 'packages': picks,
            'install': {'commands': [['sudo', 'pacman', '-S', '--needed', *picks]] if picks else [], 'blocked': []}}}


# As linhas da lista com o FakeLw: 0 SISTEMA, 1 kitty, 2 matugen, 3 MÚSICA, 4 cliamp, 5 pactl, 6 cava, 7 gio.
class Tui(unittest.TestCase):
    def setUp(self):
        for target in (patch.object(curses, 'has_colors', return_value=False), patch.object(ui, 'present'),
                       patch.dict(os.environ, {'RICE_NO_ANIMATIONS': '1'})):
            target.start()
            self.addCleanup(target.stop)
        self.lw = FakeLw()
        self.launched = []

    def run_keys(self, *keys, code=0, size=(30, 140)):
        self.screen = Screen(keys, size)
        def launch(screen, argv):
            self.launched.append(argv)
            return code
        self.setup = setup_tui.Setup(self.screen, run=self.lw, launch=launch)
        self.setup.loop()
        return self.screen.text()

    def test_one_list_with_each_module_and_its_dependencies_and_the_keys_at_the_bottom(self):
        text = self.run_keys()
        self.assertIn('+-- LW SETUP', text)
        rows = text.splitlines()
        first = next(i for i, r in enumerate(rows) if 'SISTEMA' in r)
        self.assertIn('> [x] SISTEMA      fixo — A base.', rows[first])
        self.assertIn('OK    kitty', rows[first + 1])
        self.assertIn('[x] falta matugen', rows[first + 2])
        self.assertIn('[x] MÚSICA', rows[first + 3])
        self.assertIn('falta cliamp · para cliamp · ver o README', rows[first + 4])
        self.assertIn('[x] falta pactl', rows[first + 5])
        self.assertIn('[ ] falta cava · opcional', rows[first + 6])
        self.assertIn('        OK    gio', rows[first + 7])  # instalada: sem caixa
        self.assertIn('Marcados (2): libpulse matugen', text)
        # O mapa das teclas fica na última linha útil, sempre.
        self.assertEqual(rows[-1].strip(), setup_tui.KEYS)
        self.assertNotIn('Tab', setup_tui.KEYS)
        self.assertEqual([c for c in self.lw.calls if c[0] == 'modules'], [('modules', 'batch')])

    def test_the_selected_line_takes_the_whole_width(self):
        drawn = []
        original = ui.text
        with patch.object(ui, 'text', lambda screen, y, x, value, attr=0: drawn.append((value, attr)) or original(screen, y, x, value, attr)):
            self.run_keys(S)
        # Um destaque por desenho: SISTEMA no primeiro, kitty depois do s.
        chosen = [value for value, attr in drawn if attr == ui.selected()]
        self.assertEqual([c.split()[1:3] for c in chosen], [['[x]', 'SISTEMA'], ['OK', 'kitty']])
        self.assertEqual({len(c) for c in chosen}, {140 - 4})  # o destaque vai até a moldura

    def test_w_s_and_the_arrows_move_and_wrap(self):
        self.assertIn('> [x] MÚSICA', self.run_keys(S, S, S))
        self.assertIn('> [x] MÚSICA', self.run_keys(DOWN, DOWN, DOWN))
        self.assertIn('>           OK    gio', self.run_keys(W))
        self.assertIn('>           OK    gio', self.run_keys(UP))
        self.assertIn('> [x] SISTEMA', self.run_keys(S, W))

    def test_e_marks_space_too_and_the_footer_shows_e(self):
        self.assertIn('[x] falta cava', self.run_keys(*[S] * 6, E))
        self.assertIn('[x] falta cava', self.run_keys(*[S] * 6, SPACE))
        self.assertIn('e marca/desmarca', setup_tui.KEYS)
        self.assertIn('t editor', setup_tui.KEYS)
        self.assertNotIn('Espaço', setup_tui.KEYS)
        self.assertFalse([c for c in self.lw.calls if c[0] == 'editor' and c[1] == 'set'])  # e não troca o editor

    def test_n_switches_who_shows_the_notifications(self):
        self.assertIn('NOTIFICAÇÕES  ( ) LW  (•) Noctalia', self.run_keys())
        screen = self.run_keys(ord('n'))
        self.assertIn(('notifications', 'set', 'lw'), self.lw.calls)
        self.assertIn('NOTIFICAÇÕES  (•) LW  ( ) Noctalia', screen)
        self.assertIn('[ OK ] notificações: LW', screen)
        self.assertIn('n notificações', setup_tui.KEYS)

    def test_tab_does_nothing(self):
        self.run_keys(TAB, TAB)
        self.assertEqual((self.setup.row, self.setup.marks), (0, {'libpulse', 'matugen'}))

    def test_space_on_the_system_says_it_is_fixed(self):
        text = self.run_keys(E)
        self.assertIn('SISTEMA é fixo', text)
        self.assertFalse([c for c in self.lw.calls if c[1] in ('enable', 'disable')])

    def test_space_on_a_module_turns_it_off_and_unmarks_its_deps_and_back_marks_the_required(self):
        text = self.run_keys(S, S, S, S, S, S, E, W, W, W, E)  # marca cava, depois desliga MÚSICA
        self.assertIn(('modules', 'disable', 'music'), self.lw.calls)
        self.assertIn('[ ] MÚSICA', text)
        self.assertEqual(self.setup.marks, {'matugen'})
        self.run_keys(S, S, S, SPACE, SPACE)
        self.assertIn(('modules', 'enable', 'music'), self.lw.calls)
        self.assertEqual(self.setup.marks, {'matugen', 'libpulse'})  # só as obrigatórias voltam

    def test_space_on_a_dependency_marks_and_unmarks_it(self):
        text = self.run_keys(*[S] * 6, E)
        self.assertIn('[x] falta cava', text)
        self.assertEqual(self.setup.marks, {'cava', 'libpulse', 'matugen'})
        self.run_keys(*[S] * 5, E)
        self.assertEqual(self.setup.marks, {'matugen'})

    def test_what_has_no_package_is_installed_or_conflicts_is_not_marked(self):
        self.assertIn('cliamp: ver o README', self.run_keys(*[S] * 4, E))
        self.assertIn('gio já está instalada', self.run_keys(W, E))
        self.lw.deps['music'].append(dict(dep('qs', 'quickshell'), conflict='noctalia-qs instalado, que conflita com quickshell'))
        text = self.run_keys(W, E)
        self.assertIn('conflito qs · noctalia-qs instalado', text)
        self.assertNotIn('[ ] conflito', text)
        self.assertIn('qs: noctalia-qs instalado', text)
        self.assertNotIn('quickshell', self.setup.marks)

    def test_i_installs_everything_marked_in_every_module_in_one_go(self):
        screens = []
        original = setup_tui.Setup.confirm
        def seen(this, plan):
            answer = original(this, plan)
            screens.append(this.screen.text())
            return answer
        with patch.object(setup_tui.Setup, 'confirm', seen):
            self.run_keys(*[S] * 6, E, ord('i'), S, ENTER)
        self.assertIn('3 pacotes: cava libpulse matugen', screens[0])
        self.assertIn('sudo pacman -S --needed cava libpulse matugen', screens[0])
        self.assertIn('O sudo pede a sua senha', screens[0])
        self.assertEqual(self.launched, [[sys.executable, str(setup_tui.RICE), 'modules', 'batch', '--pick', 'cava',
                                          '--pick', 'libpulse', '--pick', 'matugen', '--yes']])
        self.assertIn('[ OK ] instalado', self.screen.text())
        # Depois de instalar, a lista é lida de novo.
        self.assertEqual(sum(c == ('modules', 'batch') for c in self.lw.calls), 2)

    def test_cancel_is_the_default(self):
        self.run_keys(ord('i'), ENTER)
        self.assertEqual(self.launched, [])
        self.assertIn('instalação cancelada', self.screen.text())
        self.run_keys(ord('i'), ord('q'))
        self.assertEqual(self.launched, [])

    def test_nothing_marked_installs_nothing(self):
        text = self.run_keys(S, S, E, S, S, S, E, ord('i'))
        self.assertIn('nada marcado', text)
        self.assertEqual(self.launched, [])

    def test_a_failed_install_says_so(self):
        self.run_keys(ord('i'), S, ENTER, code=1)
        self.assertIn('[ FAIL ] a instalação saiu com 1', self.screen.text())

    def test_e_switches_the_editor_and_the_system_deps_follow(self):
        self.assertIn('EDITOR  (•) Neovim  ( ) VSCode', self.run_keys())
        text = self.run_keys(T)
        self.assertIn(('editor', 'set', 'vscode'), self.lw.calls)
        self.assertIn('( ) Neovim  (•) VSCode', text)
        self.assertIn('editor: VSCode', text)
        self.assertIn('[x] falta code', text)
        self.assertEqual(self.setup.marks, {'code', 'libpulse'})  # o matugen saiu da lista: desmarcado
        self.assertIn('(•) Neovim  ( ) VSCode', self.run_keys(T))
        self.assertEqual(self.lw.editor, 'neovim')

    def test_an_old_lw_without_editor_hides_the_line(self):
        self.lw.__class__ = type('Old', (FakeLw,), {'__call__': lambda self, *argv: {'ok': False, 'error': {'message': 'x'}}
                                                     if argv[0] == 'editor' else FakeLw.__call__(self, *argv)})
        text = self.run_keys(T)
        self.assertNotIn('EDITOR', text)
        self.assertIn('este lw não tem a escolha de editor', text)

    def test_a_small_terminal_scrolls_the_list(self):
        self.lw.deps['music'] = [dep(f'p{i}', f'p{i}') for i in range(30)]
        text = self.run_keys(*[S] * 28, size=(24, 100))
        self.assertIn('>       [x] falta p24', text)
        self.assertIn('de 34', text)
        self.assertIn(setup_tui.KEYS, text)


class RealLw(unittest.TestCase):
    """A TUI com o lw de verdade (PATH vazio: nada encontrado, nada rodado)."""
    def test_it_draws_from_lw_modules(self):
        with tempfile.TemporaryDirectory() as home, \
                patch.dict(os.environ, {'HOME': home, 'XDG_CONFIG_HOME': home + '/.config', 'PATH': home,
                                        'RICE_NO_ANIMATIONS': '1'}), \
                patch.object(curses, 'has_colors', return_value=False), patch.object(ui, 'present'):
            screen = Screen([], size=(80, 160))
            setup = setup_tui.Setup(screen, launch=None)
            music = next(i for i, (m, d) in enumerate(setup.lines) if m['id'] == 'music' and d is None)
            self.assertIn('quickshell', setup.marks)
            self.assertIn('libpulse', setup.marks)
            screen.keys = [S] * music + [SPACE]
            setup.loop()
            text = screen.text()
            self.assertIn('[ ] MÚSICA', text)
            self.assertNotIn('libpulse', setup.marks)
            self.assertIn('music = false', Path(home, '.config/lw/config.toml').read_text())

    def test_lw_setup_is_a_core_command(self):
        import cli
        self.assertIn('setup', cli.COMMANDS)
        self.assertNotIn('setup', cli.modules.owners())


if __name__ == '__main__':
    unittest.main()
