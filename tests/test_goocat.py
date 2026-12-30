"""O launcher do gato com gjs, pkill e pgrep falsos: respeita a config, abre um só e os créditos vão junto."""
# Testes do extras/goocat/goocat.py num HOME temporário; o gato de verdade (gjs, GTK) não abre.
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATO = ROOT/'extras/goocat'


class Goocat(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.log = self.base/'log'
        (self.base/'bin').mkdir()
        # O gjs falso anota os argumentos e fica aberto um pouco, segurando a trava como o de verdade.
        self.falso('gjs', f'echo "gjs $*" >> {self.log}\nexec sleep 1\n')
        self.falso('pkill', f'echo pkill >> {self.log}\n')
        self.falso('pgrep', f'[ -f {self.base}/aberto ]\n')
        (self.base/'lib.so').touch()
        self.codigo = ('import sys; sys.path.insert(0, sys.argv[1]); import goocat; from pathlib import Path; '
                       'goocat.LIB = Path(sys.argv[2]); sys.exit(goocat.main(sys.argv[3:]))')

    def falso(self, nome, corpo):
        path = self.base/'bin'/nome
        path.write_text('#!/bin/sh\n'+corpo)
        path.chmod(0o755)

    def abrir(self, *args, lib='lib.so'):
        env = dict(os.environ, HOME=str(self.base), XDG_CONFIG_HOME=str(self.base/'.config'),
                   XDG_RUNTIME_DIR=str(self.base), PATH=f'{self.base}/bin:{os.environ["PATH"]}')
        return subprocess.Popen([sys.executable, '-c', self.codigo, str(GATO), str(self.base/lib), *args],
                                env=env, stderr=subprocess.PIPE, text=True)

    def rodar(self, *args, **kw):
        p = self.abrir(*args, **kw)
        erro = p.communicate(timeout=20)[1]
        return p.returncode, erro

    def chamadas(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def config(self, texto):
        (self.base/'.config/lw').mkdir(parents=True)
        (self.base/'.config/lw/config.toml').write_text(texto)

    def test_abre_com_a_pausa_da_config(self):
        self.config('[system]\ncat_pause = 20\n')
        self.assertEqual(self.rodar('snow')[0], 0)
        self.assertEqual(self.chamadas(), ['pkill', f'gjs -m {GATO}/hypr.js pause=20 snow'])

    def test_login_respeita_a_config_e_o_gato_ja_aberto(self):
        (self.base/'aberto').touch()
        self.assertEqual(self.rodar('login')[0], 0)
        self.assertEqual(self.chamadas(), [])
        (self.base/'aberto').unlink()
        self.config('[system]\ncat = "off"\n')
        self.assertEqual(self.rodar('login')[0], 0)
        self.assertEqual(self.chamadas(), [])

    def test_dois_ao_mesmo_tempo_abrem_um_so(self):
        # O autostart e uma linha antiga no hyprland.lua. O gjs falso segura a trava mais que os 3 s de espera.
        self.falso('gjs', f'echo "gjs $*" >> {self.log}\nexec sleep 5\n')
        dois = [self.abrir('login'), self.abrir()]
        for p in dois:
            p.communicate(timeout=20)
        self.assertEqual(len([c for c in self.chamadas() if c.startswith('gjs')]), 1)

    def test_sem_os_pacotes_diz_o_comando(self):
        codigo, erro = self.rodar(lib='nao-existe.so')
        self.assertEqual(codigo, 1)
        self.assertIn('sudo pacman -S --needed gjs gtk4-layer-shell', erro)
        self.assertEqual(self.chamadas(), [])

    def test_o_launcher_conhece_as_brincadeiras_do_gato(self):
        texto = (GATO/'hypr.js').read_text()
        nomes = set()
        for bloco in ('GAMES', 'SHOWS'):
            nomes |= set(re.findall(r'^    (\w+): ', texto.split(f'const {bloco} = {{')[1].split('\n};')[0], re.M))
        self.assertEqual(len(nomes), 7)
        self.assertEqual(self.rodar(*sorted(nomes))[0], 0)
        self.assertEqual(self.rodar('nao-existe')[0], 2)
        for nome in nomes:
            self.assertIn(f'`{nome}`', (GATO/'README.md').read_text())

    def test_licenca_e_creditos_vao_junto(self):
        self.assertIn('GNU GENERAL PUBLIC LICENSE', (GATO/'LICENSE').read_text())
        for texto in ((GATO/'README.md').read_text(), (ROOT/'README.md').read_text()):
            self.assertIn('https://github.com/exoxeph/goo-shell', texto)
            self.assertIn('GPL-3.0', texto)
        for path in GATO.rglob('*.js'):
            self.assertIn('SPDX-License-Identifier: GPL-3.0-or-later', path.read_text().splitlines()[0], path)


if __name__ == '__main__':
    unittest.main()
