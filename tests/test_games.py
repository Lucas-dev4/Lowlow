# Testes do games.py: scanners (Steam, Hydra, ROMs, PS4), merge sem perder dados, sessões, instaladores, IGDB.
import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extras'))
import games  # noqa: E402

LIBRARY_FOLDERS = '''"libraryfolders"
{
	"0"
	{
		"path"		"%s"
		"apps" { "620" "123" }
	}
	"1"
	{
		"path"		"%s"
	}
}
'''
MANIFEST = '''"AppState"
{
	"appid"		"%s"
	"name"		"%s"
	"installdir"		"%s"
}
'''
LOCALCONFIG = '''"UserLocalConfigStore"
{
	"Software" { "Valve" { "Steam" { "apps" {
		"620" { "LastPlayed" "1700000000" "Playtime" "125" }
		"999" { "Playtime" "0" }
	} } } }
}
'''


class Games(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        env = patch.dict(os.environ, {'HOME': str(self.home), 'XDG_DATA_HOME': str(self.home/'data'), 'XDG_CONFIG_HOME': str(self.home/'.config')})
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = games.main(list(argv))
        return code, json.loads(out.getvalue())

    def steam(self):
        root = self.home/'.local/share/Steam'
        extra = self.home/'Disco2/SteamLibrary'
        for lib in (root, extra):
            (lib/'steamapps').mkdir(parents=True)
        (root/'steamapps/libraryfolders.vdf').write_text(LIBRARY_FOLDERS % (root, extra))
        (root/'steamapps/appmanifest_620.acf').write_text(MANIFEST % ('620', 'Portal 2', 'Portal 2'))
        (root/'steamapps/appmanifest_1493710.acf').write_text(MANIFEST % ('1493710', 'Proton Experimental', 'Proton - Experimental'))
        (extra/'steamapps/appmanifest_999.acf').write_text(MANIFEST % ('999', 'Hollow Knight', 'Hollow Knight'))
        cache = root/'appcache/librarycache'
        cache.mkdir(parents=True)
        (cache/'620_library_600x900.jpg').write_bytes(b'old layout')
        (cache/'999/abc123').mkdir(parents=True)
        (cache/'999/abc123/library_600x900.jpg').write_bytes(b'new layout')
        (root/'userdata/42/config').mkdir(parents=True)
        (root/'userdata/42/config/localconfig.vdf').write_text(LOCALCONFIG)
        return root, extra

    def test_steam_reads_every_library_both_art_layouts_and_playtime(self):
        root, extra = self.steam()
        found = {g['id']: g for g in games.scan_steam()}
        self.assertEqual(set(found), {'steam:620', 'steam:999'})       # Proton is a tool, not a game
        self.assertTrue(found['steam:620']['cover'].endswith('620_library_600x900.jpg'))
        self.assertTrue(found['steam:999']['cover'].endswith('999/abc123/library_600x900.jpg'))
        self.assertEqual(found['steam:620']['hours_source'], 2.1)     # 125 minutes
        self.assertEqual(found['steam:620']['launch'], 'steam steam://rungameid/620')

    def test_rescan_keeps_your_data_and_marks_missing_instead_of_deleting(self):
        root, extra = self.steam()
        self.assertEqual(self.cli('scan')[1]['new'], 2)
        self.cli('set', 'steam:620', 'status=playing', 'notes=fase 3', 'progress=40', 'est_hours=12')
        (extra/'steamapps/appmanifest_999.acf').unlink()
        code, result = self.cli('scan')
        self.assertEqual((result['new'], result['missing']), (0, 1))
        db = {g['id']: g for g in games.load()['games']}
        self.assertEqual((db['steam:620']['status'], db['steam:620']['notes'], db['steam:620']['progress'], db['steam:620']['est_hours']),
                         ('playing', 'fase 3', 40, 12.0))
        self.assertTrue(db['steam:999']['missing'])
        self.assertEqual(self.cli('remove', 'steam:999')[0], 0)
        self.assertEqual(len(games.load()['games']), 1)

    def test_roms_pick_the_core_by_extension_and_clean_the_title(self):
        roms = self.home/'ROMs/gba'
        roms.mkdir(parents=True)
        (roms/'Pokemon Emerald (USA) [!].gba').write_bytes(b'rom')
        (roms/'leia-me.txt').write_text('x')
        found = games.scan_roms()
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]['title'], found[0]['system']), ('Pokemon Emerald', 'gba'))
        self.assertIn('mgba_libretro.so', found[0]['launch'])

    def test_wine_games_are_added_by_hand_once_and_validated(self):
        exe = self.home/'Jogos/NFS/NFS11.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'MZ')
        code, result = self.cli('add', '--exe', str(exe), '--prefix', str(self.home/'.wine_dodi'), '--title', 'NFS Hot Pursuit')
        self.assertEqual(code, 0)
        launch = result['added']['launch']
        self.assertIn('WINEPREFIX=', launch)
        self.assertIn('wine ', launch)
        self.assertEqual(self.cli('add', '--exe', str(exe))[0], 1)            # no duplicates
        self.assertEqual(self.cli('add', '--exe', str(self.home/'nada.exe'))[0], 1)
        gid = result['added']['id']
        self.assertEqual(self.cli('set', gid, 'status=zerado')[0], 1)       # only want|playing|done|dropped
        self.assertEqual(self.cli('set', gid, 'hours=99')[0], 1)            # hours come from sessions only
        exe.unlink()
        self.cli('scan')
        self.assertTrue(games.load()['games'][0]['missing'])

    def test_hydra_entries_with_an_executable_are_imported(self):
        db = self.home/'.config/hydralauncher/hydra-db'
        db.mkdir(parents=True)
        exe = self.home/'Games/NFS/NFS11.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'x')
        exe2 = self.home/'Games/Cuphead/Cuphead.exe'
        exe2.parent.mkdir(parents=True)
        exe2.write_bytes(b'x')
        # The second copy is how a Snappy-compressed .ldb block reads raw: bytes in the path.
        (db/'000008.log').write_bytes(
            b'\x00junk{"title":"Need For Speed: Hot Pursuit","shop":"steam","objectId":"47870",'
            b'"executablePath":"' + str(exe).encode() + b'","winePrefixPath":"/home/x/.wine_dodi","isDeleted":false}'
            b'{"title":"Need For Speed: Hot Pursuit","objectId":"47870",'
            b'"executablePath":"' + str(exe).replace('Games', 'Ga\x91\x01mes').encode('latin-1') + b'","isDeleted":false}'
            b'{"title":"Sem exe","objectId":"1","isDeleted":false}'
            # Hydra 3.x records carry nested objects around the executable.
            b'{"title":"Cuphead","objectId":"268910","executablePath":"' + str(exe2).encode() + b'",'
            b'"catalogueGame":{"shop":"steam","objectId":"268910"},"collectionPositions":{},"isDeleted":false}')
        found = games.scan_hydra()
        self.assertEqual([g['title'] for g in found], ['Need For Speed: Hot Pursuit', 'Cuphead'])
        self.assertEqual(found[0]['source'], 'hydra')

    def test_hydra_reads_snappy_ldb_and_respects_newer_log_seq(self):
        def varint(n):
            out = bytearray()
            while True:
                b = n & 0x7f
                n >>= 7
                if n:
                    out.append(b | 0x80)
                else:
                    out.append(b)
                    return bytes(out)

        def snappy_compress(raw):
            # Emite literais e backreferences (copy1) sempre que um trecho de 6+ bytes já apareceu,
            # exatamente como os .ldb reais do Hydra quebram o executablePath no texto cru.
            out = bytearray(varint(len(raw)))
            lit_start, i = 0, 0
            def flush_lit(end):
                nonlocal lit_start
                chunk = raw[lit_start:end]
                if not chunk:
                    return
                n = len(chunk) - 1
                if n < 60:
                    out.append(n << 2)
                else:
                    b = n.to_bytes((n.bit_length() + 7) // 8, 'little')
                    out.append((59 + len(b)) << 2)
                    out.extend(b)
                out.extend(chunk)
                lit_start = end
            while i < len(raw):
                best_off, best_len = 0, 0
                for back in range(1, min(i, 2047) + 1):
                    l = 0
                    while l < 11 and i + l < len(raw) and raw[i - back + l] == raw[i + l]:
                        l += 1
                    if l >= 4 and l > best_len:
                        best_off, best_len = back, l
                if best_len:
                    flush_lit(i)
                    out.append(((best_off >> 8) << 5) | ((best_len - 4) << 2) | 1)
                    out.append(best_off & 0xff)
                    i += best_len
                    lit_start = i
                else:
                    i += 1
            flush_lit(len(raw))
            return bytes(out)

        def ldb_block(pairs):
            raw = bytearray()
            prev = b''
            for k, v in pairs:
                shared = 0
                while shared < len(prev) and shared < len(k) and prev[shared] == k[shared]:
                    shared += 1
                raw.extend(varint(shared) + varint(len(k) - shared) + varint(len(v)))
                raw.extend(k[shared:] + v)
                prev = k
            raw.extend((0).to_bytes(4, 'little') + (1).to_bytes(4, 'little'))
            return bytes(raw)

        def write_ldb(path, entries):
            data_raw = ldb_block(entries)
            data_cmp = snappy_compress(data_raw)
            idx_handle = varint(0) + varint(len(data_cmp))
            idx_raw = ldb_block([(entries[-1][0], idx_handle)])
            idx_off = len(data_cmp) + 5
            idx_block = idx_raw + b'\x00\x00\x00\x00\x00'
            footer = varint(0) + varint(0) + varint(idx_off) + varint(len(idx_raw))
            footer = footer.ljust(40, b'\x00') + b'\x57\xfb\x80\x8b\x24\x75\x47\xdb'
            path.write_bytes(data_cmp + b'\x01\x00\x00\x00\x00' + idx_block + footer)

        db = self.home/'.config/hydralauncher/hydra-db'
        db.mkdir(parents=True)
        cup = self.home/'Downloads/hydra_Jogos/Cuphead-SteamGG.NET/Cuphead-SteamGG.NET/Cuphead.exe'
        nfs = self.home/'Games/NFS/NFS11.exe'
        ds = self.home/'Downloads/hydra_Jogos/Cuphead-SteamGG.NET/DarkSouls.exe'
        for p in (cup, nfs, ds):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'MZ')

        # No texto cru do .ldb, "Cuphead-SteamGG.NET/Cuphead.exe" sai comprimido com backreferences.
        cup_json = json.dumps({'title': 'Cuphead', 'executablePath': str(cup), 'isDeleted': False}).encode()
        nfs_json = json.dumps({'title': 'NFS', 'executablePath': str(nfs), 'isDeleted': False}).encode()
        write_ldb(db/'000076.ldb', [
            (b'!games!steam:268910' + bytes([1]) + (10).to_bytes(7, 'little'), cup_json),
            (b'!games!steam:47870' + bytes([1]) + (11).to_bytes(7, 'little'), nfs_json),
        ])
        # Garante que o texto cru do .ldb NÃO tem o caminho inteiro sem descomprimir.
        self.assertNotIn(str(cup).encode(), (db/'000076.ldb').read_bytes())

        # O .log apaga o NFS (seq=12) e inclui Dark Souls num registro partido na fronteira de 32 KB.
        pad_rec = (12).to_bytes(8, 'little') + (1).to_bytes(4, 'little') + b'\x00' + varint(18) + b'!games!steam:47870'
        filler_val = b'a' * 32600
        filler = (1).to_bytes(8, 'little') + (1).to_bytes(4, 'little') + b'\x01' + varint(1) + b'x' + varint(len(filler_val)) + filler_val
        ds_json = json.dumps({'title': 'Dark Souls', 'executablePath': str(ds), 'isDeleted': False}).encode()
        ds_rec = (13).to_bytes(8, 'little') + (1).to_bytes(4, 'little') + b'\x01' + varint(19) + b'!games!steam:570940' + varint(len(ds_json)) + ds_json
        def log_chunk(rtype, payload):
            return b'\x00\x00\x00\x00' + len(payload).to_bytes(2, 'little') + bytes([rtype]) + payload
        part1 = 32768 - (7 + len(filler) + 7 + len(pad_rec) + 7)
        self.assertGreater(part1, 0)
        self.assertLess(part1, len(ds_rec))
        wal = log_chunk(1, filler) + log_chunk(1, pad_rec) + log_chunk(2, ds_rec[:part1]) + log_chunk(4, ds_rec[part1:])
        (db/'000075.log').write_bytes(wal)

        found = games.scan_hydra()
        self.assertEqual({g['title'] for g in found}, {'Cuphead', 'Dark Souls'})

    def test_switch_updates_and_dlc_are_not_listed_as_games(self):
        roms = self.home/'ROMs/switch'
        roms.mkdir(parents=True)
        for name in ('MHGU [0100770008DD8000][v0].nsp', 'MHGU [0100770008DD8800][v262144].nsp',
                     'MHGU DLC [0100770008DD9001][v0].nsp', 'Celeste.nsp'):
            (roms/name).write_bytes(b'x')
        self.assertEqual(sorted(g['rom'].split('/')[-1] for g in games.scan_roms()),
                         ['Celeste.nsp', 'MHGU [0100770008DD8000][v0].nsp'])

    def test_a_scan_does_not_add_a_second_copy_of_an_exe_already_in_the_library(self):
        exe = self.home/'Games/DS/DarkSoulsRemastered.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'MZ')
        gid = self.cli('add', '--exe', str(exe), '--title', 'Dark Souls')[1]['added']['id']
        db = self.home/'.config/hydralauncher/hydra-db'
        db.mkdir(parents=True)
        (db/'000001.log').write_bytes(b'{"title":"DARK SOULS","executablePath":"' + str(exe).encode()
                                      + b'","catalogueGame":{"shop":"steam"},"isDeleted":false}')
        self.cli('scan')
        self.assertEqual([g['id'] for g in games.load()['games']], [gid])

    def test_an_exe_from_another_source_is_not_added_again_by_hand(self):
        exe = self.home/'Games/Cuphead/Cuphead.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'MZ')
        atalho = self.home/'atalho'
        atalho.symlink_to(exe.parent)
        db = self.home/'.config/hydralauncher/hydra-db'
        db.mkdir(parents=True)
        (db/'000001.log').write_bytes(b'{"title":"Cuphead","executablePath":"' + str(exe).encode()
                                      + b'","catalogueGame":{"shop":"steam"},"isDeleted":false}')
        self.cli('scan')
        before = games.load()['games']
        self.assertEqual([g['source'] for g in before], ['hydra'])
        for path in (exe, atalho/'Cuphead.exe'):
            code, result = self.cli('add', '--exe', str(path), '--prefix', str(self.home/'Games/outro/pfx'))
            self.assertEqual(code, 1)
            self.assertIn('já está na biblioteca: Cuphead (hydra)', result['error'])
        self.assertRaises(ValueError, games.add_ready, str(exe), 'Cuphead')
        self.assertEqual(games.load()['games'], before)

    def test_one_scan_never_adds_the_same_exe_twice(self):
        exe = self.home/'Jogo/jogo.exe'
        data = {'games': []}
        fresh = [games.wine_entry(str(exe), source=s) for s in ('hydra', 'wine')]
        self.assertEqual(games.merge(data, fresh), 1)
        self.assertEqual([g['source'] for g in data['games']], ['hydra'])

    def test_running_finds_lw_launches_and_steam_games(self):
        proc = self.home/'proc'
        for pid, env in (('10', b'PATH=/usr/bin\0LW_GAME_ID=wine:abc\0'), ('11', b'SteamAppId=620\0'),
                         ('12', b'SteamAppId=0\0'), ('self', b'LW_GAME_ID=nope\0')):
            (proc/pid).mkdir(parents=True)
            (proc/pid/'environ').write_bytes(env)
        self.assertEqual(games.running(proc), ['steam:620', 'wine:abc'])

    def test_wine_helpers_are_not_the_game(self):
        proc = self.home/'proc'
        for pid, comm in (('20', 'NFS11.exe'), ('21', 'wineserver'), ('22', 'explorer.exe')):
            (proc/pid).mkdir(parents=True)
            (proc/pid/'environ').write_bytes(b'LW_GAME_ID=wine:nfs\0')
            (proc/pid/'comm').write_text(comm + '\n')
        self.assertEqual(games.pids_of('wine:nfs', proc), [20])
        (proc/'20/environ').write_bytes(b'')
        self.assertEqual(games.running(proc), [])     # only Wine helpers left: the game is over

    def process(self, proc, pid, sid, start=1, env=b'', uid=None, comm='jogo', parent=1, argv=()):
        """Um processo falso; env None = ambiente ilegível (como o de um processo não-dumpable)."""
        entry = proc/str(pid)
        entry.mkdir(parents=True)
        (entry/'comm').write_text(comm + '\n')
        (entry/'stat').write_text(f'{pid} ({comm}) S {parent} {sid} {sid} ' + '0 '*15 + f'{start} 0 0\n')
        (entry/'status').write_text(f'Name:\t{comm}\nUid:\t{os.getuid() if uid is None else uid}\t0\t0\t0\n')
        (entry/'cmdline').write_bytes(b''.join(a.encode() + b'\0' for a in argv))
        (entry/'environ').write_bytes(env or b'')
        if env is None:
            (entry/'environ').chmod(0)

    def test_hidden_processes_count_only_in_the_session_lw_made_for_that_game(self):
        mine = b'LW_GAME_ID=rom:a\0'
        proc = self.home/'proc'
        self.process(proc, 100, 100, 7, mine, comm='sh')         # o sh do LW, líder da sessão
        self.process(proc, 101, 100, 8, None)                    # o emulador, ilegível
        self.process(proc, 102, 100, 8, None, uid=os.getuid() + 1)  # de outro usuário
        self.process(proc, 103, 100, 8, None, comm='gamescope')  # um dos que ficam em volta do jogo
        self.process(proc, 104, 100, 8, b'X=1\0')                # legível e sem o LW_GAME_ID
        self.process(proc, 201, 200, 9, None)                    # ilegível, em outra sessão
        self.process(proc, 300, 300, 5, b'LW_GAME_ID=rom:b\0')   # a sessão de outro jogo
        self.process(proc, 301, 300, 5, None)
        pids = lambda gid, session=None: sorted(games.pids_of(gid, proc, session))
        self.assertEqual(pids('rom:a', [100, 7]), [100, 101])
        self.assertEqual(pids('rom:a'), [100])                   # sem sessão anotada: só o LW_GAME_ID
        self.assertEqual(pids('rom:a', [100, 6]), [100])         # o PID é de outro processo
        self.assertEqual(pids('rom:a', [300, 5]), [100])         # o líder é de outro jogo
        self.assertEqual(pids('rom:a', [200, 9]), [100])         # o líder nem existe
        self.assertEqual(pids('rom:c', [100, 7]), [])
        self.assertEqual(pids('rom:b', [300, 5]), [300, 301])

    def steam_tree(self, proc, inherited=b'', game=True):
        """A cadeia que a Steam monta (vista com o Centuries): cliente, reaper, contêiner e jogo."""
        app = inherited + b'SteamAppId=620\0SteamGameId=620\0'
        line = ['/s/reaper', 'SteamLaunch', 'AppId=620', '--', '/s/_v2-entry-point', '--', '/s/jogo']
        for pid, parent, comm, env, argv in (
                (10, 1, 'steam', inherited, ['/s/steam', 'steam://rungameid/620']),
                (11, 10, 'srt-bwrap', inherited, ['/s/srt-bwrap']), (12, 11, 'pv-adverb', inherited, ['/s/pv-adverb']),
                (13, 12, 'steam', inherited, ['/s/steam']), (14, 13, 'steamwebhelper', inherited, ['./steamwebhelper'])):
            self.process(proc, pid, 10, env=env, comm=comm, parent=parent, argv=argv)
        if not game:
            return
        for pid, parent, comm, env, argv in (
                (20, 13, 'steam-runtime-l', app, ['steam-runtime-launch-client']),
                (21, 10, 'steam-runtime-s', inherited, ['/s/steam-runtime-supervisor', '--', '/bin/sh', '-c', ' '.join(line)]),
                (22, 21, 'reaper', app, line), (23, 22, 'srt-bwrap', app, ['/s/srt-bwrap']),
                (24, 23, 'pv-adverb', app, ['/s/pv-adverb'])):
            self.process(proc, pid, 21, env=env, comm=comm, parent=parent, argv=argv)

    def test_a_steam_game_is_its_app_id_and_its_reaper_never_the_client(self):
        for inherited in (b'', b'LW_GAME_ID=steam:620\0'):      # Steam aberta por mim; aberta por um LW antigo
            with self.subTest(inherited=inherited):
                proc = self.home/('proc' + str(len(inherited)))
                self.steam_tree(proc, inherited)
                self.process(proc, 25, 25, env=inherited + b'SteamAppId=620\0', comm='centuries-dev', parent=24)
                self.process(proc, 30, 30, env=b'SteamAppId=999\0', comm='outro')
                self.assertEqual([sorted(x) for x in games.steam_pids('620', proc)], [[25], [22], [23, 24, 25]])
                self.assertEqual(sorted(games.pids_of('steam:620', proc)), [22, 25])
                self.assertEqual(games.running(proc), ['steam:620', 'steam:999'])

    def test_a_steam_client_alone_is_no_game(self):
        proc = self.home/'proc'
        self.steam_tree(proc, b'LW_GAME_ID=steam:620\0', game=False)
        self.assertEqual((games.pids_of('steam:620', proc), games.running(proc)), ([], []))

    def test_the_reaper_keeps_a_game_that_hides_its_environment(self):
        proc = self.home/'proc'
        self.steam_tree(proc)
        self.process(proc, 25, 25, env=None, parent=24)                      # o jogo, ilegível
        self.process(proc, 26, 26, env=None, parent=24, uid=os.getuid() + 1)  # de outro usuário
        self.process(proc, 27, 27, env=None, parent=13)                      # ilegível, mas abaixo do cliente
        self.assertEqual(sorted(games.pids_of('steam:620', proc)), [22, 25])

    def test_only_a_real_reaper_of_that_game_counts(self):
        proc = self.home/'proc'
        for pid, argv, uid in ((1, ['/s/reaper', 'SteamLaunch', 'AppId=6200'], None), (2, ['/s/reaper', 'SteamLaunch', 'xAppId=620'], None),
                               (3, ['/bin/sh', 'reaper', 'SteamLaunch', 'AppId=620'], None), (4, ['/s/reaper', 'AppId=620', 'SteamLaunch'], None),
                               (5, ['vim', 'SteamLaunch', 'AppId=620'], None), (6, ['/s/reaper', 'SteamLaunch', 'AppId=620'], os.getuid() + 1),
                               (7, ['/s/reaper'], None)):
            self.process(proc, pid, pid, argv=argv, uid=uid)
        self.assertEqual(games.pids_of('steam:620', proc), [])
        self.process(proc, 8, 8, argv=['/s/reaper', 'SteamLaunch', 'AppId=620', '--'])
        self.assertEqual(games.pids_of('steam:620', proc), [8])

    def test_steam_is_launched_without_the_game_id(self):
        games.update(lambda d: d['games'].extend([games.blank('steam:620', 'P', 'steam', 'steam steam://rungameid/620'),
                                                  games.blank('rom:a', 'A', 'rom', 'ryujinx a.nsp')]))
        for gid, carries in (('steam:620', None), ('rom:a', 'rom:a')):
            with patch.dict(os.environ, {'LW_GAME_ID': 'wine:outro'}), patch.object(games.subprocess, 'Popen') as popen:
                popen.return_value.pid = os.getpid()
                games.launch(gid)
            self.assertEqual(popen.call_args_list[0].kwargs['env'].get('LW_GAME_ID'), carries)

    def test_stop_asks_the_game_and_never_the_client_or_the_reaper(self):
        for tree, asked in ((([25], [22], [23, 24, 25]), [25]), (([], [22], [23, 24]), [23, 24]), (([], [], []), [])):
            with patch.object(games, 'steam_pids', return_value=tree), patch.object(games.os, 'kill') as kill:
                self.assertEqual(games.stop('steam:620'), {'signalled': len(asked)})
            self.assertEqual([c.args[0] for c in kill.call_args_list], asked)

    def test_the_noted_session_belongs_to_one_game(self):
        data = {'open_session': {'id': 'rom:a', 'session': [1, 2]}, 'launching': {'id': 'rom:b', 'session': [3, 4]}}
        self.assertEqual((games.lw_session(data, 'rom:a'), games.lw_session(data, 'rom:b'), games.lw_session(data, 'rom:c')), ([1, 2], [3, 4], None))
        self.assertIsNone(games.lw_session({'open_session': {'id': 'rom:a'}}, 'rom:a'))
        self.assertIsNone(games.lw_session({}, 'rom:a'))

    def test_only_an_emulated_game_keeps_the_shell_in_front(self):
        exe = self.home/'jogo.sh'
        exe.write_text('')
        gid = games.add(str(exe))['added']['id']
        rom = games.blank('rom:a', 'A', 'rom', 'ryujinx a.nsp')
        games.update(lambda d: d['games'].append(rom))
        for which, ends in ((gid, False), ('rom:a', True)):
            with patch.object(games.subprocess, 'Popen') as popen:
                popen.return_value.pid = os.getpid()
                games.launch(which)
            self.assertEqual(popen.call_args_list[0].args[0][2].endswith('\nexit $?'), ends)
            self.assertEqual('session' in games.load()['launching'], ends)

    def test_wrappers_only_when_toggled_and_installed_and_never_for_steam(self):
        game = {'source': 'wine', 'launch': 'wine x.exe', 'gamemode': True, 'mangohud': True}
        with patch.object(games, 'tools', return_value={'gamemode': True, 'mangohud': False}):
            self.assertEqual(games.command_for(game), 'gamemoderun wine x.exe')
            self.assertEqual(games.command_for(dict(game, source='steam', launch='steam steam://rungameid/1')), 'steam steam://rungameid/1')

    def test_a_session_adds_hours_moves_want_to_playing_and_recover_closes_at_the_heartbeat(self):
        exe = self.home/'g.exe'
        exe.write_bytes(b'MZ')
        gid = self.cli('add', '--exe', str(exe))[1]['added']['id']
        def opened(d):
            d['open_session'] = {'id': gid, 'start': 1000, 'seen': 1000 + 5400}
        games.update(opened)
        with patch.object(games, 'pids_of', return_value=[]):
            result = games.recover()
        self.assertEqual((result['session'], result['added_hours']), ('closed', 1.5))
        db = games.load()
        game = db['games'][0]
        self.assertEqual((game['hours'], game['status'], game['last_played'], len(game['sessions'])), (1.5, 'playing', 6400, 1))
        self.assertNotIn('open_session', db)
        self.assertEqual(db['last_session']['hours'], 1.5)

    def test_a_session_nobody_saw_end_is_told_once(self):
        def last(end, **extra):
            games.update(lambda d: d.update(last_session={'id': 'x', 'title': 'X', 'hours': 1, 'end': end}, **extra))
        self.assertEqual(games.recover(), {'session': None})
        last(100)                                                   # de antes do aviso existir: não é notícia
        self.assertEqual(games.recover(), {'session': None})
        last(200, notified=100)
        self.assertEqual(games.recover()['ended']['end'], 200)
        self.assertEqual(games.recover()['ended']['end'], 200)      # até a janela dizer que avisou
        self.assertEqual(games.seen(200), {'notified': 200})
        self.assertEqual(games.recover(), {'session': None})
        self.assertEqual(games.seen(150), {'notified': 200})        # um aviso atrasado não volta atrás
        # Sessão que o próprio recover fecha também é notícia.
        games.update(lambda d: d['games'].append(games.blank('rom:a', 'A', 'rom', 'x')))
        games.update(lambda d: d.update(open_session={'id': 'rom:a', 'start': 300, 'seen': 400}))
        with patch.object(games, 'pids_of', return_value=[]):
            self.assertEqual(games.recover()['ended']['title'], 'A')

    def test_launching_marks_what_is_already_old(self):
        games.update(lambda d: (d['games'].append(games.blank('rom:a', 'A', 'rom', 'x')), d.update(last_session={'end': 50})))
        with patch.object(games.subprocess, 'Popen') as popen:
            popen.return_value.pid = os.getpid()
            games.launch('rom:a')
        self.assertEqual(games.load()['notified'], 50)

    def test_arrange_sets_a_whole_column_in_one_write(self):
        ids = []
        for name in ('a', 'b', 'c'):
            exe = self.home/f'{name}.exe'
            exe.write_bytes(b'MZ')
            ids.append(self.cli('add', '--exe', str(exe))[1]['added']['id'])
        self.assertEqual(self.cli('arrange', 'done', ids[2], ids[0])[0], 0)
        db = {g['id']: g for g in games.load()['games']}
        self.assertEqual([(db[i]['status'], db[i]['order'], db[i]['progress']) for i in (ids[2], ids[0])], [('done', 1, 100), ('done', 2, 100)])
        self.assertEqual(db[ids[1]]['status'], 'want')
        self.assertEqual(self.cli('arrange', 'zerado', ids[1])[0], 1)

    # ---- installers ------------------------------------------------------------------
    def test_clean_name_drops_tags_and_brackets(self):
        self.assertEqual(games.clean_name('Need For Speed Hot Pursuit - [DODI Repack]'), 'Need For Speed Hot Pursuit')
        self.assertEqual(games.clean_name('Hollow_Knight (GOG)'), 'Hollow Knight')
        self.assertEqual(games.clean_name('Dark.Souls.Remastered.SteamGG.net'), 'Dark Souls Remastered')
        self.assertEqual(games.clean_name('Elden Ring v1.10 - FitGirl Repack'), 'Elden Ring')

    def test_the_prefix_folder_comes_from_the_config(self):
        conf = self.home/'.config/lw/config.toml'
        conf.parent.mkdir(parents=True)
        conf.write_text('[games]\nprefix_dir = "~/Prefixos"\n')
        exe = self.home/'jogo/Jogo.exe'
        exe.parent.mkdir()
        exe.write_text('x')
        with patch('shutil.which', return_value='/usr/bin/wine'), patch.object(games.subprocess, 'Popen'):
            self.assertEqual(games.install(str(exe), 'Meu Jogo')['install']['prefix'], str(self.home/'Prefixos/meu-jogo'))
            self.assertEqual(games.add_ready(str(exe), 'Pronto')['added']['prefix'], str(self.home/'Prefixos/pronto'))

    def test_prefixes_are_the_real_ones(self):
        for name in ('.wine', '.wine-x', '.wineold', 'Games/b/pfx', 'Games/A/pfx', 'Games/nada/pfx', 'Games/.oculto/pfx', 'Games/sem'):
            (self.home/name).mkdir(parents=True)
            if name not in ('.wineold', 'Games/nada/pfx'):
                (self.home/name/'system.reg').write_text('')
        (self.home/'.winerc').write_text('')
        self.assertEqual(games.prefixes()['prefixes'], [str(self.home/p) for p in ('.wine', '.wine-x', 'Games/A/pfx', 'Games/b/pfx')])

    def test_installers_one_per_folder_without_redistributables(self):
        down = self.home/'Downloads'
        game = down/'hydra/Jogo Bom - [Repack]'
        (game/'_Redist').mkdir(parents=True)
        for f in ('Setup.exe', 'setup-a.bin', 'Install_Helper.exe'):
            (game/f).write_bytes(b'x')
        (game/'_Redist/vcredist_x64.exe').write_bytes(b'x')
        (down/'GOG_installer.exe').write_bytes(b'x')
        (down/'deep/a/b/c').mkdir(parents=True)
        (down/'deep/a/b/c/setup.exe').write_bytes(b'x')   # four levels down: not looked at
        found = {i['name']: i for i in self.cli('installers')[1]['installers']}
        self.assertEqual(sorted(found), ['GOG installer', 'Jogo Bom'])
        self.assertTrue(found['Jogo Bom']['setup'].endswith('Setup.exe'))
        self.assertIsNone(found['Jogo Bom']['install'])

    def test_loose_installers_in_a_linked_hydra_folder(self):
        disk = self.home/'ssd/Hydra'
        disk.mkdir(parents=True)
        for f in ('setup_jogo_bom_1.0.2.1a_(85691).exe', 'setup_outro_2.0_(1).exe'):
            (disk/f).write_bytes(b'x')
        (self.home/'Downloads').mkdir()
        (self.home/'Downloads/hydra_Jogos').symlink_to(disk)
        found = self.cli('installers')[1]['installers']
        self.assertEqual([i['name'] for i in found], ['Jogo Bom', 'Outro'])

    def test_a_generic_folder_takes_the_name_from_the_one_above(self):
        down = self.home/'Downloads'
        for path in ('Jogo_Bom_2_Win_Setup_EN/Game Files/JogoBom2_1.2_setup.exe', 'Setup/setup.exe'):
            (down/path).parent.mkdir(parents=True)
            (down/path).write_bytes(b'x')
        found = self.cli('installers')[1]['installers']
        self.assertEqual([i['name'] for i in found], ['Jogo Bom 2', 'Setup'])   # nunca "Downloads"
        with patch('shutil.which', return_value='/usr/bin/wine'), patch.object(games.subprocess, 'Popen'):
            self.assertEqual(games.install(found[0]['setup'])['install']['name'], 'Jogo Bom 2')

    # ---- editar: nome e capa ---------------------------------------------------------
    def editable(self):
        exe = self.home/'x.exe'
        exe.write_bytes(b'x')
        gid = self.cli('add', '--exe', str(exe), '--title', 'Game Files')[1]['added']['id']
        class Fake:
            def query(self, endpoint, body):
                if endpoint == 'game_time_to_beats':
                    return [{'normally': 3600 * (20 if '= 7;' in body else 30)}]
                name = body.split('"')[1] if body.startswith('search') else ''
                ids = {'Jogo Bom': 7, 'Outro Jogo': 8}
                return [{'id': ids[name], 'name': name, 'cover': {'image_id': name}}] if name in ids else []
        for p in (patch.object(games, 'Igdb', Fake), patch.object(games, 'played_titles', return_value=[]),
                  patch.object(games, 'http', side_effect=lambda url, *a, **k: b'\xff\xd8\xff' + url.encode())):
            p.start()
            self.addCleanup(p.stop)
        return gid

    def test_a_new_name_brings_its_cover_and_data(self):
        gid = self.editable()
        got = self.cli('edit', gid, '--title', '  Jogo  Bom ')[1]
        first = got['game']
        self.assertEqual((first['title'], first['igdb']['id'], first['est_hours'], got['warnings']), ('Jogo Bom', 7, 20.0, []))
        self.assertIn(b'Jogo Bom', Path(first['cover']).read_bytes())
        second = self.cli('edit', gid, '--title', 'Outro Jogo')[1]['game']
        self.assertEqual((second['igdb']['id'], second['est_hours']), (8, 30.0))
        self.assertNotEqual(second['cover'], first['cover'])       # caminho novo: a janela não mostra a antiga
        self.assertIn(b'Outro Jogo', Path(second['cover']).read_bytes())
        # Um apelido que o IGDB não conhece não apaga o que já se sabia.
        got = self.cli('edit', gid, '--title', 'Apelido')[1]
        self.assertEqual((got['game']['title'], got['game']['igdb']['id'], got['game']['cover']), ('Apelido', 8, second['cover']))
        self.assertEqual(len(got['warnings']), 1)

    def test_my_cover_stays_until_i_ask_for_another(self):
        gid = self.editable()
        mine = self.home/'capa.jpeg'                               # um PNG com nome de JPG
        mine.write_bytes(b'\x89PNG\r\n\x1a\nminha')
        cover = self.cli('edit', gid, '--cover', str(mine))[1]['game']['cover']
        self.assertEqual((Path(cover).suffix, Path(cover).read_bytes()), ('.png', mine.read_bytes()))
        self.assertEqual(self.cli('edit', gid, '--title', 'Jogo Bom')[1]['game']['cover'], cover)
        games.merge(doc := games.load(), [dict(doc['games'][0], cover='/da/fonte.jpg')])
        self.assertEqual(doc['games'][0]['cover'], cover)
        game = self.cli('edit', gid, '--find-cover')[1]['game']
        self.assertIn(b'Jogo Bom', Path(game['cover']).read_bytes())

    def test_edit_refuses_what_makes_no_sense_and_survives_without_igdb(self):
        gid = self.editable()
        text = self.home/'capa.png'
        text.write_text('não é imagem')
        for args in (['--title', ' '], ['--cover', '/nada.png'], ['--cover', str(text)], []):
            self.assertFalse(self.cli('edit', gid, *args)[1]['ok'], args)
        self.assertFalse(self.cli('edit', 'x', '--title', 'Y')[1]['ok'])
        with patch.object(games, 'Igdb', side_effect=OSError('sem rede')):
            got = self.cli('edit', gid, '--title', 'Jogo Bom')[1]
        self.assertEqual(got['game']['title'], 'Jogo Bom')
        self.assertIn('sem rede', got['warnings'][0])

    def test_candidates_prefer_the_game_over_tools(self):
        prefix = self.home/'Games/jogo-bom'
        root = prefix/'drive_c/Games/Jogo Bom'
        (root/'bin').mkdir(parents=True)
        (prefix/'drive_c/windows/system32').mkdir(parents=True)
        (root/'bin/JogoBom.exe').write_bytes(b'x' * 50)
        (root/'Launcher.exe').write_bytes(b'x' * 500)
        (root/'unins000.exe').write_bytes(b'x' * 900)
        (prefix/'drive_c/windows/system32/notepad.exe').write_bytes(b'x' * 900)
        found = [Path(c['exe']).name for c in games.candidates(prefix, time.time() - 30, 'Jogo Bom')]
        self.assertEqual(found, ['JogoBom.exe', 'Launcher.exe'])

    def test_install_flow_records_and_adds_with_its_prefix(self):
        setup = self.home/'Downloads/Jogo/setup.exe'
        setup.parent.mkdir(parents=True)
        setup.write_bytes(b'x')
        with patch('shutil.which', return_value='/usr/bin/wine'), patch.object(games.subprocess, 'Popen') as worker:
            record = self.cli('install', str(setup))[1]['install']
        self.assertEqual((record['state'], record['prefix']), ('running', str(self.home/'Games/jogo')))
        self.assertEqual(worker.call_args.args[0][-2:], ['install-run', str(setup)])
        self.assertFalse(self.cli('install', str(setup))[1]['ok'])   # one at a time
        exe = self.home/'Games/jogo/drive_c/Games/Jogo/Jogo.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'x')
        with patch.object(games.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.assertEqual([Path(c['exe']).name for c in self.cli('install-run', str(setup))[1]['candidates']], ['Jogo.exe'])
        self.assertEqual(games.load()['installs'][str(setup)]['state'], 'done')
        added = self.cli('install-add', str(setup), str(exe))[1]['added']
        self.assertEqual((added['title'], added['prefix']), ('Jogo', str(self.home/'Games/jogo')))
        self.assertEqual(games.load()['installs'][str(setup)]['state'], 'added')
        self.assertTrue(self.cli('install-forget', str(setup))[1]['ok'])
        self.assertNotIn(str(setup), games.load().get('installs', {}))

    # ---- Proton and wrappers ----------------------------------------------------------
    def wrapped(self, have, **flags):
        game = games.wine_entry('/g/pfx/drive_c/Jogo/Jogo.exe', '/g/pfx', 'Jogo', args='-dx11')
        game.update(flags)
        with patch.object(games, 'tools', return_value=dict({'gamemode': False, 'mangohud': False, 'proton': False, 'gamescope': False}, **have)), \
             patch.object(games, 'screen_size', return_value=(1920, 1080, 75)):
            return games.command_for(game)

    def test_wine_by_default_proton_when_on(self):
        self.assertEqual(self.wrapped({}), 'env WINEPREFIX=/g/pfx wine /g/pfx/drive_c/Jogo/Jogo.exe -dx11')
        self.assertEqual(self.wrapped({'proton': True}, proton=True),
                         'env WINEPREFIX=/g/pfx GAMEID=umu-default PROTONPATH=GE-Proton umu-run /g/pfx/drive_c/Jogo/Jogo.exe -dx11')
        # Toggled but umu-run missing: plain Wine, never a broken command.
        self.assertTrue(self.wrapped({}, proton=True).startswith('env WINEPREFIX=/g/pfx wine '))

    def test_wrapper_order_and_fsr(self):
        cmd = self.wrapped({'proton': True, 'gamescope': True, 'mangohud': True, 'gamemode': True},
                           proton=True, gamescope=True, fsr=True, mangohud=True, gamemode=True)
        self.assertTrue(cmd.startswith('gamemoderun gamescope -f -W 1920 -H 1080 -r 75 -w 1440 -h 810 -F fsr -- mangohud env '))
        self.assertNotIn('-F fsr', self.wrapped({'gamescope': True}, gamescope=True))

    def test_proton_helpers_do_not_keep_a_session_open(self):
        for name in ('umu-run', 'reaper', 'gamescope', 'wineserver'):
            self.assertIn(name, games.WINE_SYSTEM)

    # ---- IGDB --------------------------------------------------------------------------
    def test_best_match_wants_the_main_entry_and_refuses_guesses(self):
        results = [{'id': 1, 'name': 'Need for Speed: Hot Pursuit - Remastered'},
                   {'id': 2, 'name': 'Need for Speed: Hot Pursuit', 'parent_game': 9},
                   {'id': 9, 'name': 'Need for Speed: Hot Pursuit', 'total_rating_count': 411},
                   {'id': 3, 'name': 'Need for Speed: Hot Pursuit 2'}]
        self.assertEqual(games.best_match('Need For Speed Hot Pursuit', results)['id'], 9)
        self.assertIsNone(games.best_match('Jogo Inventado', results))

    def test_meta_marks_games_for_two_and_respects_the_hand(self):
        class Api:
            asked = []
            def query(self, endpoint, body):
                if endpoint != 'games': return []
                Api.asked.append(body)
                return [{'id': 1, 'multiplayer_modes': [{'offlinecoop': False}, {'offlinecoop': True, 'offlinecoopmax': 2}]},
                        {'id': 2, 'multiplayer_modes': [{'onlinecoop': True}]}, {'id': 3, 'game_modes': [{'name': 'Split screen'}]},
                        {'id': 4, 'multiplayer_modes': [{'offlinemax': 4}]}]
        entry = lambda n, **more: {'id': f'wine:{n}', 'title': str(n), 'source': 'wine', 'status': 'want', 'igdb': {'id': n, 'name': str(n)}, **more}
        games.data_dir().mkdir(parents=True)
        games.save({'games': [entry(1), entry(2), entry(3), entry(4), entry(5)]})
        games.set_fields('wine:5', ['duo=true'])            # o IGDB não sabe deste
        games.set_fields('wine:4', ['duo=false'])
        with patch.object(games, 'Igdb', Api), patch.object(games, 'played_titles', lambda: []):
            self.assertEqual(games.meta()['matched'], [])   # não é dado novo: nada a anunciar
            games.meta()
        self.assertEqual({g['igdb']['id']: (g['duo'], g['igdb']['local']) for g in games.load()['games']},
                         {1: (True, 2), 2: (False, 0), 3: (True, 2), 4: (False, 4), 5: (True, 0)})
        self.assertEqual(len(Api.asked), 1)                 # pergunta uma vez só

    def test_meta_fills_only_empty_fields(self):
        played = patch.object(games, 'played_titles', return_value=[])
        played.start()
        self.addCleanup(played.stop)
        mine = self.home/'mine.jpg'
        mine.write_bytes(b'x')
        for title, cover in (('Hollow Knight', None), ('Celeste', str(mine)), ('Nada Disso', None)):
            exe = self.home/(title + '.exe')
            exe.write_bytes(b'x')
            self.cli('add', '--exe', str(exe), '--title', title)
        def setup(d):
            for g in d['games']:
                if g['title'] == 'Celeste':
                    g.update(cover=str(mine), est_hours=40.0)
        games.update(setup)
        answers = {'Hollow Knight': [{'id': 11, 'name': 'Hollow Knight', 'genres': [{'name': 'Platform'}], 'cover': {'image_id': 'hk'}, 'similar_games': [21]}],
                   'Celeste': [{'id': 12, 'name': 'Celeste', 'cover': {'image_id': 'ce'}}],
                   'Nada Disso': [{'id': 13, 'name': 'Outra Coisa'}]}
        class Fake:
            def query(self, endpoint, body):
                if endpoint == 'game_time_to_beats':
                    return [{'normally': 27 * 3600, 'completely': 60 * 3600}]
                if body.startswith('search'):
                    return answers[body.split('"')[1]]
                return [{'id': 21, 'name': 'Hollow Knight: Silksong', 'genres': [], 'cover': {'image_id': 'sk'}}]
        with patch.object(games, 'Igdb', Fake), patch.object(games, 'fetch_cover', side_effect=lambda image, gid: f'/covers/{image}.jpg'):
            result = self.cli('meta')[1]
        self.assertEqual((sorted(result['matched']), result['missed']), (['Celeste', 'Hollow Knight'], ['Nada Disso']))
        by = {g['title']: g for g in games.load()['games']}
        self.assertEqual((by['Hollow Knight']['cover'], by['Hollow Knight']['est_hours']), ('/covers/hk.jpg', 27.0))
        self.assertEqual((by['Celeste']['cover'], by['Celeste']['est_hours']), (str(mine), 40.0))   # mine stay
        self.assertEqual(by['Hollow Knight']['igdb']['ttb'], {'normally': 27.0, 'completely': 60.0})
        self.assertNotIn('name', by['Nada Disso']['igdb'])
        self.assertEqual(games.load()['igdb_similar']['21']['name'], 'Hollow Knight: Silksong')
        # Already looked up: a second run does not even ask Twitch for a token.
        with patch.object(games, 'Igdb', side_effect=AssertionError('queried again')):
            self.assertEqual(self.cli('meta')[1], {'ok': True, 'matched': [], 'missed': []})

    def test_played_games_are_looked_up_once_for_the_recommendations(self):
        mine = [{'n': 'Dark Souls', 'hrs': 50, 'plat': True}, {'n': 'Jogo Sem Par', 'hrs': None, 'plat': False}]
        class Fake:
            def query(self, endpoint, body):
                if 'Dark Souls' in body:
                    return [{'id': 5, 'name': 'Dark Souls', 'genres': [{'name': 'Role-playing (RPG)'}], 'similar_games': [77]}]
                if body.startswith('search'):
                    return []
                return [{'id': 77, 'name': 'Lies of P', 'genres': [], 'total_rating': 84.4,
                         'platforms': [{'id': 6, 'abbreviation': 'PC'}, {'id': 167, 'abbreviation': 'PS5'}]}]
        with patch.object(games, 'played_titles', return_value=mine):
            self.assertEqual(self.cli('scan')[1]['played_pending'], 2)
            with patch.object(games, 'Igdb', Fake):
                result = self.cli('meta')[1]
            self.assertEqual(result['played'], {'matched': 1, 'missed': ['Jogo Sem Par']})
            doc = games.load()
            self.assertEqual(doc['played']['Dark Souls']['igdb'], {'id': 5, 'name': 'Dark Souls', 'genres': ['Role-playing (RPG)'], 'similar': [77]})
            self.assertEqual((doc['played']['Dark Souls']['hrs'], doc['played']['Dark Souls']['plat']), (50, True))
            self.assertNotIn('igdb', doc['played']['Jogo Sem Par'])
            self.assertEqual(doc['igdb_similar']['77']['name'], 'Lies of P')
            self.assertEqual((doc['igdb_similar']['77']['pc'], doc['igdb_similar']['77']['platforms']), (True, ['PC', 'PS5']))
            self.assertEqual(self.cli('scan')[1]['played_pending'], 0)
            with patch.object(games, 'Igdb', side_effect=AssertionError('queried again')):
                self.assertEqual(self.cli('meta')[1], {'ok': True, 'matched': [], 'missed': []})

    def test_platforms_say_if_there_is_a_pc_version_and_old_similar_games_are_refreshed(self):
        self.assertEqual(games.platforms_of({'platforms': [{'id': 9, 'abbreviation': 'PS3'}]}), {'platforms': ['PS3'], 'pc': False})
        self.assertEqual(games.platforms_of({'platforms': [{'id': 3, 'abbreviation': 'Linux'}]})['pc'], True)
        self.assertEqual(games.platforms_of({}), {'platforms': [], 'pc': None})
        games.update(lambda d: d.update(igdb_similar={'40': {'name': "Demon's Souls"}}))
        class Fake:
            def query(self, endpoint, body):
                assert 'where id = (40)' in body, body
                return [{'id': 40, 'name': "Demon's Souls", 'platforms': [{'id': 9, 'abbreviation': 'PS3'}]}]
        with patch.object(games, 'played_titles', return_value=[]):
            self.assertEqual(self.cli('scan')[1]['played_pending'], 1)
            with patch.object(games, 'Igdb', Fake):
                self.cli('meta')
            self.assertEqual(games.load()['igdb_similar']['40']['pc'], False)
            self.assertEqual(self.cli('scan')[1]['played_pending'], 0)

    def test_played_add_and_rec_hide_shape_the_recommendations(self):
        games.update(lambda d: d.update(igdb_similar={'77': {'name': 'Lies of P', 'genres': ['RPG'], 'pc': True}}, rec_hidden=['77']))
        class Fake:
            def query(self, endpoint, body):
                if 'where id = 77;' in body:
                    return [{'id': 77, 'name': 'Lies of P', 'genres': [{'name': 'Role-playing (RPG)'}], 'similar_games': [77, 88]}]
                assert 'where id = (88)' in body, body
                return [{'id': 88, 'name': 'Nioh 2', 'platforms': [{'id': 6, 'abbreviation': 'PC'}]}]
        with patch.object(games, 'Igdb', Fake):
            self.assertEqual(self.cli('played-add', '77')[1]['played'], 'Lies of P')
        doc = games.load()
        self.assertEqual(doc['played']['Lies of P']['igdb'], {'id': 77, 'name': 'Lies of P', 'genres': ['Role-playing (RPG)'], 'similar': [77, 88]})
        self.assertTrue(doc['played']['Lies of P']['manual'])
        self.assertEqual((doc['igdb_similar']['88']['name'], doc['rec_hidden']), ('Nioh 2', []))
        # Without an IGDB key it still goes in, with what is known.
        games.update(lambda d: d['igdb_similar'].update({'99': {'name': 'Hades', 'genres': ['Indie']}}))
        with patch.object(games, 'Igdb', side_effect=ValueError('sem chave')):
            self.cli('played-add', '99')
        self.assertEqual(games.load()['played']['Hades']['igdb']['genres'], ['Indie'])
        self.assertEqual(self.cli('played-add', '5')[0], 1)               # not a suggestion
        self.assertEqual(self.cli('rec-hide', '88')[1]['hidden'], 1)
        self.assertEqual(self.cli('rec-hide', '88')[1]['hidden'], 1)      # once
        self.assertEqual(self.cli('rec-hide', '--clear')[1]['hidden'], 0)

    def test_done_and_complete_get_their_dates_once(self):
        exe = self.home/'j.exe'
        exe.write_bytes(b'x')
        gid = self.cli('add', '--exe', str(exe), '--title', 'J')[1]['added']['id']
        with patch.object(games.time, 'time', return_value=1000):
            self.cli('set', gid, 'status=done', 'complete=true')
        with patch.object(games.time, 'time', return_value=2000):
            self.cli('set', gid, 'status=done', 'complete=true')
        g = games.load()['games'][0]
        self.assertEqual((g['done_at'], g['complete_at'], g['complete']), (1000, 1000, True))

    # ---- ready games (Hydra downloads) ---------------------------------------------------
    def test_ready_games_skip_library_installers_and_redist(self):
        hydra = self.home/'Downloads/hydra_Jogos'
        game = hydra/'Dark.Souls.Remastered.SteamGG.net/Dark.Souls.Remastered.SteamGG.net'
        for sub in ('_Redist', 'Uninstall'):
            (game/sub).mkdir(parents=True)
        (game/'DarkSoulsRemastered.exe').write_bytes(b'x' * 90)
        (game/'_Redist/vcredist_x86.exe').write_bytes(b'x' * 900)
        (game/'Uninstall/unins000.exe').write_bytes(b'x' * 900)
        (game/'Launcher.exe').write_bytes(b'x' * 10)
        (hydra/'Outro Jogo - [Repack]').mkdir(parents=True)
        (hydra/'Outro Jogo - [Repack]/setup.exe').write_bytes(b'x')
        out = self.cli('installers')[1]
        ready = {r['name']: [Path(c['exe']).name for c in r['candidates']] for r in out['ready']}
        self.assertEqual(ready, {'Dark Souls Remastered': ['DarkSoulsRemastered.exe', 'Launcher.exe']})
        self.assertEqual([i['name'] for i in out['installers']], ['Outro Jogo'])
        exe = str(game/'DarkSoulsRemastered.exe')
        with patch('shutil.which', return_value='/usr/bin/umu-run'):
            added = self.cli('add-ready', exe, '--name', 'Dark Souls Remastered')[1]['added']
        self.assertEqual((added['prefix'], added['proton']), (str(self.home/'Games/dark-souls-remastered'), True))
        self.assertEqual(self.cli('installers')[1]['ready'], [])

    def test_install_without_worker_is_not_running_forever(self):
        def stuck(d):
            d.setdefault('installs', {})['/x/setup.exe'] = {'name': 'X', 'state': 'running', 'started': 1, 'prefix': '/p'}
        games.update(stuck)
        with patch.object(games, 'worker_alive', return_value=False):
            listed = self.cli('installers')[1]['installers']
        self.assertEqual(listed[0]['install']['state'], 'failed')

    def test_new_windows_games_use_proton_when_umu_exists(self):
        with patch('shutil.which', return_value='/usr/bin/umu-run'):
            self.assertTrue(games.wine_entry('/g/Jogo.exe')['proton'])
            self.assertFalse(games.wine_entry('/g/jogo.sh')['proton'])
        with patch('shutil.which', return_value=None):
            self.assertFalse(games.wine_entry('/g/Jogo.exe')['proton'])

    def test_changing_the_prefix_changes_the_command(self):
        exe = self.home/'Jogo Bom.exe'
        exe.write_bytes(b'x')
        gid = self.cli('add', '--exe', str(exe), '--prefix', str(self.home/'.wine'))[1]['added']['id']
        game = self.cli('set', gid, 'prefix=' + str(self.home/'Games/jogo bom'))[1]['game']
        self.assertEqual(game['prefix'], str(self.home/'Games/jogo bom'))
        self.assertIn("WINEPREFIX='%s' wine" % (self.home/'Games/jogo bom'), game['launch'])
        self.assertNotIn('.wine', game['launch'])

    def test_steam_id_beside_the_game_turns_on_its_protonfixes(self):
        folder = self.home/'Jogo'
        (folder/'steam_settings').mkdir(parents=True)
        (folder/'steam_settings/steam_appid.txt').write_text('570940\n')
        game = games.wine_entry(str(folder/'bin/Jogo.exe'), '/p', 'Jogo')
        game['proton'] = True
        with patch.object(games, 'tools', return_value={'gamemode': False, 'mangohud': False, 'proton': True, 'gamescope': False}):
            self.assertIn('GAMEID=umu-570940 ', games.command_for(game))
            game['steam_appid'] = 1245620
            self.assertIn('GAMEID=umu-1245620 ', games.command_for(game))

    def test_controller_mappings_reach_the_game(self):
        (self.home/'data/lw').mkdir(parents=True, exist_ok=True)
        (self.home/'data/lw/controllers.txt').write_text('# meu controle\n03000000373500004110000000000000,Pad,a:b0,platform:Linux,\n\nlixo\n')
        exe = self.home/'j.exe'
        exe.write_bytes(b'x')
        gid = self.cli('add', '--exe', str(exe))[1]['added']['id']
        with patch.object(games.subprocess, 'Popen') as popen:
            self.cli('launch', gid)
        env = popen.call_args_list[0].kwargs['env']
        self.assertEqual(env['SDL_GAMECONTROLLERCONFIG'], '03000000373500004110000000000000,Pad,a:b0,platform:Linux,')

    # ---- emulators by console folder -----------------------------------------------------
    def test_console_folders_pick_the_emulator(self):
        roms = self.home/'Jogos/ROMs'
        emus = self.home/'Jogos/Emuladores'
        for d in ('ps2', 'gamecube', 'ps1', 'snes', 'switch', 'psp'):
            (roms/d).mkdir(parents=True)
        emus.mkdir(parents=True)
        old, new = emus/'pcsx2-v2.6.0.AppImage', emus/'pcsx2-v2.8.2-linux-appimage-x64-Qt.AppImage'
        old.write_bytes(b'x'); new.write_bytes(b'x')
        os.utime(old, (1, 1))
        (roms/'ps2/God of War (USA).iso').write_bytes(b'x')
        (roms/'gamecube/Wind Waker.iso').write_bytes(b'x')
        (roms/'psp/Monster Hunter Freedom Unite.iso').write_bytes(b'x')
        (roms/'ps1/Crash (USA).cue').write_text('FILE "Crash (USA).bin" BINARY\n')
        (roms/'ps1/Crash (USA).bin').write_bytes(b'x')
        (roms/'snes/Super Mario World (USA) [!].sfc').write_bytes(b'x')
        (roms/'snes/Super Mario World.srm').write_bytes(b'x')      # a save, not a game
        (roms/'switch/MHGU.nsp').write_bytes(b'x')
        found = {g['title']: g for g in games.scan_roms()}
        self.assertEqual(sorted(found), ['Crash', 'God of War', 'MHGU', 'Monster Hunter Freedom Unite', 'Super Mario World', 'Wind Waker'])
        self.assertIn(str(new), found['God of War']['launch'])
        self.assertIn('-batch -nogui -fullscreen --', found['God of War']['launch'])
        self.assertTrue(found['Wind Waker']['launch'].startswith('dolphin-emu -b -e '))
        self.assertTrue(found['Monster Hunter Freedom Unite']['launch'].startswith('PPSSPPSDL '))
        self.assertIn('mednafen_psx_hw_libretro.so', found['Crash']['launch'])
        self.assertTrue(found['Crash']['launch'].endswith('Crash (USA).cue\''))
        self.assertTrue(found['MHGU']['launch'].startswith('ryujinx '))
        self.assertEqual((found['God of War']['system'], found['God of War']['system_name']), ('ps2', 'PlayStation 2'))


    def test_ps4_dump_folder_runs_in_shadps4(self):
        import struct
        game = self.home/'Jogos/ROMs/ps4/CUSA03173'
        (game/'sce_sys').mkdir(parents=True)
        (game/'dvdroot_ps4').mkdir()
        (game/'eboot.bin').write_bytes(b'x')
        (game/'dvdroot_ps4/data.bin').write_bytes(b'x')          # game data, not a game
        (game/'sce_sys/icon0.png').write_bytes(b'png')
        keys, vals = b'TITLE\0TITLE_ID\0', b'Bloodborne\0\0CUSA03173\0\0\0'
        index = struct.pack('<HHIII', 0, 0x0204, 11, 12, 0) + struct.pack('<HHIII', 6, 0x0204, 10, 12, 12)
        head = b'\0PSF' + struct.pack('<IIII', 0x101, 20 + len(index), 20 + len(index) + len(keys), 2)
        (game/'sce_sys/param.sfo').write_bytes(head + index + keys + vals)
        emus = self.home/'Jogos/Emuladores'
        emus.mkdir(parents=True)
        (emus/'shadps4-sdl-0.21.0.AppImage').write_bytes(b'x')
        found = games.scan_roms()
        self.assertEqual([g['title'] for g in found], ['Bloodborne'])
        g = found[0]
        self.assertEqual((g['system'], g['system_name']), ('ps4', 'PlayStation 4'))
        self.assertIn('shadps4-sdl-0.21.0.AppImage', g['launch'])
        self.assertTrue(g['launch'].endswith(f"-f true -g {game/'eboot.bin'}"))
        self.assertEqual(g['cover'], str(game/'sce_sys/icon0.png'))


if __name__ == '__main__':
    unittest.main()
