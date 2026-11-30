"""lw setup: escolher os módulos e instalar o que falta, para quem acabou de baixar o LW."""
# setup_tui.py — a TUI do "lw setup", em curses, com as peças de ui.py (mesma moldura e destaque do "lw").
# Uma tela só: uma lista com cada módulo e, embaixo dele, as dependências. w/s (ou as setas) andam,
# e (ou Espaço) marca/desmarca a linha: num módulo, liga ou desliga (SISTEMA é fixo) e marca ou desmarca as
# obrigatórias que faltam; numa dependência, marca ou desmarca o pacote. i instala tudo o que está marcado
# de uma vez (um sudo pacman e um paru/yay), t troca o editor entre Neovim e VSCode e n troca quem mostra
# as notificações (o LW ou o Noctalia).
# Não tem lógica: tudo é "lw modules|editor|notifications … --json". Instalar só roda depois de
# confirmar, fora do curses, para o sudo pedir a senha no terminal.
import curses
import json
from pathlib import Path
import subprocess
import sys
import ui

RICE = Path(__file__).resolve().parent/'rice.py'
KEYS = 'w/s ↑↓ mover  e marca/desmarca  t editor  n notificações  i instalar marcados  q sair'
UP = (curses.KEY_UP, ord('w'), ord('W'), ord('k'))
DOWN = (curses.KEY_DOWN, ord('s'), ord('S'), ord('j'))


