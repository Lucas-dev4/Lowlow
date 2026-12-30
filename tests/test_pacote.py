"""O PKGBUILD do lowlow-git contra os manifestos, e o lowlow-instalar num HOME temporário."""
# Testes do packaging/: as dependências do PKGBUILD seguem modules/*/module.toml (obrigatórias de SISTEMA em
# depends, o resto em optdepends, nada dos conflicts), e o lowlow-instalar copia uma árvore só de leitura
# para ~/.local/share/lowlow e roda o instalar.sh de lá, duas vezes, sem apagar backups/. O build de verdade
# (makepkg) fica no packaging/testar.sh, que não roda na suíte.
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'extras'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import modules  # noqa: E402
from test_instalar import PACOTES, REAIS, SESSAO, falso  # noqa: E402

PKGBUILD = ROOT/'packaging/PKGBUILD'
# O que o instalar.sh confere antes de tudo.
MINIMO = {'python', 'git', 'lua', 'fish'}
# Conflito do manifesto que o próprio pacote do conflito resolve: noctalia-qs tem provides=quickshell.
PROVIDO = {'quickshell': 'noctalia-qs'}


def arrays():
    """depends, optdepends (só os nomes), conflicts, source e license do PKGBUILD, lidos pelo bash."""
    script = ('source "$1"; for a in depends optdepends conflicts source license; do '
              'declare -n v=$a; printf "%s\\n" "== $a" "${v[@]}"; done')
    saida = subprocess.run(['bash', '-c', script, '_', str(PKGBUILD)], capture_output=True, text=True,
                           check=True).stdout
    found, atual = {}, None
    for linha in saida.splitlines():
        if linha.startswith('== '):
            atual = found.setdefault(linha[3:], [])
        elif linha:
            atual.append(linha.split(':', 1)[0] if atual is found.get('optdepends') else linha)
    return found


def esperado():
    """(depends, optdepends) que a regra tira dos manifestos."""
    duro, opcional, conflitos = set(MINIMO), set(), set()
    for m in modules.load()[0].values():
        for d in m.get('dependency', []):
            conflitos.update(d.get('conflicts', []))
            nome = d.get('package') or d.get('aur')
            if not nome:
                continue  # manual (cliamp): não é pacote
            livre = not d.get('conflicts') or set(d['conflicts']) == {PROVIDO.get(nome)}
            if m['id'] == 'system' and 'package' in d and not d.get('optional') and 'when' not in d and livre:
                duro.add(nome)
            else:
                opcional.add(nome)
    return duro, opcional - duro, conflitos


@unittest.skipUnless(shutil.which('bash'), 'sem bash')
class Pkgbuild(unittest.TestCase):
    def test_dependencias_seguem_os_manifestos(self):
        a = arrays()
        duro, opcional, _ = esperado()
        self.assertEqual(set(a['depends']), duro)
        self.assertEqual(set(a['optdepends']), opcional)
        self.assertEqual(len(a['optdepends']), len(set(a['optdepends'])))
        self.assertIn('noctalia', a['optdepends'])  # o conflito com o noctalia-shell não vira obrigatório

    def test_nada_dos_conflitos_entra(self):
        a = arrays()
        _, _, conflitos = esperado()
        self.assertTrue(conflitos)
        self.assertFalse(conflitos & set(a['depends'] + a['optdepends'] + a['conflicts']))

    def test_source_e_o_github(self):
        self.assertEqual(arrays()['source'][0], 'lowlow::git+https://github.com/Lucas-dev4/Lowlow.git')

    def test_licenca_mit(self):
        # O gato (extras/goocat) é GPL e vai junto no pacote.
        self.assertEqual(arrays()['license'], ['MIT', 'GPL-3.0-or-later'])
        self.assertIn('Copyright (c) 2026 Lucas Cândido Pereira', (ROOT/'LICENSE').read_text())
        self.assertIn('lowlow/LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"', PKGBUILD.read_text())
        self.assertIn('license = MIT', (ROOT/'packaging/.SRCINFO').read_text())



@unittest.skipUnless(all(shutil.which(c) for c in REAIS + ['luac', 'fish', 'git', 'find', 'sort', 'comm']),
                     'faltam programas do teste')
