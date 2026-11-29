"""O instalar.sh num HOME temporário, com pacman, sudo e Hyprland falsos."""
# Testes do instalar.sh: confere o sistema, pede confirmação antes do sudo pacman, roda o install.py --apply,
# põe o lw no PATH e pode rodar duas vezes. Roda uma cópia do repositório numa pasta com outro nome; o PATH
# só tem os programas listados aqui, então nada da sessão real (systemctl, gsettings, noctalia) é chamado.
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Programas de verdade que o instalador e o install.py usam.
REAIS = ['bash', 'sh', 'env', 'python3', 'cat', 'sed', 'grep', 'id', 'dirname', 'date', 'mkdir', 'cp', 'mv',
         'mktemp', 'chmod', 'rm', 'ls', 'readlink', 'uname', 'tr', 'head']
# Pacote -> programa que o pacman falso "instala" (um link para o de verdade).
PACOTES = {'lua': 'luac', 'fish': 'fish', 'git': 'git', 'python': 'python3'}
# Tudo o que mexeria na sessão vira um falso que só anota a chamada.
SESSAO = ['hyprctl', 'Hyprland', 'noctalia', 'systemctl', 'gsettings', 'dconf', 'xdg-mime', 'notify-send', 'pgrep']


def falso(path, corpo):
    path.write_text('#!/bin/sh\n'+corpo)
    path.chmod(0o755)


@unittest.skipUnless(all(shutil.which(c) for c in REAIS+['luac', 'fish', 'git']), 'faltam programas do teste')
class Instalar(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.home = self.base/'casa'
        self.home.mkdir()
        # Outro nome de pasta: o instalador acha o repositório pela própria localização.
        self.repo = self.base/'outro-nome'
        self.repo.mkdir()
        ignorar = shutil.ignore_patterns('__pycache__')
        for pasta in ('scripts', 'extras', 'config', 'modules'):
            shutil.copytree(ROOT/pasta, self.repo/pasta, ignore=ignorar)
        shutil.copy2(ROOT/'instalar.sh', self.repo/'instalar.sh')
        self.bin = self.base/'bin'
        self.bin.mkdir()
        for nome in REAIS:
            (self.bin/nome).symlink_to(shutil.which(nome))
        self.log = self.base/'log'
        for nome in SESSAO:
            falso(self.bin/nome, f'echo "{nome} $*" >> {self.log}\n')
        links = ''.join(f'    {p}) {shutil.which("ln")} -sf {shutil.which(c)} {self.bin}/{c} ;;\n' for p, c in PACOTES.items())
        falso(self.bin/'pacman', f'echo "pacman $*" >> {self.log}\nfor p in "$@"; do\n  case $p in\n{links}  esac\ndone\n')
        falso(self.bin/'sudo', f'echo "sudo $*" >> {self.log}\nexec "$@"\n')
        self.os_release = self.base/'os-release'
        self.os_release.write_text('NAME="CachyOS Linux"\nID=cachyos\nID_LIKE=arch\n')

    def rodar(self, entrada='', *args):
        env = {'HOME': str(self.home), 'PATH': str(self.bin), 'LANG': 'C.UTF-8', 'USER': 'bob',
               'LOWLOW_OS_RELEASE': str(self.os_release), 'XDG_RUNTIME_DIR': str(self.base/'run'),
               'XDG_CONFIG_HOME': str(self.home/'.config'), 'XDG_STATE_HOME': str(self.home/'.local/state'),
               'XDG_CACHE_HOME': str(self.home/'.cache'), 'XDG_DATA_HOME': str(self.home/'.local/share')}
        (self.base/'run').mkdir(exist_ok=True)
        return subprocess.run(['bash', str(self.repo/'instalar.sh'), *args], input=entrada, env=env,
                              capture_output=True, text=True, timeout=120)

    def chamadas(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_instala_o_minimo_confirmado_e_pode_rodar_de_novo(self):
        r = self.rodar('s\n')
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
        self.assertIn('sudo pacman -S --needed git lua fish', r.stdout)
        self.assertIn('sudo pacman -S --needed git lua fish', self.chamadas())
        lw = self.home/'.local/bin/lw'
        self.assertIn(str(self.repo/'extras/rice.py'), lw.read_text())
        self.assertTrue(list((self.repo/'backups').glob('install-*')))
        perfil = (self.home/'.profile').read_text()
        self.assertIn('# LowLow: o comando lw fica em ~/.local/bin', perfil)
        self.assertIn('greeter', r.stdout)
        self.assertIn('lw setup', r.stdout)  # sem terminal, só a dica
        # A sessão não foi tocada: nada de hyprctl/systemctl de verdade, e o falso nem foi chamado com cursor.
        self.assertFalse(any(c.startswith('hyprctl setcursor') for c in self.chamadas()))

        antes = len(self.chamadas())
        de_novo = self.rodar('')
        self.assertEqual(de_novo.returncode, 0, de_novo.stdout+de_novo.stderr)
        self.assertIn('Já está tudo instalado', de_novo.stdout)
        self.assertFalse([c for c in self.chamadas()[antes:] if c.startswith(('sudo', 'pacman'))])
        self.assertEqual((self.home/'.profile').read_text(), perfil)

    def test_sem_confirmar_nao_instala_nada(self):
        r = self.rodar('n\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn('nada foi instalado', r.stderr)
        self.assertFalse([c for c in self.chamadas() if c.startswith(('sudo', 'pacman'))])
        self.assertFalse((self.home/'.local/bin/lw').exists())

    def test_profile_existente_ganha_backup(self):
        (self.home/'.profile').write_text('export EDITOR=nvim\n')
        r = self.rodar('', '--sim')
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
        texto = (self.home/'.profile').read_text()
        self.assertTrue(texto.startswith('export EDITOR=nvim\n'))
        copias = list((self.repo/'backups').glob('instalar-*/profile'))
        self.assertEqual([c.read_text() for c in copias], ['export EDITOR=nvim\n'])

    def test_recusa_sistema_que_nao_e_arch(self):
        self.os_release.write_text('ID=ubuntu\nID_LIKE=debian\n')
        r = self.rodar('s\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn('não é CachyOS nem Arch', r.stderr)
        self.assertEqual(self.chamadas(), [])

    def test_recusa_sem_hyprland(self):
        (self.bin/'hyprctl').unlink()
        (self.bin/'Hyprland').unlink()
        r = self.rodar('s\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn('Hyprland não encontrado', r.stderr)
        self.assertEqual(self.chamadas(), [])


if __name__ == '__main__':
    unittest.main()