def call(*argv):
    """Roda lw <argv> --json e devolve o envelope."""
    p = subprocess.run([sys.executable, str(RICE), *argv, '--json'], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {'ok': False, 'error': {'message': (p.stderr or p.stdout).strip() or f'lw saiu com {p.returncode}'}}


def execute(screen, argv):
    """Sai do curses, roda no terminal (o sudo pede a senha aqui), espera Enter e volta."""
    curses.def_prog_mode()
    curses.endwin()
    try:
        code = subprocess.run(argv).returncode
        try:
            input('\n' + ('[ OK ]' if code == 0 else f'[ FAIL ] saiu com {code}') + ' · Enter volta ao lw setup ')
        except EOFError:
            pass
        return code
    finally:
        curses.reset_prog_mode()
        ui.present(screen)


def picks(argv, marked):
    """Os --pick de cada pacote marcado."""
    return argv + [arg for key in sorted(marked) for arg in ('--pick', key)]


def markable(dep):
    """Só o que falta, tem pacote (pacman ou AUR) e não tem conflito pode ser marcado."""
    return not dep['found'] and bool(dep['key']) and not dep.get('conflict')


class Setup:
    def __init__(self, screen, run=call, launch=execute):
        self.screen, self.run, self.launch = screen, run, launch
        self.row, self.offset = 0, 0
        self.message = ''
        self.marks = set()
        self.load()
        result = self.run('editor', 'get')
        # Sem o lw editor (lw antigo), a linha EDITOR some e o resto segue.
        self.editor = result['data'] if result.get('ok') else None
        result = self.run('notifications', 'get')
        self.notes = result['data'] if result.get('ok') else None

    # Dados, sempre do lw.
    def load(self):
        """Módulos e dependências numa chamada; as obrigatórias que faltam nos módulos ligados vêm marcadas."""
        result = self.run('modules', 'batch')
        if not result.get('ok'):
            raise RuntimeError(result['error']['message'])
        self.modules = result['data']['modules']
        known = {d['key'] for m in self.modules for d in m['dependencies'] if markable(d)}
        self.marks &= known
        for m in self.modules:
            if m['enabled']:
                self.marks |= self.required(m)
        self.lines = [line for m in self.modules for line in [(m, None)] + [(m, d) for d in m['dependencies']]]
        self.row = min(self.row, len(self.lines) - 1)

    @staticmethod
    def required(module):
        """Os pacotes das obrigatórias que faltam no módulo."""
        return {d['key'] for d in module['dependencies'] if markable(d) and not d['optional']}

    # Ações.
    def toggle(self):
        module, dep = self.lines[self.row]
        if dep is None:
            self.toggle_module(module)
        else:
            self.toggle_mark(dep)

    def toggle_module(self, m):
        if m['required']:
            self.message = f'{m["name"]} é fixo: sem ele o LW não abre · as dependências dele são marcadas uma a uma'
            return
        result = self.run('modules', 'disable' if m['enabled'] else 'enable', m['id'])
        if not result.get('ok'):
            self.message = '[ FAIL ] ' + result['error']['message']
            return
        m['enabled'] = result['data']['enabled']
        if m['enabled']:
            self.marks |= self.required(m)
        else:
            # Desmarca o que é só dele: o que outro módulo ligado também pede continua marcado.
            others = set().union(*(self.required(o) for o in self.modules if o['enabled'] and o is not m))
            self.marks -= {d['key'] for d in m['dependencies']} - others
        self.message = f'[ OK ] {m["name"]} ' + ('ligado' if m['enabled'] else 'desligado') + ' · vale na próxima abertura do LW'

    def toggle_mark(self, dep):
        if dep.get('conflict'):
            self.message = dep['name'] + ': ' + dep['conflict']
        elif dep['found']:
            self.message = dep['name'] + ' já está instalada'
        elif not dep['key']:
            self.message = dep['name'] + ': ' + dep['manual']
        else:
            self.marks.symmetric_difference_update({dep['key']})
            self.message = ''

    def toggle_editor(self):
        """Troca entre os editores; as dependências de SISTEMA passam a ser as do escolhido."""
        if not self.editor:
            self.message = 'este lw não tem a escolha de editor'
            return
        ids = [c['id'] for c in self.editor['choices']]
        new = ids[(ids.index(self.editor['editor']) + 1) % len(ids)] if self.editor['editor'] in ids else ids[0]
        result = self.run('editor', 'set', new)
        if not result.get('ok'):
            self.message = '[ FAIL ] ' + result['error']['message']
            return
        self.editor = result['data']
        self.load()
        self.message = f'[ OK ] editor: {self.editor["name"]} · as dependências de SISTEMA mudaram'

    def toggle_notes(self):
        """Troca quem mostra as notificações; o lw notifications set já aplica na sessão."""
        if not self.notes:
            self.message = 'este lw não tem a escolha de notificações'
            return
        ids = [c['id'] for c in self.notes['choices']]
        new = ids[(ids.index(self.notes['daemon']) + 1) % len(ids)] if self.notes['daemon'] in ids else ids[0]
        result = self.run('notifications', 'set', new)
        if not result.get('ok'):
            self.message = '[ FAIL ] ' + result['error']['message']
            return
        self.notes = result['data']
        self.message = f'[ OK ] notificações: {self.notes["name"]}'

    def install(self):
        """Tudo o que está marcado, de uma vez: mostra a lista e os comandos e só roda com Confirmar."""
        if not self.marks:
            self.message = 'nada marcado · e marca a linha selecionada'
            return
        result = self.run(*picks(['modules', 'batch'], self.marks))
        if not result.get('ok'):
            self.message = '[ FAIL ] ' + result['error']['message']
            return
        plan = result['data']
        if not plan['install']['commands']:
            self.message = ' · '.join(plan['install']['blocked']) or 'nada a instalar'
            return
        if not self.confirm(plan):
            self.message = 'instalação cancelada · nada foi instalado'
            return
        code = self.launch(self.screen, picks([sys.executable, str(RICE), 'modules', 'batch'], self.marks) + ['--yes'])
        self.load()
        self.message = '[ OK ] instalado' if code == 0 else f'[ FAIL ] a instalação saiu com {code}; nada mais foi rodado'

    def confirm(self, plan):
        """Cancelar vem selecionado; Enter em Confirmar é o único jeito de seguir."""
        choice = 0
        while True:
            h, w = ui.frame(self.screen, 'CONFIRMAR INSTALAÇÃO')
            lines = [f'{len(plan["packages"])} pacotes: ' + ' '.join(plan['packages']), '',
                     'Vai rodar no terminal, nesta ordem:', '']
            lines += ['  ' + ' '.join(c) for c in plan['install']['commands']]
            lines += [''] + [f'não instala: {b}' for b in plan['install']['blocked']] + ([''] if plan['install']['blocked'] else [])
            lines += ['O sudo pede a sua senha. O resto do LW não muda.']
            for row, line in enumerate(lines, 2):
                ui.text(self.screen, row, 2, line)
            for pos, label in enumerate(('Cancelar', 'Confirmar')):
                ui.text(self.screen, len(lines) + 3 + pos, 2, ('> ' if pos == choice else '  ') + label,
                        ui.selected() if pos == choice else 0)
            ui.text(self.screen, h - 2, 2, 'w/s ↑↓ escolher  Enter seguir  q/Esc cancelar')
            ui.present(self.screen)
            key = self.screen.getch()
            if key in (ord('q'), ord('Q'), 27):
                return False
            if key in UP + DOWN:
                choice = 1 - choice
            elif key in (10, 13, curses.KEY_ENTER):
                return choice == 1

    # Desenho.
    def line(self, module, dep):
        """O texto de uma linha da lista: o módulo, ou uma dependência dele (recuada)."""
        if dep is None:
            return (f'[{"x" if module["enabled"] else " "}] {module["name"]:<12} {"fixo" if module["required"] else "    "}'
                    + (' — ' + module['description'] if module.get('description') else ''))
        box = ('[x]' if dep['key'] in self.marks else '[ ]') if markable(dep) else '   '
        state = 'conflito' if dep.get('conflict') else 'OK   ' if dep['found'] else 'falta'
        extra = ' · opcional' if dep['optional'] else ''
        extra += ' · ' + dep['conflict'] if dep.get('conflict') else ' · ' + dep['why'] if not dep['found'] else ''
        extra += ' · ' + dep['manual'] if dep['manual'] and not dep['found'] else ''
        return f'      {box} {state} {dep["name"]}{extra}'

    def draw(self):
        h, w = ui.frame(self.screen, 'LW SETUP')
        visible = max(1, h - 9)
        self.offset = min(self.offset, self.row)
        if self.row >= self.offset + visible:
            self.offset = self.row - visible + 1
        for pos, (module, dep) in enumerate(self.lines[self.offset:self.offset + visible], self.offset):
            here = pos == self.row
            text = ('> ' if here else '  ') + self.line(module, dep)
            # A selecionada ocupa a largura toda, para ser vista de longe.
            ui.text(self.screen, 2 + pos - self.offset, 2, text.ljust(w - 4) if here else text,
                    ui.selected() if here else curses.A_BOLD if dep is None else 0)
        if len(self.lines) > visible:
            ui.text(self.screen, 2 + visible, 4, f'{self.offset + 1}–{min(len(self.lines), self.offset + visible)} de {len(self.lines)}')
        choices = []
        if self.editor:
            choices.append('EDITOR  ' + '  '.join(('(•) ' if c['id'] == self.editor['editor'] else '( ) ') + c['name']
                                                  for c in self.editor['choices']))
        if self.notes:
            choices.append('NOTIFICAÇÕES  ' + '  '.join(('(•) ' if c['id'] == self.notes['daemon'] else '( ) ') + c['name']
                                                        for c in self.notes['choices']))
        if choices:
            ui.text(self.screen, h - 6, 2, '      '.join(choices), curses.A_BOLD)
        ui.text(self.screen, h - 5, 2, f'Marcados ({len(self.marks)}): ' + (' '.join(sorted(self.marks)) or 'nada'))
        ui.text(self.screen, h - 4, 2, self.message)
        ui.text(self.screen, h - 2, 2, KEYS, curses.A_BOLD)
        ui.present(self.screen)

    def loop(self):
        while True:
            self.draw()
            key = self.screen.getch()
            if key in (ord('q'), ord('Q'), 27):
                return 0
            if key in UP + DOWN and self.lines:
                self.row = (self.row + (-1 if key in UP else 1)) % len(self.lines)
                self.message = ''
            elif key in (ord('e'), ord('E'), ord(' ')):
                self.toggle()
            elif key in (ord('i'), ord('I')):
                self.install()
            elif key in (ord('t'), ord('T')):
                self.toggle_editor()
            elif key in (ord('n'), ord('N')):
                self.toggle_notes()
            elif key == curses.KEY_RESIZE:
                self.screen.erase()


def main():
    """Abre a TUI do lw setup."""
    def start(screen):
        ui.setup(screen)
        return Setup(screen).loop()
    return curses.wrapper(start)
