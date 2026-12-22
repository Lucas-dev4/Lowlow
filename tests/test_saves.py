# Testes do saves.py: achar a pasta do save, recusar as perigosas, copiar, limpar as velhas e restaurar.
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extras'))
import games  # noqa: E402
import saves  # noqa: E402


class Saves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        for p in (patch.dict(os.environ, {'HOME': str(self.home), 'XDG_DATA_HOME': str(self.home/'.local/share'),
                                          'XDG_CONFIG_HOME': str(self.home/'.config')}),
                  patch.object(games, 'pids_of', lambda gid, session=None: self.alive)):
            p.start()
            self.addCleanup(p.stop)
        self.alive = []
        self.base = self.home/'Jogos/Saves'
        self.user = self.home/'Games/meu-jogo/drive_c/users/steamuser'
        self.save = self.user/'AppData/Roaming/MeuJogo'
        self.put(self.save/'slot1.sav', 'um')
        self.put(self.home/'jogo/MeuJogo.exe', '')
        self.library(self.game())

    def put(self, path, text, at=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if at:
            os.utime(path, (at, at))
        return path

    def game(self, **fields):
        return {'id': 'wine:1', 'title': 'Meu Jogo', 'source': 'wine', 'exe': str(self.home/'jogo/MeuJogo.exe'), 'proton': True,
                'prefix': str(self.home/'Games/meu-jogo'), 'workdir': str(self.home/'jogo'), 'sessions': [], **fields}

    def library(self, *entries, **data):
        self.put(games.db_path(), json.dumps({'games': list(entries), **data}))

    def stored(self):
        return games.load()['games'][0]

    def names(self):
        return [c['name'] for c in saves.listing('wine:1')['copies']]

    def edit(self, text):
        self.put(self.save/'slot1.sav', text)

    def found(self):
        return [c['dir'] for c in saves.find('wine:1')['candidates']]

    # ---- achar
    def test_find_needs_two_signs(self):
        now = int(time.time())
        self.put(self.user/'AppData/Local/Outro/dados.bin', 'x', now - 9000)         # nenhum sinal
        self.put(self.user/'AppData/Local/dxvk/MeuJogo.save', 'x')                   # cache
        self.put(self.save/'config.ini', 'x')
        self.assertEqual(self.found(), [str(self.save)])

    def test_find_by_the_session_climbs_from_the_account_folder(self):
        now = int(time.time())
        docs = self.home/'Documentos'
        self.put(self.home/'.config/user-dirs.dirs', 'XDG_DOCUMENTS_DIR="$HOME/Documentos"\n')
        self.put(docs/'NBGI/MEU JOGO/1456989692/D.sl2', 'x', now - 50)
        os.symlink(docs, self.user/'Documents')
        (self.save/'slot1.sav').unlink()
        self.library(self.game(sessions=[{'start': now - 100, 'end': now - 40}]))
        self.assertEqual(self.found(), [str(docs/'NBGI/MEU JOGO')])

    def test_find_in_the_umu_prefix_and_on_linux(self):
        self.put(self.home/'jogo/steam_appid.txt', '77')
        other = self.home/'Games/umu/umu-77/drive_c/users/steamuser/AppData/Roaming/Meu Jogo'
        self.put(other/'a.sav', 'x')
        self.library(self.game(prefix=None))
        self.assertEqual(self.found(), [str(other)])
        native = self.home/'.local/share/MeuJogo/save'
        self.put(native/'save_0/dados', 'x')
        self.library(self.game(prefix=None, exe=str(self.home/'jogo/meujogo')))
        self.assertEqual(self.found(), [str(native)])

    # ---- recusar
    def test_folders_that_hold_more_than_the_save_are_refused(self):
        self.put(self.home/'.config/user-dirs.dirs', 'XDG_DOCUMENTS_DIR="$HOME/Documentos"\n')
        (self.home/'Documentos').mkdir()
        os.symlink(self.home/'Documentos', self.user/'Documents')
        self.put(self.base/'x/y', '')
        for path in (self.home, self.home/'Documentos', self.user/'Documents', self.home/'.local/share', self.home/'.config', self.home/'jogo',
                     self.home/'Games', self.home/'Games/meu-jogo', self.user, self.user/'AppData', self.user/'AppData/Roaming',
                     self.home/'Jogos', self.base, self.base/'x', self.home/'nada', Path('/'), Path('relativo')):
            with self.subTest(path=path), self.assertRaises(ValueError):
                saves.choose('wine:1', str(path))
        self.assertNotIn('save_dir', self.stored())
        (self.save/'slot1.sav').unlink()
        with self.assertRaisesRegex(ValueError, 'vazia'):
            saves.choose('wine:1', str(self.save))
        self.edit('um')
        with patch.object(saves, 'MAX_BYTES', 1), self.assertRaisesRegex(ValueError, '2 GB'):
            saves.choose('wine:1', str(self.save))
        self.library(self.game(source='steam'))
        with self.assertRaisesRegex(ValueError, 'Steam'):
            saves.choose('wine:1', str(self.save))

    # ---- copiar
    def test_the_layout_is_one_folder_per_game_and_one_per_date(self):
        os.symlink('slot1.sav', self.save/'atual')
        name = saves.choose('wine:1', str(self.save))['copied']
        self.assertRegex(name, r'^\d{4}-\d\d-\d\d \d\dh\d\d$')
        folder = self.base/'Meu Jogo'
        self.assertEqual((folder/name/'slot1.sav').read_text(), 'um')
        self.assertEqual(os.readlink(folder/name/'atual'), 'slot1.sav')
        self.assertIn(str(self.save), (folder/'onde-fica.txt').read_text())
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted([name, 'onde-fica.txt', '.lw.json']))

    def test_only_a_change_makes_a_copy(self):
        saves.choose('wine:1', str(self.save))
        self.assertIsNone(saves.copy('wine:1')['copied'])
        self.edit('dois')
        self.assertTrue(saves.copy('wine:1')['copied'].endswith('(2)'))          # no mesmo minuto
        self.assertEqual(len(self.names()), 2)

    def test_old_copies_leave_and_what_is_not_ours_stays(self):
        self.put(self.home/'.config/lw/config.toml', '[games]\nsaves_keep = 3\n')
        saves.choose('wine:1', str(self.save))
        mine = self.put(self.base/'Meu Jogo/2020-01-01 10h00/meu.txt', 'meu')
        for i in range(5):
            self.edit(str(i))
            saves.copy('wine:1')
        self.assertEqual(len(self.names()), 3)
        self.assertEqual([(self.base/'Meu Jogo'/n/'slot1.sav').read_text() for n in self.names()], ['4', '3', '2'])
        self.assertEqual(mine.read_text(), 'meu')

    def test_a_wiped_or_missing_save_never_replaces_the_copies(self):
        saves.choose('wine:1', str(self.save))
        (self.save/'slot1.sav').unlink()
        saves.auto('wine:1')
        self.assertIn('vazia', self.stored()['save_last']['error'])
        self.save.rmdir()
        saves.auto('wine:1')
        self.assertIn('sumiu', self.stored()['save_last']['error'])
        self.assertEqual(len(self.names()), 1)

    def test_a_broken_copy_leaves_nothing_behind(self):
        with patch.object(saves, 'clone', lambda a, b: Path(b).write_text('estragado')), self.assertRaisesRegex(ValueError, 'não saiu igual'):
            saves.choose('wine:1', str(self.save))
        self.assertEqual((self.names(), [p.name for p in (self.base/'Meu Jogo').iterdir()]), ([], []))

    def test_games_with_the_same_title_and_odd_names(self):
        saves.choose('wine:1', str(self.save))
        other = self.put(self.home/'.local/share/dois/s.sav', 'x').parent
        self.library(self.game(), self.game(id='wine:2'), self.game(id='wine:3', title='A/B: "C"?..'))
        self.assertTrue(saves.choose('wine:2', str(other))['folder'].endswith('/Meu Jogo (2)'))
        self.assertTrue(saves.choose('wine:3', str(other))['folder'].endswith('/A B C'))

    def test_auto_ignores_games_without_a_folder(self):
        saves.auto('wine:1')
        saves.auto('nao-existe')
        self.assertNotIn('save_last', self.stored())
        self.assertFalse(self.base.exists())

    # ---- restaurar
    def test_restore_brings_the_whole_folder_back_and_can_be_undone(self):
        first = saves.choose('wine:1', str(self.save))['copied']
        self.edit('dois')
        self.put(self.save/'novo.sav', 'novo')
        got = saves.restore('wine:1', first)
        self.assertEqual({p.name: p.read_text() for p in self.save.iterdir()}, {'slot1.sav': 'um'})
        self.assertEqual([p.name for p in self.save.parent.iterdir()], ['MeuJogo'])      # nada temporário fica
        saves.restore('wine:1', got['before'])
        self.assertEqual({p.name: p.read_text() for p in self.save.iterdir()}, {'slot1.sav': 'dois', 'novo.sav': 'novo'})

    def test_restore_works_after_the_save_is_gone(self):
        first = saves.choose('wine:1', str(self.save))['copied']
        (self.save/'slot1.sav').unlink()
        self.save.rmdir()
        self.assertIsNone(saves.restore('wine:1', first)['before'])
        self.assertEqual((self.save/'slot1.sav').read_text(), 'um')

    def test_restoring_the_oldest_does_not_drop_it(self):
        self.put(self.home/'.config/lw/config.toml', '[games]\nsaves_keep = 2\n')
        first = saves.choose('wine:1', str(self.save))['copied']
        self.edit('dois')
        saves.copy('wine:1')
        self.edit('três')
        saves.restore('wine:1', first)
        self.assertEqual((self.save/'slot1.sav').read_text(), 'um')
        self.assertIn(first, self.names())

    def test_restore_refuses_a_running_game_and_a_changed_copy(self):
        first = saves.choose('wine:1', str(self.save))['copied']
        self.edit('dois')
        self.alive = [1]
        with self.assertRaisesRegex(ValueError, 'feche o jogo'):
            saves.restore('wine:1', first)
        self.alive = []
        with self.assertRaisesRegex(ValueError, 'não encontrada'):
            saves.restore('wine:1', '../..')
        (self.base/'Meu Jogo'/first/'slot1.sav').write_text('mexido')
        with self.assertRaisesRegex(ValueError, 'mudou'):
            saves.restore('wine:1', first)
        self.assertEqual((self.save/'slot1.sav').read_text(), 'dois')

    def test_a_failed_swap_puts_the_save_back(self):
        first = saves.choose('wine:1', str(self.save))['copied']
        self.edit('dois')
        real = os.rename
        def rename(a, b):
            if '.lw-novo-' in str(a): raise OSError('disco')
            real(a, b)
        with patch.object(saves.os, 'rename', rename), self.assertRaises(OSError):
            saves.restore('wine:1', first)
        self.assertEqual((self.save/'slot1.sav').read_text(), 'dois')
        self.assertEqual([p.name for p in self.save.parent.iterdir()], ['MeuJogo'])


if __name__ == '__main__':
    unittest.main()