class LowlowInstalar(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.home = self.base/'casa'
        self.home.mkdir()
        # A árvore do pacote, só de leitura como em /usr/share/lowlow.
        self.origem = self.base/'usr-share-lowlow'
        self.origem.mkdir()
        ignorar = shutil.ignore_patterns('__pycache__')
        for pasta in ('scripts', 'extras', 'config', 'modules'):
            shutil.copytree(ROOT/pasta, self.origem/pasta, ignore=ignorar)
        shutil.copy2(ROOT/'instalar.sh', self.origem/'instalar.sh')
        (self.origem/'velho.txt').write_text('some na versão nova\n')
        self.addCleanup(self.liberar)
        self.travar()
        self.bin = self.base/'bin'
        self.bin.mkdir()
        for nome in REAIS + ['find', 'sort', 'comm']:
            if not (self.bin/nome).exists():
                (self.bin/nome).symlink_to(shutil.which(nome))
        self.log = self.base/'log'
        for nome in SESSAO:
            falso(self.bin/nome, f'echo "{nome} $*" >> {self.log}\n')
        links = ''.join(f'    {p}) {shutil.which("ln")} -sf {shutil.which(c)} {self.bin}/{c} ;;\n'
                        for p, c in PACOTES.items())
        falso(self.bin/'pacman', f'echo "pacman $*" >> {self.log}\nfor p in "$@"; do\n  case $p in\n{links}  esac\ndone\n')
        falso(self.bin/'sudo', f'echo "sudo $*" >> {self.log}\nexec "$@"\n')
        self.os_release = self.base/'os-release'
        self.os_release.write_text('NAME="CachyOS Linux"\nID=cachyos\nID_LIKE=arch\n')
        self.destino = self.home/'.local/share/lowlow'

    def travar(self, escrita=False):
        for pasta, dirs, files in os.walk(self.origem):
            for nome in dirs + files + ['.']:
                p = Path(pasta)/nome
                modo = p.stat().st_mode
                p.chmod(modo | stat.S_IWUSR if escrita else modo & ~0o222)

    def liberar(self):
        self.travar(escrita=True)

    def rodar(self):
        env = {'HOME': str(self.home), 'PATH': str(self.bin), 'LANG': 'C.UTF-8', 'USER': 'bob',
               'LOWLOW_ORIGEM': str(self.origem), 'LOWLOW_OS_RELEASE': str(self.os_release),
               'XDG_RUNTIME_DIR': str(self.base/'run'), 'XDG_CONFIG_HOME': str(self.home/'.config'),
               'XDG_STATE_HOME': str(self.home/'.local/state'), 'XDG_CACHE_HOME': str(self.home/'.cache'),
               'XDG_DATA_HOME': str(self.home/'.local/share')}
        (self.base/'run').mkdir(exist_ok=True)
        return subprocess.run(['sh', str(ROOT/'packaging/lowlow-instalar'), '--sim'], env=env,
                              capture_output=True, text=True, timeout=120)

    def test_copia_instala_e_atualiza_sem_apagar_backups(self):
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
        self.assertIn(str(self.destino/'extras/rice.py'), (self.home/'.local/bin/lw').read_text())
        self.assertTrue(list((self.destino/'backups').glob('install-*')))
        self.assertTrue((self.destino/'velho.txt').exists())
        self.assertFalse((self.origem/'backups').exists())

        # Versão nova do pacote: velho.txt sumiu. Um arquivo do usuário fora da lista fica.
        self.liberar()
        (self.origem/'velho.txt').unlink()
        self.travar()
        (self.destino/'meu.txt').write_text('meu\n')
        backups = sorted(p.name for p in (self.destino/'backups').iterdir())
        de_novo = self.rodar()
        self.assertEqual(de_novo.returncode, 0, de_novo.stdout+de_novo.stderr)
        self.assertFalse((self.destino/'velho.txt').exists())
        self.assertTrue((self.destino/'meu.txt').exists())
        depois = sorted(p.name for p in (self.destino/'backups').iterdir())
        self.assertTrue(set(backups) <= set(depois))
        self.assertTrue(os.access(self.destino/'extras/rice.py', os.W_OK))

    def test_sem_o_pacote_explica(self):
        self.liberar()
        (self.origem/'instalar.sh').unlink()
        r = self.rodar()
        self.assertEqual(r.returncode, 1)
        self.assertIn('lowlow-git está instalado', r.stderr)
        self.assertFalse(self.destino.exists())


if __name__ == '__main__':
    unittest.main()
