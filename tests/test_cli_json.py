"""JSON envelope and launcher behaviour of the GUI command layer."""
# Testes dos subcomandos "lw ... --json" (o contrato entre a GUI e o Python).
import json
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'extras'))
import agents
import cli
import cmd_games
import cmd_music
import cmd_system
import terminal
from theme import theme


def running(pid):
    """True se o processo existe e não é um zumbi esperando o init."""
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] != 'Z'
    except OSError:
        return False


class Envelope(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)
        (self.state/'palette-a').mkdir()
        (self.state/'current').symlink_to('palette-a')
        patcher = patch.object(theme,'STATE',self.state)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, *argv):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main(list(argv))
        return code, json.loads(out.getvalue())

    def test_status_reports_sync_state_and_lock_flags(self):
        image = self.state/'a.png'
        image.touch()
        (self.state/'lock-tested').touch()
        with patch.object(theme,'selected_wallpaper',return_value=image), patch.object(theme,'current_wallpaper',return_value=image):
            code, result = self.run_cli('status','--json')
        self.assertEqual(code,0)
        self.assertTrue(result['ok'])
        self.assertEqual(result['data']['generation'],'palette-a')
        self.assertTrue(result['data']['wallpaper']['in_sync'])
        self.assertEqual(result['data']['lock'],{'enabled':False,'tested':True})

    def test_missing_wallpaper_is_not_in_sync(self):
        with patch.object(theme,'selected_wallpaper',return_value=None), patch.object(theme,'current_wallpaper',return_value=None):
            self.assertFalse(self.run_cli('status','--json')[1]['data']['wallpaper']['in_sync'])

    def test_failure_keeps_stderr_and_exits_one(self):
        error = subprocess.CalledProcessError(1,'noctalia',stderr=' socket gone\n')
        with patch.object(theme,'current_wallpaper',side_effect=error):
            code, result = self.run_cli('status','--json')
        self.assertEqual(code,1)
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['stderr'],'socket gone')

    def test_modules_list_aligns_the_name_column(self):
        data=[{'name':'SISTEMA','enabled':True,'required':True},{'name':'DISPOSITIVOS','enabled':False,'required':False}]
        lines=cli.modules_text(data).splitlines()
        self.assertEqual(lines,['ligado     sistema       SISTEMA (obrigatório)','desligado  dispositivos  DISPOSITIVOS'])

    def test_failure_without_json_says_lw(self):
        error = subprocess.CalledProcessError(1,'noctalia',stderr=' socket gone\n')
        out, err = StringIO(), StringIO()
        with patch.object(theme,'current_wallpaper',side_effect=error), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main(['status']),1)
        self.assertTrue(err.getvalue().startswith('lw: '),err.getvalue())


class Wallpapers(Envelope):
    def setUp(self):
        super().setUp()
        from PIL import Image
        self.folder = self.state/'walls'
        self.folder.mkdir()
        self.image = self.folder/'a b#1.png'
        Image.new('RGB',(1000,500),'red').save(self.image)
        self.other = self.folder/'broken.png'
        self.other.write_text('not an image')
        cache = patch.object(cmd_system,'THUMBS',self.state/'thumbs')
        cache.start()
        self.addCleanup(cache.stop)
        walls = patch.object(theme,'images',return_value=[self.image,self.other])
        walls.start()
        self.addCleanup(walls.stop)

    def thumbs(self):
        out = StringIO()
        with redirect_stdout(out):
            cli.main(['wallpaper','thumbs'])
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_list_marks_active_through_symlink(self):
        link = self.state/'link.png'
        link.symlink_to(self.image)
        with patch.object(theme,'current_wallpaper',return_value=link), patch.object(theme,'library',return_value=(self.folder,False)):
            data = self.run_cli('wallpaper','list','--json')[1]['data']
        self.assertEqual([i['active'] for i in data['images']],[True,False])

    def test_list_reports_resolution_and_size_and_survives_a_broken_image(self):
        with patch.object(theme,'current_wallpaper',return_value=None), patch.object(theme,'library',return_value=(self.folder,False)):
            good, broken = self.run_cli('wallpaper','list','--json')[1]['data']['images']
        from PIL import Image
        with Image.open(self.image) as image:
            self.assertEqual(good['size'],list(image.size))
        self.assertEqual(good['bytes'],self.image.stat().st_size)
        self.assertIsNone(broken['size'])

    def test_thumbs_stream_skip_cached_and_report_broken_image(self):
        from PIL import Image
        first = self.thumbs()
        self.assertEqual(len(first),2)
        self.assertIn('error',first[1])
        with Image.open(first[0]['thumb']) as thumb:
            self.assertEqual(thumb.size,(cmd_system.THUMB_SIZE,200))
        self.assertEqual([line['path'] for line in self.thumbs()],[str(self.other)])
        self.assertEqual(list((self.state/'thumbs').glob('*.tmp')),[])

    def test_changed_image_gets_new_thumb(self):
        before = cmd_system.thumb_path(self.image)
        os.utime(self.image,(1,1))
        self.assertNotEqual(cmd_system.thumb_path(self.image),before)

    def apply(self, result, effective):
        with patch.object(theme,'apply_choice',return_value=result) as choice, patch.object(theme,'current_wallpaper',return_value=effective), \
             patch.object(cmd_system.signal,'signal') as block:
            outcome = self.run_cli('wallpaper','apply',str(self.image),'--json')
        return outcome, choice, block

    def test_apply_survives_gui_closing_and_reports_effective(self):
        (code, result), choice, block = self.apply('matugen',self.image)
        self.assertEqual(code,0)
        self.assertEqual(result['warnings'],[])
        self.assertEqual(result['data']['effective'],str(self.image))
        choice.assert_called_once_with(self.image)
        block.assert_any_call(cmd_system.signal.SIGTERM,cmd_system.signal.SIG_IGN)

    def test_apply_warns_on_kept_palette_and_other_image(self):
        self.assertEqual(len(self.apply('kept-last-palette',self.other)[0][1]['warnings']),2)

    def test_apply_missing_file_fails_before_touching_anything(self):
        with patch.object(theme,'apply_choice') as choice:
            code, result = self.run_cli('wallpaper','apply','/missing.png','--json')
        self.assertEqual((code,result['error']['code']),(1,'not_found'))
        choice.assert_not_called()


class Palette(Envelope):
    def setUp(self):
        super().setUp()
        (self.state/'palette-b').mkdir()
        (self.state/'previous').symlink_to('palette-b')
        self.write('palette-a',{'accent':'#111111'},'/a.png')
        self.write('palette-b',{'accent':'#222222'},'/b.png')

    def write(self, folder, colors, wallpaper):
        (self.state/folder/'palette.json').write_text(json.dumps({'colors':colors,'generator':'matugen','wallpaper':wallpaper}))

    def test_show_includes_previous_and_restore_state(self):
        data = self.run_cli('palette','show','--json')[1]['data']
        self.assertEqual(data['previous']['colors'],{'accent':'#222222'})
        self.assertTrue(data['can_restore'])
        self.assertFalse(data['emergency'])

    def test_identical_previous_cannot_be_restored(self):
        self.write('palette-b',{'accent':'#111111'},'/a.png')
        with patch.object(theme,'restore_previous') as restore:
            code, result = self.run_cli('palette','restore','--json')
        self.assertEqual((code,result['error']['code']),(1,'invalid'))
        restore.assert_not_called()

    def test_restore_syncs_greeter_and_warns_about_other_wallpaper(self):
        with patch.object(theme,'restore_previous',return_value='palette-b'), patch.object(theme,'sync_greeter') as sync, patch.object(cmd_system.signal,'signal'):
            result = self.run_cli('palette','restore','--json')[1]
        sync.assert_called_once()
        self.assertEqual(len(result['warnings']),1)

    def test_regenerate_warns_and_skips_greeter_when_palette_was_kept(self):
        with patch.object(theme,'regenerate',return_value='kept-last-palette'), patch.object(theme,'sync_greeter') as sync, patch.object(cmd_system.signal,'signal'):
            result = self.run_cli('palette','regenerate','--json')[1]
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['warnings']),1)
        sync.assert_not_called()

    def test_scheme_is_kept_and_unknown_ones_are_refused(self):
        self.assertEqual(theme.scheme(),'scheme-neutral')
        theme.set_scheme('scheme-vibrant')
        self.assertEqual(theme.scheme(),'scheme-vibrant')
        with self.assertRaises(ValueError):
            theme.set_scheme('scheme-made-up')
        (self.state/'scheme').write_text('garbage\n')
        self.assertEqual(theme.scheme(),'scheme-neutral')

    def test_default_scheme_keeps_the_old_fingerprint(self):
        import hashlib
        image = self.state/'a.png'
        image.write_bytes(b'x')
        stat = image.stat()
        old = hashlib.sha256(f'{image.resolve()}:{stat.st_size}:{stat.st_mtime_ns}:neutral-v4'.encode()).hexdigest()
        self.assertEqual(theme.fingerprint(image),old)
        theme.set_scheme('scheme-expressive')
        self.assertNotEqual(theme.fingerprint(image),old)

    def test_regenerate_with_scheme_saves_it_or_rolls_it_back(self):
        with patch.object(theme,'regenerate',return_value='matugen 4.2 / scheme-vibrant / dark'), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.assertTrue(self.run_cli('palette','regenerate','--scheme','vibrant','--json')[1]['ok'])
        self.assertEqual(theme.scheme(),'scheme-vibrant')
        with patch.object(theme,'regenerate',return_value='kept-last-palette'), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.run_cli('palette','regenerate','--scheme','expressive','--json')
        self.assertEqual(theme.scheme(),'scheme-vibrant')


class Profile(Envelope):
    def set_profile(self, name, previous=None):
        (self.state/'profile').write_text(name+'\n')
        if previous:
            (self.state/'previous-profile').write_text(previous+'\n')

    def test_differences_come_from_the_files_that_apply_the_profiles(self):
        rows = {r['setting']:r for r in cmd_system.profile_differences()}
        self.assertEqual(rows['hyprland animations']['refined'],'on')
        self.assertEqual(rows['workspace switch']['minimal'],'instant')
        self.assertRegex(rows['workspace switch']['refined'],r'^slide \d+ ms$')
        self.assertEqual(rows['noctalia shell.animation.enabled']['minimal'],'off')
        self.assertEqual(rows['greeter waits for colors']['refined'],f'{theme.GREETER_SETTLE} s')
        # Settings equal in both profiles never appear.
        self.assertFalse(any('rounding' in name or 'font' in name for name in rows))

    def test_active_profile_keeps_history(self):
        self.set_profile('refined','minimal')
        with patch.object(cmd_system.profiles,'switch') as switch:
            data = self.run_cli('profile','set','refined','--json')[1]['data']
        switch.assert_not_called()
        self.assertEqual((data['changed'],data['previous']),(False,'minimal'))

    def test_switch_survives_gui_closing(self):
        self.set_profile('refined')
        with patch.object(cmd_system.profiles,'switch') as switch, patch.object(cmd_system.signal,'signal') as block:
            self.assertTrue(self.run_cli('profile','set','minimal','--json')[1]['data']['changed'])
        switch.assert_called_once_with('minimal')
        block.assert_any_call(cmd_system.signal.SIGTERM,cmd_system.signal.SIG_IGN)

    def test_restore_without_history_is_a_clean_error(self):
        self.set_profile('refined')
        code, result = self.run_cli('profile','restore','--json')
        self.assertEqual((code,result['ok']),(1,False))


class Greeter(Envelope):
    def test_auto_toggles_the_flag_used_by_the_restore_script(self):
        self.assertTrue(self.run_cli('greeter','auto','on','--json')[1]['data']['auto_sync'])
        self.assertTrue((self.state/'greeter-sync').exists())
        self.run_cli('greeter','auto','off','--json')
        self.assertFalse((self.state/'greeter-sync').exists())

    def test_manual_sync_failure_is_reported(self):
        with patch.object(theme,'sync_greeter',return_value='failed') as sync, patch.object(cmd_system.signal,'signal'):
            code, result = self.run_cli('greeter','sync','--json')
        sync.assert_called_once_with(force=True)
        self.assertEqual((code,result['ok']),(1,False))

    def test_sync_warnings_list_the_steps_that_were_not_ok(self):
        steps = [{'step':'palette','status':'OK','detail':'x'},{'step':'greeter','status':'WARN','detail':'failed'}]
        with patch.object(theme,'sync_all',return_value=steps), patch.object(cmd_system.signal,'signal'):
            result = self.run_cli('sync','--json')[1]
        self.assertEqual(result['warnings'],['greeter: failed'])

    def test_busy_lock_has_its_own_error_code(self):
        with patch.object(theme,'sync_all',side_effect=TimeoutError('busy')), patch.object(cmd_system.signal,'signal'):
            self.assertEqual(self.run_cli('sync','--json')[1]['error']['code'],'busy')


class Shortcuts(Envelope):
    TEXT = """local mainMod = "SUPER"
local noctCall = "noctalia msg "
local launchPrefix = "uwsm app -- "
-- Windows
hl.bind(mainMod .. " + Q",    hl.dsp.window.close())
hl.bind(mainMod .. " + E",    hl.dsp.exec_cmd(launchPrefix .. FILES))
-- Shell
hl.bind(mainMod .. " + Tab",  hl.dsp.exec_cmd(noctCall .. "window-switcher"))
hl.bind(mainMod .. " + Z",    hl.dsp.exec_cmd("hyprctl kill"), { locked = true })
"""

    def setUp(self):
        super().setUp()
        self.file = self.state/'binds.lua'
        self.file.write_text(self.TEXT)
        hypr = patch.object(cmd_system.shortcuts,'live_conflict',return_value=False)
        self.conflict = hypr.start()
        self.addCleanup(hypr.stop)

    def listing(self):
        return self.run_cli('shortcuts','list','--json','--file',str(self.file))[1]['data']

    def change(self, line, *extra):
        data = self.listing()
        return self.run_cli('shortcuts','set','--line',str(line),'--revision',data['revision'],*extra,'--json','--file',str(self.file))

    def test_list_exposes_only_real_commands_and_their_sections(self):
        binds = {b['key']:b for b in self.listing()['binds']}
        self.assertIsNone(binds['SUPER + Q']['command'])
        self.assertIsNone(binds['SUPER + E']['command'])
        self.assertEqual(binds['SUPER + Tab']['command'],'window-switcher')
        self.assertEqual(binds['SUPER + Tab']['section'],'Shell')

    def test_command_edit_keeps_prefix_and_options(self):
        self.change(7,'--command','launcher-toggle')
        self.assertIn('hl.dsp.exec_cmd(noctCall .. "launcher-toggle"))',self.file.read_text())
        self.change(8,'--command','hyprctl reload')
        self.assertIn('hl.dsp.exec_cmd("hyprctl reload"), { locked = true })',self.file.read_text())

    def test_dispatcher_and_variable_commands_are_refused_untouched(self):
        for line in (4,5):
            code, result = self.change(line,'--command','firefox')
            self.assertEqual((code,result['ok']),(1,False))
        self.assertEqual(self.file.read_text(),self.TEXT)

    def test_replace_turns_a_dispatcher_into_a_plain_command(self):
        self.assertEqual(self.change(4,'--command','noctalia msg volume-down','--replace')[0],0)
        self.assertIn('hl.bind(mainMod .. " + Q",    hl.dsp.exec_cmd("noctalia msg volume-down"))',self.file.read_text())
        self.assertEqual(self.file.read_text().count('\n'),self.TEXT.count('\n'))

    def test_delete_removes_only_that_line_and_keeps_a_backup(self):
        code, result = self.run_cli('shortcuts','delete','--line','4','--revision',self.listing()['revision'],'--json','--file',str(self.file))
        self.assertEqual((code,result['ok']),(0,True))
        self.assertEqual(self.file.read_text(),self.TEXT.replace('hl.bind(mainMod .. " + Q",    hl.dsp.window.close())\n',''))
        self.assertEqual(Path(result['data']['backup']).read_text(),self.TEXT)
        # Not a bind line (a comment) and a stale revision are refused.
        self.assertFalse(self.run_cli('shortcuts','delete','--line','3','--revision',self.listing()['revision'],'--json','--file',str(self.file))[1]['ok'])
        self.assertFalse(self.run_cli('shortcuts','delete','--line','4','--revision','x','--json','--file',str(self.file))[1]['ok'])

    def test_key_edit_works_on_a_dispatcher(self):
        self.assertEqual(self.change(4,'--key','SHIFT + Q')[0],0)
        self.assertIn('hl.dsp.window.close()',self.file.read_text())
        self.assertIn('" + SHIFT + Q"',self.file.read_text())

    def test_conflicts_are_refused_in_the_file_and_in_the_running_session(self):
        self.assertFalse(self.change(4,'--key','Tab')[1]['ok'])
        self.conflict.return_value = True
        self.assertFalse(self.change(4,'--key','BackSpace')[1]['ok'])
        self.assertEqual(self.file.read_text(),self.TEXT)

    def test_display_puts_super_first_and_keeps_key_spelling(self):
        self.assertEqual(cmd_system.shortcuts.display_key('mainMod .. " + SHIFT + mouse_up"'),'SUPER + SHIFT + mouse_up')
        self.assertEqual(cmd_system.shortcuts.display_key('mainMod .. " + ALT + BackSpace"'),'SUPER + ALT + BackSpace')

    def test_editing_the_displayed_text_never_doubles_super(self):
        self.change(4,'--key','SHIFT + SUPER + mouse_up')
        self.assertIn('mainMod .. " + SHIFT + mouse_up"',self.file.read_text())

    def test_stale_revision_is_refused(self):
        code, result = self.run_cli('shortcuts','set','--line','4','--revision','old','--key','W','--json','--file',str(self.file))
        self.assertEqual((code,result['error']['code']),(1,'invalid'))

    def test_backup_can_be_listed_and_restored(self):
        self.change(4,'--key','W')
        backups = self.run_cli('shortcuts','backups','--json','--file',str(self.file))[1]['data']['backups']
        self.assertEqual(len(backups),1)
        self.assertTrue(self.run_cli('shortcuts','restore',backups[0]['path'],'--json','--file',str(self.file))[1]['ok'])
        self.assertEqual(self.file.read_text(),self.TEXT)

    def test_restore_refuses_unrelated_file(self):
        self.assertFalse(self.run_cli('shortcuts','restore','/etc/passwd','--json','--file',str(self.file))[1]['ok'])

    def test_check_finds_duplicates_and_bad_lua(self):
        self.file.write_text(self.TEXT+'hl.bind(mainMod .. " + Q", hl.dsp.window.close())\n')
        self.assertEqual(self.run_cli('shortcuts','check','--json','--file',str(self.file))[1]['data']['duplicates'],['SUPER + Q'])
        self.file.write_text('hl.bind(')
        self.assertFalse(self.run_cli('shortcuts','check','--json','--file',str(self.file))[1]['ok'])


class LiveConflict(unittest.TestCase):
    def active(self, *binds):
        return subprocess.CompletedProcess([],0,stdout=json.dumps(list(binds)))

    def test_same_key_needs_same_modifiers(self):
        with patch.object(cmd_system.shortcuts.subprocess,'run',return_value=self.active({'modmask':64,'key':'BackSpace','keycode':0})):
            self.assertTrue(cmd_system.shortcuts.live_conflict(('SUPER','BACKSPACE')))
            self.assertFalse(cmd_system.shortcuts.live_conflict(('ALT','SUPER','BACKSPACE')))

    def test_number_row_binds_are_matched_by_keycode(self):
        with patch.object(cmd_system.shortcuts.subprocess,'run',return_value=self.active({'modmask':64,'key':'','keycode':10})):
            self.assertTrue(cmd_system.shortcuts.live_conflict(('SUPER','1')))

    def test_no_session_means_no_live_conflict(self):
        with patch.object(cmd_system.shortcuts.subprocess,'run',side_effect=FileNotFoundError):
            self.assertFalse(cmd_system.shortcuts.live_conflict(('SUPER','Q')))


class Lock(Envelope):
    def setUp(self):
        super().setUp()
        (self.state/'palette-a'/'palette.json').write_text('{"colors":{},"generator":"matugen"}')
        (self.state/'palette-a'/'lockscreen.toml').write_text('[lockscreen]\ntint_intensity = 0.6\nwallpaper = "/w.png"\n')
        self.monitors = [{'name':'HDMI-A-1','width':1920,'height':1080,'scale':1}]

    def command(self, args, **kwargs):
        if args[:2] == ['hyprctl','-j']:
            return json.dumps(self.monitors)
        return json.dumps({'locked':False})

    def stamp(self, name, age):
        path = self.state/name
        path.write_text(json.dumps(self.monitors) if name.endswith('.json') else 'x')
        os.utime(path,(1000-age,1000-age))

    def test_real_lock_commands_need_explicit_confirmation(self):
        with patch.object(cmd_system.lockscreen,'run_trial') as trial, patch.object(cmd_system.lockscreen,'activate') as activate:
            self.assertFalse(self.run_cli('lock','trial','--json')[1]['ok'])
            self.assertFalse(self.run_cli('lock','activate','--json')[1]['ok'])
        trial.assert_not_called()
        activate.assert_not_called()

    def test_trial_survives_gui_closing_and_logs_failure(self):
        with patch.object(cmd_system.lockscreen,'run_trial',side_effect=RuntimeError('Lock was not confirmed')), patch.object(cmd_system.signal,'signal') as block:
            code, result = self.run_cli('lock','trial','--confirm','--json')
        self.assertEqual((code,result['ok']),(1,False))
        block.assert_any_call(cmd_system.signal.SIGTERM,cmd_system.signal.SIG_IGN)
        self.assertIn('Lock was not confirmed',(self.state/'actions.jsonl').read_text())

    def test_trial_is_valid_only_for_the_layout_it_saw(self):
        self.stamp('lock-displays.json',20)
        self.stamp('lock-tested',10)
        self.assertTrue(cmd_system.lockscreen.tested())
        self.stamp('lock-displays.json',5)
        self.assertFalse(cmd_system.lockscreen.tested())
        with self.assertRaises(RuntimeError):
            cmd_system.lockscreen.activate()

    def test_same_monitors_keep_the_trial_and_new_ones_invalidate_it(self):
        self.stamp('lock-displays.json',20)
        self.stamp('lock-tested',10)
        with patch.object(theme,'command',side_effect=self.command):
            cmd_system.lockscreen.capture_displays()
            self.assertTrue(cmd_system.lockscreen.tested())
            self.monitors = [{'name':'DP-1','width':2560,'height':1440,'scale':1}]
            cmd_system.lockscreen.capture_displays()
        self.assertFalse(cmd_system.lockscreen.tested())

    def test_status_reads_candidate_and_session(self):
        with patch.object(theme,'command',side_effect=self.command):
            data = self.run_cli('lock','status','--json')[1]['data']
        self.assertEqual((data['effective_dim'],data['session_locked'],data['enabled']),(.6,False,False))

    def test_dim_accepts_the_slider_steps_and_nothing_else(self):
        for level in ('10','50','57','90'):
            with patch.object(sys,'stderr',StringIO()), self.assertRaises(SystemExit):
                cli.main(['lock','dim',level])
        with patch.object(cmd_system.lockscreen,'set_dim',return_value=.65) as set_dim:
            self.assertTrue(self.run_cli('lock','dim','65','--json')[1]['ok'])
        set_dim.assert_called_once_with(.65)

    def test_candidate_is_not_published_from_a_missing_palette(self):
        (self.state/'palette-a'/'palette.json').unlink()
        with patch.object(theme,'activate') as activate:
            self.assertFalse(self.run_cli('lock','update','--json')[1]['ok'])
        activate.assert_not_called()


class Backups(Envelope):
    def setUp(self):
        super().setUp()
        root = patch.object(theme,'ROOT',self.state)
        root.start()
        self.addCleanup(root.stop)
        self.root = self.state/'backups'

    def add(self, name, *files, manifest=None):
        path = self.root/name
        path.mkdir(parents=True)
        for item in files:
            (path/item).mkdir()
        if manifest is not None:
            (path/'manifest.json').write_text(json.dumps(manifest))
        return path

    def listed(self):
        return {b['name']:b for b in self.run_cli('backups','list','--json')[1]['data']['backups']}

    def test_each_format_points_to_its_own_tool(self):
        self.add('rice-final-1','project','theme',manifest=[{'path':'/x'}])
        self.add('phase3-1',manifest=[{'path':'/x','backup':'/y'}])
        self.add('lock-visual-1')
        self.add('gui-fase0-1')
        data = self.listed()
        self.assertIn('scripts/restore.py',data['rice-final-1']['command'])
        self.assertIn('scripts/restore.py',data['phase3-1']['command'])
        self.assertIn('lock-restore',data['lock-visual-1']['command'])
        self.assertEqual((data['gui-fase0-1']['kind'],data['gui-fase0-1']['command']),('snapshot',None))

    def test_empty_manifest_has_nothing_to_restore(self):
        self.add('old',manifest=[])
        self.assertIsNone(self.listed()['old']['command'])

    def test_missing_folder_is_an_empty_list_for_a_fresh_clone(self):
        result = self.run_cli('backups','list','--json')[1]
        self.assertEqual((result['ok'],result['data']['backups'],result['data']['recovery']['full']),(True,[],None))

    def test_newest_full_backup_is_the_recovery_command(self):
        old = self.add('rice-final-old','theme',manifest=[{'path':'/x'}])
        os.utime(old,(1,1))
        self.add('rice-final-new','theme',manifest=[{'path':'/x'}])
        self.assertIn('rice-final-new',self.run_cli('backups','list','--json')[1]['data']['recovery']['full'])


class Launcher(unittest.TestCase):
    """lw gui|music|games against a fake running window (qs ipc answers)."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name)/'lw/config.toml'
        self.config.parent.mkdir()
        # A escolha de módulos de quem roda os testes não entra aqui.
        env = patch.dict(os.environ,{'XDG_CONFIG_HOME':temp.name})
        env.start()
        self.addCleanup(env.stop)

    def press(self, section, shown='', hidden='no', go='ok', code=None):
        calls = []
        def run(args, **kwargs):
            calls.append(args)
            if args[:2] == ['qs','list']:
                return subprocess.CompletedProcess(args,0,stdout='')
            op = args[-1] if args[-2] == 'lw' else args[-2]
            answers = {'section': shown, 'hidden': hidden, 'go': go}
            if op in answers:
                return subprocess.CompletedProcess(args,0 if shown else 1,stdout=answers[op]+'\n' if shown else '')
            return subprocess.CompletedProcess(args,0,stdout='')
        self.started = None
        def execvp(*args):
            self.started = cli.os.environ.get('LW_START_GROUP')
            self.given = json.loads(cli.os.environ['LW_MODULES'])
        with patch.object(cli.subprocess,'run',side_effect=run), patch.object(cli.os,'execvp',side_effect=execvp) as launch, \
             patch.object(theme,'STATE',Path(tempfile.gettempdir())), patch.dict(cli.os.environ,{'XDG_RUNTIME_DIR':tempfile.mkdtemp()}):
            self.assertEqual(cli.gui(section),code if code is not None else 0 if shown else None)
        ops = [c[c.index('lw')+1:] for c in calls if 'lw' in c]
        self.notified = [c[-1] for c in calls if c[:3] == ['noctalia','msg','notification-show']]
        return ops, launch

    def test_closed_window_opens_on_the_section(self):
        ops, launch = self.press('music')
        self.assertEqual(launch.call_args.args[1][:3],['qs','-n','-d'])
        self.assertEqual(self.started,'music')

    def test_same_section_closes(self):
        ops, launch = self.press('games', shown='games')
        self.assertIn(['close'],ops)
        launch.assert_not_called()

    def test_other_section_switches(self):
        ops, launch = self.press('music', shown='system')
        self.assertIn(['go','music'],ops)
        self.assertNotIn(['close'],ops)

    def test_hidden_window_comes_back_on_the_section(self):
        ops, launch = self.press('system', shown='system', hidden='yes')
        self.assertIn(['reveal'],ops)
        self.assertIn(['go','system'],ops)
        self.assertNotIn(['close'],ops)

    def test_the_shortcut_of_a_module_turned_off_says_so(self):
        self.config.write_text('[modules]\nmusic = false\n')
        text = 'módulo MÚSICA desligado · lw modules enable musica'
        for shown, hidden in (('',''),('system','no'),('music','yes'),('music','no')):
            with self.subTest(shown=shown,hidden=hidden), redirect_stderr(StringIO()) as err:
                ops, launch = self.press('music', shown=shown, hidden=hidden, code=1)
                self.assertEqual((ops,self.notified),([['notice',text]],[text]))
                launch.assert_not_called()
                self.assertIn(text,err.getvalue())

    def test_the_notice_does_not_need_noctalia_nor_an_open_window(self):
        for failure in (FileNotFoundError('noctalia'),subprocess.TimeoutExpired('qs',3)):
            with patch.object(cli.subprocess,'run',side_effect=failure), redirect_stderr(StringIO()) as err:
                self.assertEqual(cli.warn('x'),1)
            self.assertEqual(err.getvalue(),'lw: x\n')

    def test_the_other_modules_still_open(self):
        self.config.write_text('[modules]\nmusic = false\n')
        ops, launch = self.press('games')
        launch.assert_called_once()
        self.assertEqual({m['id']:m['enabled'] for m in self.given},
                         {'system':True,'music':False,'games':True,'terminal':True,'devices':True,'send':False,'ai':False,'menus':False})

    def test_a_module_turned_on_with_the_window_open_asks_to_reopen(self):
        for hidden in ('no','yes'):
            with self.subTest(hidden=hidden), redirect_stderr(StringIO()):
                ops, launch = self.press('music', shown='system', hidden=hidden, go='unknown', code=1)
                self.assertEqual(self.notified,['módulo MÚSICA ligado · feche e abra o LW'])
                launch.assert_not_called()

    def test_the_window_gets_the_same_module_list_as_the_command(self):
        with patch.object(cli.os,'execvp'), patch.object(cli.subprocess,'run',return_value=subprocess.CompletedProcess([],1,stdout='')), \
             patch.object(theme,'STATE',Path(tempfile.gettempdir())), patch.dict(cli.os.environ,{'XDG_RUNTIME_DIR':tempfile.mkdtemp()}):
            cli.gui('system')
            given = json.loads(cli.os.environ['LW_MODULES'])
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(['modules','list','--json']),0)
        result = json.loads(out.getvalue())
        self.assertEqual((result['ok'],result['action'],result['data']),(True,'modules list',given))
        self.assertEqual([m['id'] for m in given],['system','music','games','terminal','devices','send','ai','menus'])
        self.assertEqual(given[0]['screens'][0],{'name':'WALLPAPERS','file':'WallpaperScreen.qml'})
        self.assertIn('dir',given[1]['config'])


class Modules(unittest.TestCase):
    """lw modules list|enable|disable e os comandos de um módulo desligado."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),'XDG_STATE_HOME':str(self.home/'state')})
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *argv):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def call(self, *argv):
        code, out, _ = self.run_cli(*argv,'--json')
        return code, json.loads(out)

    def test_list_shows_every_module_and_what_is_on(self):
        self.call('modules','disable','games')
        data = self.call('modules','list')[1]['data']
        self.assertEqual([(m['id'],m['enabled'],m['required']) for m in data],
                         [('system',True,True),('music',True,False),('games',False,False),('terminal',True,False),('devices',True,False),
                          ('send',False,False),('ai',False,False),('menus',False,False)])
        out = self.run_cli('modules','list')[1].splitlines()
        self.assertEqual([line.split() for line in out],[['ligado','sistema','SISTEMA','(obrigatório)'],
                                                         ['ligado','musica','MÚSICA'],['desligado','jogos','JOGOS'],
                                                         ['ligado','terminal','TERMINAL'],['ligado','dispositivos','DISPOSITIVOS'],
                                                         ['desligado','enviar','ENVIAR'],['desligado','ia','IA'],
                                                     ['desligado','menus','MENUS']])

    def test_disable_and_enable_by_id_or_name(self):
        code, result = self.call('modules','disable','MÚSICA')
        self.assertEqual((code,result['ok'],result['action']),(0,True,'modules disable'))
        self.assertEqual(result['data'],{'id':'music','name':'MÚSICA','enabled':False,'changed':True,'backup':None})
        self.assertFalse(self.call('modules','disable','music')[1]['data']['changed'])
        result = self.call('modules','enable','musica')[1]
        self.assertEqual((result['data']['enabled'],result['data']['changed']),(True,True))
        self.assertIn('music = false',Path(result['data']['backup']).read_text())
        self.assertEqual(self.run_cli('modules','enable','musica')[1].strip(),'módulo MÚSICA já está ligado')
        self.assertEqual(self.run_cli('modules','disable','musica')[1].strip(),'módulo MÚSICA desligado · vale na próxima abertura do LW')

    def test_the_system_and_unknown_names_are_refused(self):
        for argv, text in ((('disable','system'),'SISTEMA é obrigatório'),(('enable','nada'),'módulo desconhecido: nada')):
            code, result = self.call('modules',*argv)
            self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
            self.assertIn(text,result['error']['message'])
        self.assertFalse((self.home/'.config').exists())

    def test_the_commands_of_a_module_turned_off_are_refused_before_its_handler(self):
        for module in ('music','games','terminal','devices'):
            self.call('modules','disable',module)
        text = {'music':'módulo MÚSICA desligado · lw modules enable musica','games':'módulo JOGOS desligado · lw modules enable jogos',
                'terminal':'módulo TERMINAL desligado · lw modules enable terminal',
                'devices':'módulo DISPOSITIVOS desligado · lw modules enable dispositivos',
                'send':'módulo ENVIAR desligado · lw modules enable enviar',
                'ai':'módulo IA desligado · lw modules enable ia',
                'menus':'módulo MENUS desligado · lw modules enable menus'}
        with patch.object(cli.importlib,'import_module') as load:
            for command, owner in cli.modules.owners().items():
                if owner == 'system':
                    continue
                with self.subTest(command=command):
                    code, result = self.call(command,'x')
                    self.assertEqual((code,result['ok'],result['action'],result['error']['code'],result['error']['message']),
                                     (1,False,command,'invalid',text[owner]))
                    code, out, err = self.run_cli(command,'x')
                    self.assertEqual((code,out,err),(1,'','lw: '+text[owner]+'\n'))
            load.assert_not_called()

    def test_the_system_commands_go_on(self):
        self.call('modules','disable','music')
        with patch.object(cmd_system,'profile_get',return_value={'profile':'x'}):
            self.assertEqual(self.call('profile','get')[1]['data'],{'profile':'x'})

    def test_editor_starts_as_neovim_and_set_writes_only_its_line(self):
        data = self.call('editor','get')[1]['data']
        self.assertEqual((data['editor'],data['name'],[c['id'] for c in data['choices']]),('neovim','Neovim',['neovim','vscode']))
        config = self.home/'.config/lw/config.toml'
        config.parent.mkdir(parents=True)
        config.write_text('[modules]\ngames = false\n')
        code, result = self.call('editor','set','vscode')
        self.assertEqual((code,result['ok'],result['action']),(0,True,'editor set'))
        self.assertEqual((result['data']['editor'],result['data']['changed']),('vscode',True))
        self.assertEqual(config.read_text(),'[modules]\ngames = false\n\n[system]\neditor = "vscode"\n')
        self.assertEqual(Path(result['data']['backup']).read_text(),'[modules]\ngames = false\n')
        self.assertFalse(self.call('editor','set','vscode')[1]['data']['changed'])
        self.call('editor','set','neovim')
        self.assertEqual(config.read_text(),'[modules]\ngames = false\n\n[system]\neditor = "neovim"\n')

    def test_editor_refuses_what_it_does_not_know(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(['editor','set','emacs','--json'])
        self.assertFalse((self.home/'.config').exists())
        config = self.home/'.config/lw/config.toml'
        config.parent.mkdir(parents=True)
        config.write_text('[system]\neditor = "emacs"\n')
        result = self.call('editor','get')[1]
        self.assertEqual(result['data']['editor'],'emacs')
        self.assertIn('editor desconhecido',result['warnings'][0])

    def test_the_system_deps_follow_the_editor(self):
        names = lambda: [d['name'] for d in self.call('modules','deps','system')[1]['data']['dependencies']]
        self.assertIn('nvim',names())
        self.assertIn('git',names())
        self.assertNotIn('code',names())
        self.call('editor','set','vscode')
        self.assertIn('code',names())
        self.assertNotIn('nvim',names())
        self.assertNotIn('git',names())

    def test_list_brings_the_description(self):
        data = self.call('modules','list')[1]['data']
        self.assertTrue(all(m['description'] for m in data))
        self.assertEqual(data[1]['description'],cli.modules.load()[0]['music']['description'])


# Programas falsos: cada um anota os argumentos em calls.txt e sai com o código de exit-<nome>, se houver.
FAKE = """#!/bin/sh
echo "${{0##*/}} $*" >> {log}
test -f {folder}/exit-${{0##*/}} && read code < {folder}/exit-${{0##*/}} && exit $code
exit 0
"""


class ModuleInstall(unittest.TestCase):
    """lw modules deps|install, com sudo, pacman, paru e yay falsos; o PATH só tem a pasta deles."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        self.log = self.home/'calls.txt'
        self.fake('sudo','pacman')

    def fake(self, *names):
        for name in names:
            (self.bin/name).write_text(FAKE.format(log=self.log,folder=self.bin))
            (self.bin/name).chmod(0o755)

    def env(self):
        return {'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),'XDG_STATE_HOME':str(self.home/'state'),
                'PATH':str(self.bin)}

    def lw(self, *argv, json_out=True):
        p = subprocess.run([sys.executable,str(ROOT/'extras/rice.py'),*argv,*(['--json'] if json_out else [])],
                           capture_output=True,text=True,env=self.env(),timeout=60)
        return p.returncode, json.loads(p.stdout) if json_out else p.stdout

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_deps_lists_every_dependency_and_the_exact_command(self):
        code, result = self.lw('modules','deps','musica')
        self.assertEqual((code,result['ok'],result['action']),(0,True,'modules deps'))
        data = result['data']
        self.assertEqual((data['module'],data['name']),('music','MÚSICA'))
        self.assertEqual([d['name'] for d in data['dependencies'] if not d['optional']],['cliamp','wpctl','pactl'])
        self.assertTrue(all(d['found'] == '' for d in data['dependencies']))
        plan = data['install']
        self.assertEqual(plan['commands'],[['sudo','pacman','-S','--needed','wireplumber','libpulse']])
        self.assertEqual(plan['blocked'],['cliamp: fora dos repositórios; ver modules/music/README.md'])
        self.assertEqual(self.calls(),[])

    def test_optional_and_picks_choose_what_enters(self):
        everything = self.lw('modules','deps','musica','--optional')[1]['data']['install']['pacman']
        self.assertEqual(everything,['wireplumber','libpulse','cava','ffmpeg','yt-dlp','playerctl','zenity','glib2'])
        picked = self.lw('modules','deps','musica','--pick','cava','--pick','ffmpeg')[1]['data']['install']
        self.assertEqual(picked['commands'],[['sudo','pacman','-S','--needed','cava','ffmpeg']])
        code, result = self.lw('modules','deps','musica','--pick','nada')
        self.assertEqual((code,result['error']['code']),(1,'invalid'))

    def test_nothing_missing_means_no_command(self):
        self.fake('wpctl','pactl','cliamp')
        plan = self.lw('modules','deps','music')[1]['data']['install']
        self.assertEqual((plan['commands'],plan['blocked']),([],[]))
        self.assertEqual(self.lw('modules','install','music','--yes')[1]['data']['ran'],[])

    def test_install_without_yes_runs_nothing(self):
        code, result = self.lw('modules','install','music')
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
        self.assertIn('--yes',result['error']['message'])
        self.assertEqual(self.calls(),[])

    def test_install_runs_exactly_the_plan(self):
        code, result = self.lw('modules','install','music','--pick','libpulse','--yes')
        self.assertEqual((code,result['ok']),(0,True))
        self.assertEqual(result['data']['ran'],[{'command':['sudo','pacman','-S','--needed','libpulse'],'code':0}])
        self.assertEqual(self.calls(),['sudo pacman -S --needed libpulse'])
        code, out = self.lw('modules','install','jogos','--pick','wine','--yes',json_out=False)
        self.assertEqual(out.strip(),'[ OK ] sudo pacman -S --needed wine')

    def test_a_failed_install_says_so(self):
        (self.bin/'exit-sudo').write_text('1\n')
        code, result = self.lw('modules','install','music','--yes')
        self.assertEqual((code,result['ok']),(1,False))
        self.assertIn('saiu com 1',result['error']['message'])

    def test_aur_uses_paru_then_yay_and_otherwise_only_says_it(self):
        import doctor
        deps = [{'name':'x','key':'x-bin','optional':False,'why':'','found':'','package':'','aur':'x-bin','manual':''},
                {'name':'y','key':'y','optional':False,'why':'','found':'','package':'y','aur':'','manual':''}]
        with patch.dict(os.environ,{'PATH':str(self.bin)}):
            plan = doctor.install_plan(deps)
            self.assertEqual((plan['helper'],plan['commands']),(None,[['sudo','pacman','-S','--needed','y']]))
            self.assertEqual(plan['blocked'],['AUR, sem paru nem yay: instale x-bin com um deles'])
            self.fake('yay')
            self.assertEqual(doctor.install_plan(deps)['commands'][1],['yay','-S','--needed','x-bin'])
            self.fake('paru')
            plan = doctor.install_plan(deps)
            self.assertEqual((plan['helper'],plan['commands'][1],plan['blocked']),('paru',['paru','-S','--needed','x-bin'],[]))

    def pacman_with(self, *packages):
        """O pacman falso responde ao -Qq com estes pacotes instalados (e anota as instalações)."""
        names = ' '.join(packages)
        (self.bin/'pacman').write_text(f'''#!/bin/sh
if [ "$1" = "-Qq" ]; then
  shift; for a in "$@"; do for p in {names}; do [ "$a" = "$p" ] && echo "$p"; done; done; exit 0
fi
echo "pacman $*" >> {self.log}
''')

    def test_a_conflicting_package_installed_is_never_asked(self):
        # Máquina com o noctalia-shell: noctalia-qs no lugar do quickshell.
        self.pacman_with('noctalia-qs','noctalia-shell')
        data = self.lw('modules','deps','sistema')[1]['data']
        deps = {d['name']: d for d in data['dependencies']}
        self.assertIn('noctalia-qs instalado, que conflita com quickshell',deps['qs']['conflict'])
        self.assertIn('noctalia-shell instalado',deps['noctalia']['conflict'])
        command = data['install']['commands'][0]
        self.assertNotIn('quickshell',command)
        self.assertNotIn('noctalia',command)
        self.assertIn('hyprland',command)
        self.assertEqual([b.split(':')[0] for b in data['install']['blocked'][:2]],['quickshell','noctalia'])
        picked = self.lw('modules','deps','sistema','--pick','quickshell')[1]['data']['install']
        self.assertEqual(picked['commands'],[])
        self.lw('modules','install','sistema','--yes')
        self.assertFalse([c for c in self.calls() if 'quickshell' in c or ' noctalia' in c])
        out = self.lw('modules','deps','sistema',json_out=False)[1]
        self.assertIn('[ !! ] qs — conflito · noctalia-qs instalado',out)

    def test_without_the_conflict_quickshell_and_noctalia_are_asked(self):
        self.pacman_with()
        command = self.lw('modules','deps','sistema')[1]['data']['install']['commands'][0]
        self.assertEqual(command[:6],['sudo','pacman','-S','--needed','quickshell','hyprland'])
        self.assertIn('noctalia',command)

    def test_the_terminal_text(self):
        out = self.lw('modules','deps','music',json_out=False)[1].splitlines()
        self.assertEqual(out[:2],['MÚSICA','[ -- ] cliamp — falta · é o player'])
        self.assertIn('sudo pacman -S --needed wireplumber libpulse',out)


class Music(unittest.TestCase):
    """library, organize, radio, online e download: a lógica dos scripts no envelope do lw."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.music = self.home/'Áudio'
        (self.music/'Rap').mkdir(parents=True)
        (self.music/'Downloads').mkdir()
        (self.home/'.config/lw').mkdir(parents=True)
        (self.home/'.config/lw/config.toml').write_text('[music]\ndir = "~/Áudio"\n')
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),
                                     'XDG_CACHE_HOME':str(self.home/'cache'),'XDG_DATA_HOME':str(self.home/'data')})
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *argv):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main(list(argv))
        return code, json.loads(out.getvalue())

    def ytdlp(self, body):
        """Um yt-dlp falso na frente do PATH."""
        folder = self.home/'bin'
        folder.mkdir()
        (folder/'yt-dlp').write_text('#!/bin/sh\n'+body)
        (folder/'yt-dlp').chmod(0o755)
        path = patch.dict(os.environ,{'PATH':f'{folder}:{os.environ["PATH"]}'})
        path.start()
        self.addCleanup(path.stop)

    def test_library_scan_reads_music_dir_and_root_wins(self):
        code, result = self.run_cli('library','scan','--json')
        self.assertEqual((code,result['action'],result['data']),(0,'library scan',{'root':str(self.music),'tracks':[],'read':0}))
        self.assertEqual(self.run_cli('library','scan','--root',str(self.home),'--json')[1]['data']['root'],str(self.home))

    def test_library_scan_tells_the_folder_of_each_track(self):
        for name in ('Rap/a.mp3','Rap/Álbum/b.mp3','solta.mp3'):
            (self.music/name).parent.mkdir(parents=True,exist_ok=True)
            (self.music/name).write_text('x')
        with patch.object(cmd_music.library,'read_tags',return_value={'title':'','artist':'','album':'','genre':'','year':'',
                                                                       'duration':0,'cover':False,'lyrics':''}):
            tracks = self.run_cli('library','scan','--json')[1]['data']['tracks']
        # A primeira subpasta é a classificação, mesmo com pastas dentro dela; solta na raiz fica sem pasta.
        self.assertEqual({Path(t['path']).name:t['folder'] for t in tracks},{'a.mp3':'Rap','b.mp3':'Rap','solta.mp3':''})

    def test_library_dir_shows_and_changes_music_dir_with_backup(self):
        conf = self.home/'.config/lw/config.toml'
        cliamp_conf = self.home/'.config/cliamp/config.toml'
        cliamp_conf.parent.mkdir(parents=True)
        cliamp_conf.write_text('initial_directory = "~/Áudio"\nvolume = 0\n')
        state = patch.dict(os.environ,{'XDG_STATE_HOME':str(self.home/'state')})
        state.start()
        self.addCleanup(state.stop)
        data = self.run_cli('library','dir','--json')[1]['data']
        self.assertEqual((data['dir'],data['exists'],data['changed']),(str(self.music),True,False))
        other = self.home/'Outra'
        other.mkdir()
        code, result = self.run_cli('library','dir',str(other)+'/','--json')
        self.assertEqual((code,result['data']['dir'],result['data']['changed']),(0,str(other),True))
        # Grava com "~" e com backup do config.toml de antes; o cliamp passa a abrir na pasta nova.
        self.assertIn('dir = "~/Outra"',conf.read_text())
        self.assertIn('dir = "~/Áudio"',Path(result['data']['backup']).read_text())
        self.assertEqual(cliamp_conf.read_text(),'initial_directory = "~/Outra"\nvolume = 0\n')
        self.assertEqual(self.run_cli('library','scan','--json')[1]['data']['root'],str(other))
        # Mesma pasta: nada muda. Pasta que não existe: erro, sem gravar.
        self.assertFalse(self.run_cli('library','dir','~/Outra','--json')[1]['data']['changed'])
        code, result = self.run_cli('library','dir',str(self.home/'nada'),'--json')
        self.assertEqual((code,result['ok']),(1,False))
        self.assertIn('pasta não existe',result['error']['message'])
        self.assertIn('dir = "~/Outra"',conf.read_text())

    def test_library_lookup_and_apply_pass_their_files(self):
        with patch.object(cmd_music.library,'lookup',return_value={'plan':'p'}) as lookup:
            self.assertEqual(self.run_cli('library','lookup','--out','p','--json')[1]['data'],{'plan':'p'})
        lookup.assert_called_once_with(str(self.music),'p')
        code, result = self.run_cli('library','apply','--plan',str(self.home/'nada'),'--json')
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'not_found'))

    def test_organize_gives_the_plan_moves_and_explains_refusals(self):
        with patch.object(cmd_music.organize,'read_tags',return_value=('','')):
            for name in ('Rap/WLO - Um.mp3','Downloads/WLO - Dois.mp3','Downloads/Novo - Três.mp3'):
                (self.music/name).write_text('')
            plan = self.run_cli('organize','plan','--json')[1]
            self.assertEqual((plan['action'],sorted(plan['data'])),('organize plan',['folders','moves','unknown']))
            done = self.run_cli('organize','apply','--json')[1]['data']
            self.assertEqual(([m['folder'] for m in done['moved']],done['skipped'],[u['artist'] for u in done['unknown']]),(['Rap'],[],['Novo']))
            new = self.music/'Downloads/Novo - Três.mp3'
            code, result = self.run_cli('organize','move',str(new),'Nada','--json')
            self.assertEqual((code,result['error']['code'],result['error']['message']),(1,'invalid','pasta desconhecida: Nada'))
            self.assertEqual(self.run_cli('organize','move','--json','--',str(new),'Rap')[1]['data']['moved'][0]['folder'],'Rap')
        self.assertTrue((self.music/'Rap/Novo - Três.mp3').is_file())

    def test_organize_without_the_folder_says_so(self):
        code, result = self.run_cli('organize','apply','--root',str(self.home/'x'),'--json')
        self.assertEqual((code,result['error']['code'],result['error']['message']),
                         (1,'not_found','pasta de música não existe: '+str(self.home/'x')))

    def test_radio_saved_add_and_search(self):
        self.assertEqual(self.run_cli('radio','saved','--json')[1]['data']['stations'],[])
        self.assertEqual(self.run_cli('radio','add','--name=-A-','--url=http://a/b','--json')[1]['data']['added'],{'name':'-A-','url':'http://a/b'})
        code, result = self.run_cli('radio','add','--name','A','--url','http://a/b','--json')
        self.assertEqual((code,result['error']['message']),(1,'já está salva: A'))
        with patch.object(cmd_music.radio,'search',return_value={'server':'s','stations':[]}) as search:
            self.run_cli('radio','search','--tag','jazz','--limit','9999','--json')
        search.assert_called_once_with('','jazz',500)

    def test_online_search_by_text_link_and_playlist(self):
        self.ytdlp('for a; do q=$a; done; case "$q" in ytsearch25:*) echo \'{"entries":[{"title":"T","channel":"C","url":"u","duration":61},{"title":"sem url"},null]}\' ;;'
                   ' *list*) echo \'{"title":"L","entries":[{"url":"p1"}]}\' ;; *) echo \'{"title":"V","artist":"A","webpage_url":"w","url":"cdn"}\' ;; esac\n')
        self.assertEqual(self.run_cli('online','status','--json')[1]['data'],{'ytdlp':True})
        self.assertEqual(self.run_cli('online','search','--json','--','-oi')[1]['data'],{'link':False,'playlist':None,
                         'results':[{'title':'T','artist':'C','path':'u','duration_secs':61,'stream':True}]})
        one = self.run_cli('online','search','https://y/v','--json')[1]['data']
        self.assertEqual((one['link'],one['playlist'],one['results'][0]['path'],one['results'][0]['artist']),(True,None,'w','A'))
        many = self.run_cli('online','search','https://y/?list=1','--json')[1]['data']
        self.assertEqual((many['playlist'],many['results'][0]['title']),({'title':'L','url':'https://y/?list=1'},'p1'))

    def test_online_search_says_why_it_failed(self):
        self.ytdlp('echo "aviso" >&2; echo "ERROR: quebrou" >&2; exit 1\n')
        code, result = self.run_cli('online','search','x','--json')
        self.assertEqual((code,result['error']['code'],result['error']['message']),(1,'failed','ERROR: quebrou'))
        self.assertEqual(self.run_cli('online','search',' ','--json')[1]['error']['code'],'invalid')
        (self.home/'bin/yt-dlp').write_text('#!/bin/sh\nexec sleep 5\n')
        with patch.object(cmd_music.ytdl,'SEARCH_LIMIT',0.2):
            self.assertEqual(self.run_cli('online','search','x','--json')[1]['error']['code'],'busy')
        with patch.object(cmd_music.ytdl,'installed',return_value=False):
            self.assertEqual(self.run_cli('online','status','--json')[1]['data'],{'ytdlp':False})
            self.assertEqual(self.run_cli('online','search','x','--json')[1]['error']['code'],'not_found')

    def test_a_cancelled_online_search_stops_yt_dlp(self):
        self.ytdlp(f'echo $$ > {self.home}/pid; exec sleep 20\n')
        search = subprocess.Popen([sys.executable,str(ROOT/'extras/rice.py'),'online','search','x','--json'],
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.addCleanup(search.kill)
        pid = self.home/'pid'
        for _ in range(100):
            if pid.is_file() and pid.read_text().strip():
                break
            time.sleep(0.05)
        child = int(pid.read_text())
        search.terminate()
        self.assertEqual(search.wait(timeout=5),143)
        with self.assertRaises(ProcessLookupError):
            os.kill(child,0)

    def test_yt_dlp_dies_when_lw_is_killed(self):
        # SIGKILL: o lw não tem chance de limpar nada; quem avisa o yt-dlp é o kernel.
        self.ytdlp(f'echo $$ > {self.home}/pid; exec sleep 20\n')
        (self.home/'bin/ffmpeg').write_text('#!/bin/sh\n')
        (self.home/'bin/ffmpeg').chmod(0o755)
        pid = self.home/'pid'
        for command in (['online','search','x','--json'],['download','https://y/v','--root',str(self.music)]):
            with self.subTest(command=command[0]):
                pid.unlink(missing_ok=True)
                lw = subprocess.Popen([sys.executable,str(ROOT/'extras/rice.py'),*command],
                                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                self.addCleanup(lw.kill)
                for _ in range(100):
                    if pid.is_file() and pid.read_text().strip():
                        break
                    time.sleep(0.05)
                child = int(pid.read_text())
                lw.kill()
                lw.wait(timeout=5)
                for _ in range(40):
                    if not running(child):
                        break
                    time.sleep(0.05)
                alive = running(child)
                if alive:
                    os.kill(child,signal.SIGKILL)
                self.assertFalse(alive)

    def test_download_streams_events_without_envelope(self):
        with patch.object(cmd_music.ytdl,'download',return_value=0) as download:
            self.assertEqual(cli.main(['download','https://y/v','--playlist']),0)
        download.assert_called_once_with('https://y/v',str(self.music),True)
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(['download','naoelink']),1)
        self.assertEqual([json.loads(l)['event'] for l in out.getvalue().splitlines()],['end'])

    def test_lw_music_opens_the_window_on_music(self):
        with patch.object(cli,'gui',return_value=0) as gui:
            self.assertEqual(cli.main(['music']),0)
        gui.assert_called_once_with('music')


class Games(unittest.TestCase):
    """game, compat e emu: a lógica do games.py, compat.py e emulators.py no envelope do lw."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),'XDG_STATE_HOME':str(self.home/'state'),
                                     'XDG_CACHE_HOME':str(self.home/'cache'),'XDG_DATA_HOME':str(self.home/'data')})
        env.start()
        self.addCleanup(env.stop)
        self.exe = self.home/'jogo.sh'
        self.exe.write_text('#!/bin/sh\n')

    def run_cli(self, *argv):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main([*argv,'--json'])
        return code, json.loads(out.getvalue())

    def data(self, *argv):
        code, result = self.run_cli(*argv)
        self.assertEqual((code,result['ok'],result['action'],result['warnings']),(0,True,' '.join(argv[:2]),[]),result)
        return result['data']

    def refused(self, *argv):
        code, result = self.run_cli(*argv)
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
        return result['error']['message']

    def test_the_library_goes_through_the_envelope(self):
        self.assertEqual(self.data('game','list'),{'games':[]})
        gid = self.data('game','add','--exe',str(self.exe),'--title','Um','--args=-x')['added']['id']
        self.assertEqual(self.data('game','scan')['total'],1)
        self.assertEqual(self.data('game','set',gid,'notes=--json não é opção','status=playing')['game']['notes'],'--json não é opção')
        self.assertEqual(self.data('game','arrange','done',gid),{'status':'done','ids':[gid]})
        self.assertEqual(self.data('game','arrange','want'),{'status':'want','ids':[]})
        self.assertEqual(self.data('game','running'),{'running':cmd_games.games.running()})
        self.assertEqual(self.data('game','recover'),{'session':None})
        self.assertEqual(self.data('game','seen','7'),{'notified':7})
        self.assertEqual(self.data('game','stop',gid),{'signalled':0})
        self.assertEqual(self.data('game','installers'),{'installers':[],'ready':[]})
        self.assertEqual(sorted(self.data('game','tools')),['gamemode','gamescope','mangohud','proton'])
        self.assertEqual(self.data('game','prefixes'),{'prefixes':[]})
        self.assertEqual(self.data('game','rec-hide','7'),{'hidden':1})
        self.assertEqual(self.data('game','rec-hide','--clear'),{'hidden':0})
        self.assertEqual(self.data('game','remove',gid),{'removed':gid})

    def test_the_same_data_as_the_script(self):
        self.data('game','add','--exe',str(self.exe))
        for name in ('list','installers','running','recover'):
            out = StringIO()
            with redirect_stdout(out):
                cmd_games.games.main([name])
            plain = json.loads(out.getvalue())
            self.assertIs(plain.pop('ok'),True)
            self.assertEqual(self.data('game',name),plain)

    def test_refusals_keep_their_message(self):
        self.assertEqual(self.refused('game','launch','x'),'jogo não encontrado: x')
        self.assertEqual(self.refused('game','remove','x'),'jogo não encontrado: x')
        self.assertEqual(self.refused('game','set','x','status=done'),'jogo não encontrado: x')
        self.assertEqual(self.refused('game','arrange','nada'),'status inválido: nada')
        self.assertEqual(self.refused('game','add','--exe','/nada'),'executável não encontrado: /nada')
        self.assertEqual(self.refused('game','install','/nada'),'instalador não encontrado: /nada')
        self.assertEqual(self.refused('game','install-add','/nada','/x'),'instalação não registrada: /nada')
        self.assertEqual(self.refused('game','install-forget','/nada'),'instalação não registrada: /nada')
        self.assertEqual(self.refused('game','played-add','7'),'sugestão não encontrada: 7')
        self.assertEqual(self.refused('emu','set','nada','res','1'),'emulador desconhecido: nada')

    def test_the_rest_passes_its_arguments(self):
        with patch.object(cmd_games.games,'meta',return_value={'matched':[],'missed':[]}) as meta:
            self.data('game','meta','a','b')
            self.data('game','meta','--all')
        self.assertEqual([c.args for c in meta.call_args_list],[(['a','b'],False),([],True)])
        with patch.object(cmd_games.games,'install',return_value={}) as install, patch.object(cmd_games.games,'add_ready',return_value={}) as ready:
            self.data('game','install','/s','--name','N')
            self.data('game','add-ready','/e','--name','N')
        install.assert_called_once_with('/s','N')
        ready.assert_called_once_with('/e','N')
        with patch.object(cmd_games.compat,'check',return_value={'games':[]}), patch.object(cmd_games.compat,'scan',return_value={'cpu':'x'}):
            self.assertEqual((self.data('compat','check'),self.data('compat','scan')),({'games':[]},{'cpu':'x'}))
        with patch.object(cmd_games.emulators,'pads',return_value={'pads':[]}), patch.object(cmd_games.emulators,'apply_pad',return_value={'applied':'x'}), \
             patch.object(cmd_games.emulators,'pad_save',return_value={'saved':'n'}) as save:
            self.assertEqual((self.data('emu','pads'),self.data('emu','apply-pad','pcsx2')),({'pads':[]},{'applied':'x'}))
            self.data('emu','pad-save','g','n','a=b0','b=b1')
        save.assert_called_once_with('g','n',['a=b0','b=b1'])
        self.assertIn('pcsx2',[e['id'] for e in self.data('emu','list')['emulators']])

    def test_the_watchers_are_not_commands(self):
        # O vigia da sessão e o da instalação rodam direto: desligar JOGOS não pode pará-los.
        for name in ('watch','install-run'):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                cli.main(['game',name,'x'])

    def test_pad_watch_streams_without_envelope(self):
        with patch.object(cmd_games.emulators,'watch',side_effect=lambda event: print('{"ready": true}')) as watch:
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['emu','pad-watch','event3']),0)
        watch.assert_called_once_with('event3')
        self.assertEqual(out.getvalue(),'{"ready": true}\n')
        for error, code in ((KeyboardInterrupt(),0),(BrokenPipeError(),0),(OSError('sumiu'),1)):
            out = StringIO()
            with redirect_stdout(out), patch.object(cmd_games.emulators,'watch',side_effect=error):
                self.assertEqual(cli.main(['emu','pad-watch','event3']),code)
            self.assertEqual(out.getvalue(),'{"error": "sumiu"}\n' if code else '')

    def test_lw_games_opens_the_window_on_games(self):
        with patch.object(cli,'gui',return_value=0) as gui:
            self.assertEqual(cli.main(['games']),0)
        gui.assert_called_once_with('games')


class CliampSync(unittest.TestCase):
    """lw cliamp sync: music.dir manda no initial_directory do cliamp."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),
                                     'XDG_STATE_HOME':str(self.home/'state')})
        env.start()
        self.addCleanup(env.stop)
        self.conf = self.home/'.config/cliamp/config.toml'
        self.conf.parent.mkdir(parents=True)

    def sync(self):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main(['cliamp','sync','--json'])
        return code, json.loads(out.getvalue())

    def music_dir(self, value):
        path = self.home/'.config/lw/config.toml'
        path.parent.mkdir(exist_ok=True)
        path.write_text(f'[music]\ndir = "{value}"\n')

    def backups(self):
        return sorted((self.home/'state/rice-minimal/cliamp/backups').glob('*'))

    def test_only_that_value_changes_with_backup_and_mode(self):
        text = '# meu\ntheme = "rice"\ninitial_directory = "~/Músicas" # pasta\neq = [\n  0,\n]\n[x]\ninitial_directory = "fica"\n'
        self.conf.write_text(text)
        self.conf.chmod(0o600)
        (self.home/'Áudio').mkdir()
        self.music_dir('~/Áudio')
        code, result = self.sync()
        self.assertEqual((code,result['ok'],result['action'],result['warnings']),(0,True,'cliamp sync',[]))
        self.assertEqual((result['data']['dir'],result['data']['exists'],result['data']['changed']),(str(self.home/'Áudio'),True,True))
        self.assertEqual(self.conf.read_text(),text.replace('"~/Músicas"','"~/Áudio"'))
        self.assertEqual(self.conf.stat().st_mode & 0o777,0o600)
        self.assertEqual([p.read_text() for p in self.backups()],[text])
        self.assertEqual(result['data']['backup'],str(self.backups()[0]))
        self.assertEqual([p.name for p in self.conf.parent.iterdir()],['config.toml'])
        self.assertFalse(self.sync()[1]['data']['changed'])       # de novo: nada a fazer
        self.assertEqual(len(self.backups()),1)

    def test_same_folder_written_in_full_is_not_touched(self):
        self.conf.write_text(f'initial_directory = "{self.home}/Músicas/"\n')
        self.assertFalse(self.sync()[1]['data']['changed'])
        self.assertEqual(self.backups(),[])

    def test_default_wins_over_a_folder_edited_in_cliamp(self):
        self.conf.write_text('initial_directory = "/outra"\n')
        code, result = self.sync()
        self.assertTrue(result['data']['changed'])
        self.assertEqual(self.conf.read_text(),'initial_directory = "~/Músicas"\n')
        self.assertFalse((self.home/'.config/lw/config.toml').exists())   # nunca o contrário

    def test_missing_key_is_added_at_the_top_level(self):
        self.conf.write_text('[soundcloud]\nenabled = true\n')
        self.sync()
        self.assertEqual(self.conf.read_text(),'initial_directory = "~/Músicas"\n[soundcloud]\nenabled = true\n')

    def test_special_characters_are_escaped_and_links_stay_links(self):
        real = self.home/'dotfiles.toml'
        real.write_text('initial_directory = "~/Músicas"\n')
        self.conf.symlink_to(real)
        (self.home/'.config/lw').mkdir()
        (self.home/'.config/lw/config.toml').write_text("[music]\ndir = '/m/a\"b\\1'\n")
        self.assertTrue(self.sync()[1]['data']['changed'])
        self.assertTrue(self.conf.is_symlink())
        import tomllib
        self.assertEqual(tomllib.loads(real.read_text())['initial_directory'],'/m/a"b\\1')

    def test_broken_or_missing_file_is_not_written(self):
        code, result = self.sync()
        self.assertEqual((code,result['data']['changed'],len(result['warnings'])),(0,False,2))
        self.assertFalse(self.conf.exists())
        self.conf.write_text('initial_directory = \n')
        code, result = self.sync()
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
        self.assertEqual((self.conf.read_text(),self.backups()),('initial_directory = \n',[]))


class Terminal(unittest.TestCase):
    """lw term e lw greet: ao vivo, gravar com backup, desfazer e os modelos da saudação, num HOME temporário."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        self.log = self.home/'calls'
        # hyprctl, kitty e pkill de mentira: anotam a chamada e não falam com a sessão.
        for name in ('hyprctl','kitty','pkill'):
            self.fake(name,f'echo "{name} $*" >> {self.log}\n')
        self.run_dir = self.home/'run'
        self.run_dir.mkdir()
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),
                                     'XDG_STATE_HOME':str(self.home/'state'),'XDG_RUNTIME_DIR':str(self.run_dir),
                                     'PATH':f'{self.bin}:/usr/bin'})
        env.start()
        self.addCleanup(env.stop)
        patcher = patch.object(theme,'STATE',self.home/'theme')
        patcher.start()
        self.addCleanup(patcher.stop)
        terminal.hypr_option.cache_clear()
        self.addCleanup(terminal.hypr_option.cache_clear)
        self.files = terminal.generated()

    def fake(self, name, body):
        (self.bin/name).write_text('#!/bin/sh\n'+body)
        (self.bin/name).chmod(0o755)

    def calls(self):
        return [line for line in (self.log.read_text().splitlines() if self.log.exists() else []) if 'getoption' not in line]

    def run_cli(self, *argv):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main(list(argv))
        return code, json.loads(out.getvalue())

    def call(self, *argv):
        code, result = self.run_cli(*argv,'--json')
        self.assertEqual(code,0 if result['ok'] else 1)
        return result

    def control(self, data, key):
        return next(c for t in data['tabs'] for c in t['controls'] if c['key'] == key)

    def test_state_has_the_tabs_of_the_prototype(self):
        data = self.call('term','state')['data']
        self.assertEqual([t['name'] for t in data['tabs']],
                         ['KITTY','CORES','PROMPT','FASTFETCH','SAUDAÇÃO','ANIMAÇÕES','JANELAS','INPUT'])
        self.assertEqual([t['hyprland'] for t in data['tabs']],[False]*5+[True]*3)
        # Valores de hoje: o kitty.conf do repositório e os padrões do Hyprland (o hyprctl falso não responde).
        self.assertEqual((self.control(data,'kitty.size')['value'],self.control(data,'kitty.opacity')['value'],
                          self.control(data,'hypr.gaps_in')['value']),(11,0.85,5))
        self.assertEqual((data['live'],data['saved'],data['undo'],data['commands']),([],[],'',[]))
        self.assertEqual(self.calls(),[])

    def test_a_greeting_whose_program_is_missing_is_not_offered(self):
        ids = lambda: [g['id'] for g in self.call('term','state')['data']['greets']]
        self.assertNotIn('vaca',ids())
        self.fake('cowsay','')
        self.assertNotIn('vaca',ids())
        self.fake('fortune','')
        self.fake('cbonsai','')
        self.assertEqual([i for i in ids() if i in ('vaca','bonsai','pokemon')],['vaca','bonsai'])
        result = self.call('term','set','greet.mode','pokemon')
        self.assertEqual(result['error']['code'],'invalid')

    def test_set_applies_live_on_every_kitty_and_only_notes_it(self):
        for pid in (1,2):
            (self.run_dir/f'lw-kitty-{pid}').touch()
        result = self.call('term','set','kitty.size','14.3')
        self.assertEqual((result['warnings'],result['data']['live']),([],['kitty.size']))
        self.assertEqual(self.control(result['data'],'kitty.size')['value'],14.5)
        self.assertEqual(self.calls(),[f'kitty @ --to unix:{self.run_dir}/lw-kitty-{pid} set-font-size --all 14.5' for pid in (1,2)])
        self.assertEqual(result['data']['commands'],['kitty @ set-font-size --all 14.5'])
        self.assertFalse(self.files['kitty'].exists())
        # Sem kitty com controle remoto: só avisa.
        for pid in (1,2):
            (self.run_dir/f'lw-kitty-{pid}').unlink()
        self.assertIn('nenhum kitty',self.call('term','set','kitty.opacity','0.9')['warnings'][0])

    def test_bad_values_are_refused(self):
        for key, value, text in (('kitty.size','50','fora de'),('kitty.size','grande','não é um número'),
                                 ('kitty.cursor','ovo','não está na lista'),('nada.x','1','chave desconhecida'),
                                 ('hypr.dim_inactive','talvez','on ou off')):
            with self.subTest(key=key):
                result = self.call('term','set',key,value)
                self.assertEqual(result['error']['code'],'invalid')
                self.assertIn(text,result['error']['message'])
        self.assertEqual(self.calls(),[])

    def test_hyprland_gets_the_same_lua_as_the_file(self):
        self.call('term','set','hypr.follow_mouse','off')
        self.call('term','set','hypr.natural_scroll','on')
        self.assertEqual(self.calls(),['hyprctl eval hl.config({ input = { follow_mouse = 0 } })',
                                       'hyprctl eval hl.config({ input = { touchpad = { natural_scroll = true } } })'])
        self.call('term','save')
        text = self.files['hypr'].read_text()
        self.assertIn('hl.config({ input = { follow_mouse = 0, touchpad = { natural_scroll = true } } })',text)
        self.assertEqual(self.calls()[-1],f'hyprctl eval dofile("{self.files["hypr"]}")')

    def test_the_curve_writes_curve_and_animations(self):
        result = self.call('term','set','anim.curve','snappy')
        self.assertIn('perfil minimal',result['warnings'][-1])
        lua = terminal.hypr_lua(['anim.curve'],terminal.effective())
        self.assertIn('hl.curve("lwCurve", { type = "bezier", points = { {0.05, 0.9}, {0.1, 1} } })',lua)
        self.assertIn('leaf = "workspaces", enabled = true, speed = 1.5, bezier = "lwCurve", style = "slide"',lua)

    def test_going_back_to_the_value_of_before_is_not_a_change(self):
        self.call('term','set','hypr.gaps_in','9')
        self.assertEqual(self.call('term','set','hypr.gaps_in','5')['data']['live'],[])

    def test_save_writes_only_the_files_of_the_lw_with_a_backup(self):
        self.assertEqual(self.call('term','save')['warnings'],['nada ao vivo para gravar'])
        self.call('term','set','kitty.padding','12')
        self.call('term','set','colors.scheme','gruvbox')
        self.call('term','set','prompt.style','minimal')
        result = self.call('term','save')
        self.assertEqual((result['data']['live'],result['data']['saved']),([],['colors.scheme','kitty.padding','prompt.style']))
        kitty = self.files['kitty'].read_text()
        self.assertIn('window_padding_width 12\n',kitty)
        self.assertIn('background #282828\n',kitty)
        self.assertIn('function fish_prompt',self.files['fish'].read_text())
        self.assertIn('pkill -USR1 -x kitty',self.calls())
        # O kitty.conf e o config.fish de verdade (gerenciados pelo install.py) nunca são tocados.
        self.assertFalse((self.home/'.config/kitty').exists())
        self.assertFalse((self.home/'.config/fish').exists())
        # Segundo w: os arquivos do primeiro vão para o backup.
        self.call('term','set','kitty.padding','4')
        self.call('term','save')
        backups = sorted((self.home/'state/rice-minimal/lw/backups/terminal').iterdir())
        self.assertEqual(len(backups),1)
        self.assertIn('window_padding_width 12',(backups[0]/'kitty.conf').read_text())

    def test_choosing_the_cursor_turns_off_the_shell_integration_cursor(self):
        # Sem cursor escolhido, a shell integration fica como está.
        self.call('term','set','kitty.padding','12')
        self.call('term','save')
        self.assertNotIn('shell_integration',self.files['kitty'].read_text())
        result = self.call('term','set','kitty.cursor','beam')
        self.assertIn('kitty aberto depois de gravar',result['warnings'][-1])
        self.assertIn('shell_integration no-cursor',result['data']['commands'][-1])
        result = self.call('term','save')
        self.assertIn('kitty aberto depois de gravar',result['warnings'][-1])
        kitty = self.files['kitty'].read_text()
        self.assertIn('cursor_shape beam\n',kitty)
        self.assertEqual(kitty.count('shell_integration'),1)
        self.assertIn('shell_integration enabled no-cursor\n',kitty)
        # Se o kitty.conf instalado já define shell_integration, mantém o valor e só acrescenta o no-cursor.
        installed = self.home/'.config/kitty/kitty.conf'
        installed.parent.mkdir(parents=True)
        installed.write_text('shell_integration no-rc\n')
        self.assertIn('shell_integration no-rc no-cursor\n',terminal.kitty_text({'kitty.blink':True}))
        installed.write_text('shell_integration enabled no-cursor\n')
        self.assertNotIn('shell_integration',terminal.kitty_text({'kitty.blink':True}))

    def test_generated_files_are_valid(self):
        for key, value in (('greet.mode','sorteio'),('greet.when','dia'),('prompt.style','tempo'),('fastfetch.logo','nenhum'),
                           ('fastfetch.modules','tudo'),('hypr.rounding','4'),('anim.speed','3')):
            self.call('term','set',key,value)
        self.call('greet','add','--kind','cmd','--name','olá','echo "oi" | tr a-z A-Z')
        self.call('term','save')
        fish = self.files['fish'].read_text()
        self.assertIn('echo "oi" | tr a-z A-Z',fish)
        self.assertIn('~/.cache/lw/greet-dia',fish)
        json.loads(self.files['fastfetch'].read_text().split('\n',1)[1])
        for tool, path in (('fish',self.files['fish']),('luac',self.files['hypr'])):
            if subprocess.run(['sh','-c',f'command -v {tool}'],capture_output=True).returncode == 0:
                with self.subTest(tool=tool):
                    check = ['fish','-n',str(path)] if tool == 'fish' else ['luac','-p',str(path)]
                    self.assertEqual(subprocess.run(check,capture_output=True,text=True).returncode,0)

    def test_undo_brings_back_the_live_value_of_before(self):
        (self.run_dir/'lw-kitty-1').touch()
        self.call('term','set','kitty.opacity','0.6')
        self.call('term','set','kitty.opacity','0.7')
        result = self.call('term','undo')
        self.assertEqual((result['data']['undone'],result['data']['live']),('ao vivo',[]))
        self.assertEqual(self.calls()[-1],f'kitty @ --to unix:{self.run_dir}/lw-kitty-1 set-background-opacity --all 0.85')
        self.assertEqual(self.control(result['data'],'kitty.opacity')['value'],0.85)

    def test_undo_without_live_changes_brings_back_the_files_of_the_last_save(self):
        self.assertEqual(self.call('term','undo')['warnings'],['nada para desfazer'])
        self.call('term','set','kitty.size','13')
        self.call('term','save')
        first = self.files['kitty'].read_text()
        self.call('term','set','kitty.size','15')
        self.call('term','save')
        result = self.call('term','undo')
        self.assertEqual((result['data']['undone'],self.files['kitty'].read_text()),('último w',first))
        self.assertEqual(self.control(result['data'],'kitty.size')['value'],13)
        # O primeiro w criou os arquivos: desfazer o primeiro os apaga (são do LW).
        self.assertEqual(self.call('term','undo')['warnings'],['nada para desfazer'])
        self.assertTrue(self.files['kitty'].exists())

    def test_save_keeps_a_value_that_hyprland_already_has_live(self):
        # O getoption devolve o que está no arquivo "gaps": depois do set ao vivo, o Hyprland já tem o valor novo.
        gaps = self.home/'gaps'
        gaps.write_text('5')
        self.fake('hyprctl',f'case "$*" in *getoption*gaps_in*) echo "{{\\"int\\": $(cat {gaps})}}";; *) echo "hyprctl $*" >> {self.log};; esac\n')
        self.assertEqual(self.control(self.call('term','state')['data'],'hypr.gaps_in')['value'],5)
        self.call('term','set','hypr.gaps_in','9')
        gaps.write_text('9')
        terminal.hypr_option.cache_clear()
        self.assertEqual(self.call('term','save')['data']['saved'],['hypr.gaps_in'])
        self.assertIn('gaps_in = 9',self.files['hypr'].read_text())
        # Desfazer esse w volta o 5 ao vivo, não só o arquivo.
        self.call('term','undo')
        self.assertEqual(self.calls()[-1],'hyprctl eval hl.config({ general = { gaps_in = 5 } })')

    def test_undo_of_the_first_save_removes_what_it_created(self):
        self.call('term','set','kitty.size','13')
        self.call('term','save')
        self.call('term','undo')
        self.assertEqual([p for p in self.files.values() if p.exists()],[])

    def test_models_copy_the_file_into_the_greet_folder(self):
        source = self.home/'Imagens'
        source.mkdir()
        (source/'meu gif.gif').write_bytes(b'GIF89a')
        (source/'nota.md').write_text('x')
        self.fake('kitten','')
        first = self.call('greet','add','--kind','img','--name','meu gif',str(source/'meu gif.gif'))['data']
        second = self.call('greet','add','--kind','img','~/Imagens/meu gif.gif')['data']
        folder = self.home/'.config/lw/greet'
        self.assertEqual((first['model']['file'],second['model']['file']),('meu_gif.gif','meu_gif-1.gif'))
        self.assertEqual(sorted(p.name for p in folder.iterdir()),['meu_gif-1.gif','meu_gif.gif','modelos.json'])
        self.assertIn({'id':'modelo:1','name':'meu gif','note':'imagem / gif','model':True},second['options'])
        for argv, code in ((('--kind','txt',str(source/'nota.md')),'invalid'),(('--kind','img',str(source/'nada.gif')),'not_found'),
                           (('--kind','dir',str(source/'nada')),'not_found'),(('--kind','som','x'),'invalid'),(('--kind','cmd',' '),'invalid')):
            with self.subTest(argv=argv):
                self.assertEqual(self.call('greet','add',*argv)['error']['code'],code)
        # Escolhido, aparece na prévia e não sai; trocado, sai com a cópia.
        state = self.call('term','set','greet.mode','modelo:1')['data']
        self.assertEqual(state['preview']['image'],str(folder/'meu_gif.gif'))
        self.assertIn('é a saudação escolhida',self.call('greet','remove','1')['error']['message'])
        self.call('term','set','greet.mode','nada')
        self.call('greet','remove','1')
        self.assertFalse((folder/'meu_gif.gif').exists())
        self.assertEqual([m['id'] for m in self.call('greet','list')['data']['models']],['2'])

    def test_the_preview_follows_scheme_and_prompt(self):
        data = self.call('term','set','colors.scheme','tokyo-night')['data']
        self.assertEqual(data['preview']['background'],'#1a1b26')
        data = self.call('term','set','prompt.style','duas')['data']
        self.assertEqual(data['preview']['body'][0][0],['┌ ','#565f89'.replace('#565f89',data['preview']['colors'][8])])
        self.assertEqual(data['preview']['body'][1][-1],['ls',data['preview']['foreground']])

    def test_the_managed_files_load_what_the_lw_writes(self):
        kitty = (ROOT/'config/kitty/kitty.conf').read_text()
        for line in ('dynamic_background_opacity yes','allow_remote_control socket-only',
                     'listen_on unix:${XDG_RUNTIME_DIR}/lw-kitty-{kitty_pid}'):
            self.assertIn(line+'\n',kitty)
        self.assertTrue((ROOT/'config/fish/config.fish').read_text().rstrip().endswith(
            'test -f ~/.config/lw/terminal/terminal.fish; and source ~/.config/lw/terminal/terminal.fish'))
        if subprocess.run(['sh','-c','command -v lua'],capture_output=True).returncode:
            self.skipTest('sem lua')
        # O rice-appearance.lua roda o hyprland.lua do LW por último (o hl de mentira anota as chamadas).
        self.call('term','set','hypr.gaps_out','3')
        self.call('term','save')
        stub = 'seen = {} hl = { config = function(t) if t.general then seen[#seen+1] = "gaps_out=" .. t.general.gaps_out end end, curve = function() end, animation = function() end } '
        out = subprocess.run(['lua','-e',stub+f'dofile("{ROOT}/config/hypr/rice-appearance.lua") print(table.concat(seen, ","))'],
                             capture_output=True,text=True).stdout.strip()
        self.assertEqual(out,'gaps_out=3')


# ---- DISPOSITIVOS: programas falsos num PATH só deles (nada chega à impressora, ao som, ao Bluetooth nem ao Hyprland)
DEVICE_FAKE = """#!{python}
import json, sys
args = ' '.join(sys.argv[1:])
with open({calls!r}, 'a') as f:
    f.write({name!r} + ' ' + args + '\\n')
for key, (code, out) in {table!r}.items():
    if args == key or (key.endswith('*') and args.startswith(key[:-1])):
        sys.stdout.write(out) if code == 0 else sys.stderr.write(out)
        sys.exit(code)
"""
SINKS = [{'name': 'alsa_output.usb-headset', 'description': 'Headset USB', 'mute': False, 'sample_specification': 's16le 2ch 48000Hz',
          'volume': {'front-left': {'value_percent': '62%'}}, 'properties': {'device.bus': 'usb'}}]
SOURCES = [{'name': 'alsa_output.usb-headset.monitor', 'description': 'Monitor of Headset', 'properties': {'device.class': 'monitor'}},
           {'name': 'alsa_input.usb-headset', 'description': 'Mic USB', 'mute': True, 'volume': {'mono': {'value_percent': '80%'}},
            'properties': {'device.bus': 'usb'}}]
MONITORS = [{'name': 'HDMI-A-1', 'make': 'Dell', 'model': 'P2419H', 'width': 1920, 'height': 1080, 'refreshRate': 74.97,
             'x': 1920, 'y': 0, 'scale': 1.0, 'focused': False, 'dpmsStatus': True, 'disabled': False}]
BT_INFO = {'AC:80:0A:1F:22:9B': 'Device AC:80:0A:1F:22:9B (public)\n\tAlias: Fone WH\n\tIcon: audio-headset\n\tPaired: yes\n\tTrusted: yes\n'
                                '\tConnected: yes\n\tBattery Percentage: 0x46 (70)\n',
           'E4:17:D8:3C:01:7A': 'Device E4:17:D8:3C:01:7A (public)\n\tName: 8BitDo\n\tIcon: input-gaming\n\tPaired: no\n\tConnected: no\n'}


def pen(mounted):
    """O lsblk de um SSD fixo e de um pendrive, montado ou não."""
    part = {'name': 'sdc1', 'path': '/dev/sdc1', 'type': 'part', 'fstype': 'exfat', 'label': 'PEN',
            'mountpoints': ['/run/media/x/PEN'] if mounted else [None], 'fsavail': 21400000000 if mounted else None}
    return json.dumps({'blockdevices': [
        {'name': 'sda', 'path': '/dev/sda', 'type': 'disk', 'rm': False, 'hotplug': False, 'tran': 'sata', 'size': 240000000000,
         'model': 'SSD X', 'rota': False, 'children': [{'name': 'sda1', 'path': '/dev/sda1', 'type': 'part', 'fstype': 'ext4', 'mountpoints': ['/']}]},
        {'name': 'sdc', 'path': '/dev/sdc', 'type': 'disk', 'rm': True, 'hotplug': True, 'tran': 'usb', 'size': 32000000000,
         'model': 'Cruzer', 'vendor': 'SanDisk ', 'rota': False, 'children': [part]},
        {'name': 'zram0', 'path': '/dev/zram0', 'type': 'disk', 'rm': False, 'size': 8000000000}]})


class Devices(unittest.TestCase):
    """lw dev, lw bt e lw hw (módulo DISPOSITIVOS) com programas falsos."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        self.calls = self.home/'calls.txt'
        env = patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config'),
                                      'XDG_STATE_HOME': str(self.home/'state'), 'XDG_DATA_HOME': str(self.home/'data'),
                                      'XDG_CACHE_HOME': str(self.home/'cache'), 'PATH': str(self.bin)})
        env.start()
        self.addCleanup(env.stop)
        import devices, emulators, hardware, health
        self.devices, self.hardware, self.health = devices, hardware, health
        (self.home/'testprint').write_text('teste')
        (self.home/'sounds').mkdir()
        for side in ('Front_Left', 'Front_Right'):
            (self.home/'sounds'/f'{side}.wav').write_text('')
        for target, value in ((devices, {'TESTPRINT': self.home/'testprint', 'SOUNDS': self.home/'sounds'}),
                              (hardware, {'PROC': self.home/'proc', 'SYS': self.home/'sys'}),
                              (health, {'PROC': self.home/'proc', 'SYS': self.home/'sys'}),
                              # Controles: /proc/bus/input e /sys/class/input de mentira (vazios), não os da máquina.
                              (emulators, {'ROOT': self.home/'root'})):
            for name, path in value.items():
                p = patch.object(target, name, path)
                p.start()
                self.addCleanup(p.stop)
        self.fakes()

    def fake(self, name, table):
        """Um programa falso: responde conforme os argumentos e anota cada chamada."""
        (self.bin/name).write_text(DEVICE_FAKE.format(python=sys.executable, calls=str(self.calls), name=name, table=table))
        (self.bin/name).chmod(0o755)

    def fakes(self, mounted=False):
        """A máquina de mentira inteira."""
        self.fake('lpstat', {'-p': (0, 'printer DeskJet is idle.  enabled since Thu\nprinter Velha disabled since Thu -\n'),
                             '-d': (0, 'system default destination: DeskJet\n'),
                             '-v': (0, 'device for DeskJet: usb://HP/DeskJet\ndevice for Velha: socket://10.0.0.9\n'),
                             '-o DeskJet': (0, 'DeskJet-7 lucas 1024 Thu\n')})
        self.fake('lp', {'*': (0, 'request id is DeskJet-8 (1 file(s))\n')})
        self.fake('cancel', {})
        self.fake('pactl', {'-f json list sinks': (0, json.dumps(SINKS)), '-f json list sources': (0, json.dumps(SOURCES)),
                            'get-default-sink': (0, 'alsa_output.usb-headset\n'), 'get-default-source': (0, 'outro\n')})
        self.fake('paplay', {})
        self.fake('hyprctl', {'monitors -j': (0, json.dumps(MONITORS))})
        self.fake('lsblk', {'-J -b -o *': (0, pen(mounted)), '-J -b -d *': (0, pen(mounted))})
        self.fake('udisksctl', {'mount -b /dev/sdc1 --no-user-interaction': (0, 'Mounted /dev/sdc1 at /run/media/x/PEN\n'),
                                '*': (0, '')})
        self.fake('bluetoothctl', {'devices': (0, 'Device AC:80:0A:1F:22:9B Fone WH\nDevice E4:17:D8:3C:01:7A 8BitDo\n'),
                                   'show': (0, 'Controller 00:11:22:33:44:55 pc [default]\n\tAlias: pc\n\tPowered: yes\n'),
                                   **{f'info {mac}': (0, text) for mac, text in BT_INFO.items()},
                                   'pair E4:17:D8:3C:01:7A': (1, 'Failed to pair: org.bluez.Error.AuthenticationFailed\n'),
                                   '*': (0, '')})

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(list(argv) + ['--json'])
        return code, json.loads(out.getvalue())

    def ran(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_the_list_has_every_kind_with_only_what_the_programs_say(self):
        code, result = self.call('dev', 'list')
        self.assertEqual((code, result['ok'], result['action']), (0, True, 'dev list'))
        found = {d['id']: d for d in result['data']['devices']}
        self.assertEqual(list(found), ['printer:DeskJet', 'printer:Velha', 'sink:alsa_output.usb-headset',
                                       'source:alsa_input.usb-headset', 'monitor:HDMI-A-1', 'drive:/dev/sdc'])
        printer = found['printer:DeskJet']
        self.assertEqual((printer['state'], printer['bus'], printer['ok']), ('pronta', 'USB · CUPS', True))
        self.assertIn(['fila', '1 trabalho(s): DeskJet-7'], printer['info'])
        self.assertEqual([a['id'] for a in printer['actions']], ['test', 'cancel'])
        self.assertEqual((found['printer:Velha']['state'], found['printer:Velha']['ok']), ('desativada', False))
        sink = found['sink:alsa_output.usb-headset']
        self.assertEqual((sink['state'], sink['info'][0]), ('padrão', ['volume', '62%']))
        # Trocar a saída padrão é do Noctalia: a tela não oferece.
        self.assertEqual([a['id'] for a in sink['actions']], ['test'])
        self.assertEqual(found['source:alsa_input.usb-headset']['state'], 'conectado · mudo')
        monitor = found['monitor:HDMI-A-1']
        self.assertEqual((monitor['bus'], monitor['actions']), ('1920x1080 @ 75 Hz', []))
        drive = found['drive:/dev/sdc']
        self.assertEqual((drive['name'], drive['state'], [a['id'] for a in drive['actions']]),
                         ('PEN SanDisk Cruzer 32.0 GB', 'não montado', ['mount', 'eject']))
        self.assertNotIn('_parts', drive)
        self.assertEqual(result['data']['missing'], [])

    def test_without_the_programs_the_list_is_empty_and_says_what_to_install(self):
        for program in self.bin.iterdir():
            program.unlink()
        result = self.call('dev', 'list')[1]['data']
        self.assertEqual(result['devices'], [])
        self.assertEqual([m['package'] for m in result['missing']], ['cups', 'libpulse', 'hyprland', 'udisks2'])

    def test_printer_test_page_and_cancel(self):
        code, result = self.call('dev', 'act', 'printer:DeskJet', 'test')
        self.assertEqual((code, result['data']['done']), (0, 'página de teste enviada (DeskJet-8)'))
        self.assertIn(f"lp -d DeskJet {self.home/'testprint'}", self.ran())
        self.assertEqual(self.call('dev', 'act', 'printer:DeskJet', 'cancel')[1]['data']['done'], 'fila de DeskJet cancelada')
        self.assertIn('cancel -a DeskJet', self.ran())

    def test_only_a_device_on_the_list_with_that_action_runs(self):
        for argv, text in ((('printer:Nada', 'test'), 'não encontrado'), (('printer:DeskJet', 'eject'), 'não tem a ação'),
                           (('monitor:HDMI-A-1', 'off'), 'não tem a ação'), (('source:alsa_input.usb-headset', 'mic'), 'lw dev mic')):
            code, result = self.call('dev', 'act', *argv)
            self.assertEqual((code, result['error']['code']), (1, 'invalid'))
            self.assertIn(text, result['error']['message'])
        self.assertFalse([c for c in self.ran() if c.startswith(('lp ', 'cancel', 'paplay', 'udisksctl'))])

    def test_the_speaker_test_is_quiet_left_then_right(self):
        result = self.call('dev', 'act', 'sink:alsa_output.usb-headset', 'test')[1]
        self.assertEqual(result['data']['done'], 'tocou esquerda, depois direita')
        plays = [c for c in self.ran() if c.startswith('paplay')]
        self.assertEqual(plays, [f"paplay --device=alsa_output.usb-headset --volume=16384 {self.home/'sounds'}/Front_{s}.wav"
                                 for s in ('Left', 'Right')])

    def test_the_pen_drive_mounts_opens_and_ejects(self):
        self.assertIn('Mounted /dev/sdc1', self.call('dev', 'act', 'drive:/dev/sdc', 'mount')[1]['data']['done'])
        self.fakes(mounted=True)
        drive = [d for d in self.call('dev', 'list')[1]['data']['devices'] if d['kind'] == 'armazenamento'][0]
        self.assertEqual(([a['id'] for a in drive['actions']], drive['info'][0]), (['open', 'eject'], ['montado em', '/run/media/x/PEN']))
        self.fake('xdg-open', {})
        self.assertEqual(self.call('dev', 'act', 'drive:/dev/sdc', 'open')[1]['data']['done'], 'abrindo /run/media/x/PEN')
        end = time.time() + 5
        while time.time() < end and 'xdg-open /run/media/x/PEN' not in self.ran():
            time.sleep(0.05)
        self.assertIn('xdg-open /run/media/x/PEN', self.ran())
        self.calls.unlink()
        self.assertEqual(self.call('dev', 'act', 'drive:/dev/sdc', 'eject')[1]['data']['done'], 'pode tirar o PEN SanDisk Cruzer 32.0 GB')
        self.assertEqual([c for c in self.ran() if c.startswith('udisksctl')],
                         ['udisksctl unmount -b /dev/sdc1 --no-user-interaction', 'udisksctl power-off -b /dev/sdc --no-user-interaction'])

    def test_the_mic_level_is_a_stream_that_ends(self):
        (self.bin/'parec').write_text(f'#!{sys.executable}\nimport sys\nsys.stdout.buffer.write(b"\\x00\\x40" * 1600 * 3)\n')
        (self.bin/'parec').chmod(0o755)
        out = StringIO()
        self.assertEqual(self.devices.mic_level('alsa_input.usb-headset', seconds=5, out=out), 0)
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[-1], {'done': True})
        self.assertTrue(all(0.8 < x['level'] <= 1 for x in lines[:3]))

    def test_bluetooth_list_and_actions(self):
        code, result = self.call('bt', 'list')
        self.assertEqual((code, result['action']), (0, 'bt list'))
        data = result['data']
        self.assertEqual(data['adapter'], {'name': 'pc', 'powered': True, 'found': True})
        self.assertEqual([(d['name'], d['kind'], d['connected'], d['paired'], d['battery']) for d in data['devices']],
                         [('Fone WH', 'fone', True, True, 70), ('8BitDo', 'controle', False, False, None)])
        self.assertEqual(self.call('bt', 'do', 'disconnect', 'ac:80:0a:1f:22:9b')[0], 0)
        self.assertIn('bluetoothctl disconnect AC:80:0A:1F:22:9B', self.ran())
        self.assertEqual(self.call('bt', 'do', 'power-off')[0], 0)
        self.assertIn('bluetoothctl power off', self.ran())
        self.assertEqual(self.call('bt', 'scan', '--seconds', '3')[0], 0)
        self.assertIn('bluetoothctl --timeout 3 scan on', self.ran())
        # Parear pode pedir PIN: o erro manda para o Noctalia.
        code, result = self.call('bt', 'do', 'pair', 'E4:17:D8:3C:01:7A')
        self.assertEqual((code, result['error']['code']), (1, 'failed'))
        self.assertIn('Noctalia', result['error']['message'])
        for argv in (('do', 'connect', 'nada'), ('do', 'connect'), ('do', 'apagar', 'AC:80:0A:1F:22:9B')):
            self.assertEqual(self.call('bt', *argv)[1]['error']['code'], 'invalid')

    def test_bt_alone_still_opens_the_menu_in_the_terminal(self):
        import bluetooth
        with patch.object(bluetooth, 'run', return_value=0) as menu:
            self.assertEqual(cli.main(['bt']), 0)
        menu.assert_called_once()

    def test_bluetooth_without_bluetoothctl(self):
        (self.bin/'bluetoothctl').unlink()
        code, result = self.call('bt', 'list')
        self.assertEqual((code, result['error']['code']), (1, 'not_found'))
        self.assertIn('bluez-utils', result['error']['message'])

    def machine(self):
        """lscpu, lspci, /proc/meminfo e /sys/class/net de mentira."""
        cpu = {'lscpu': [{'field': 'CPU(s):', 'data': '12'},
                         {'field': 'Model name:', 'data': 'Ryzen 5 5600', 'children': [{'field': 'Core(s) per socket:', 'data': '6'},
                                                                                     {'field': 'Socket(s):', 'data': '1'},
                                                                                     {'field': 'CPU max MHz:', 'data': '4400.0000'},
                                                                                     {'field': 'CPU min MHz:', 'data': '550.0000'}]}]}
        self.fake('lscpu', {'-J': (0, json.dumps(cpu))})
        self.fake('lspci', {'-vmmk': (0, 'Slot:\t01:00.0\nClass:\tVGA compatible controller\nVendor:\tAMD\nDevice:\tRX 6600\nDriver:\tamdgpu\n\n'
                                         'Slot:\t00:1f.3\nClass:\tAudio device\nVendor:\tIntel\nDevice:\tHDA\n')})
        (self.home/'proc').mkdir()
        (self.home/'proc/meminfo').write_text('MemTotal:       16777216 kB\nMemAvailable:   11534336 kB\nSwapTotal:       8388608 kB\n')
        for nic, files in (('enp3s0', {'operstate': 'up', 'speed': '1000'}), ('wlan0', {'operstate': 'down', 'speed': '-1'}), ('lo', {})):
            base = self.home/'sys/class/net'/nic
            (base/'device').mkdir(parents=True)
            if nic == 'wlan0':
                (base/'wireless').mkdir()
            for name, text in files.items():
                (base/name).write_text(text)

    def test_hardware_info_is_read_from_the_machine(self):
        self.machine()
        code, result = self.call('hw', 'info')
        self.assertEqual((code, result['action']), (0, 'hw info'))
        items = {i['id']: i for i in result['data']['items']}
        self.assertEqual(list(items), ['cpu', 'gpu', 'ram', 'disk', 'net'])
        self.assertEqual((items['cpu']['model'], items['cpu']['info'][:2]), ('Ryzen 5 5600', [['núcleos', '6c/12t'], ['clock', '0.6 GHz / 4.4 GHz']]))
        self.assertEqual((items['gpu']['model'], items['gpu']['info']), ('AMD RX 6600', [['driver', 'amdgpu']]))
        self.assertEqual((items['ram']['model'], items['ram']['info']), ('16.0 GiB', [['em uso', '5.0 GiB'], ['swap', '8.0 GiB']]))
        self.assertEqual(items['disk']['model'], 'SSD X 240.0 GB')
        self.assertEqual((items['net']['model'], items['net']['info'][:2]),
                         ('enp3s0 (cabo), wlan0 (Wi-Fi)', [['ligada', 'enp3s0'], ['velocidade', 'enp3s0: 1000 Mb/s']]))
        # Sem os programas dos testes, cada um diz o pacote; o de rede, que falta o servidor.
        self.assertEqual([(i['test']['ready'], i['test']['note']) for i in items.values()][:2],
                         [(False, 'precisa do sysbench'), (False, 'precisa do vkmark')])
        self.assertIn('iperf_server', items['net']['test']['note'])
        self.assertEqual(self.call('hw', 'test', 'cpu')[1]['error']['message'], 'sysbench não instalado: sudo pacman -S sysbench')

    def test_a_test_keeps_its_history_and_compares_with_the_last(self):
        self.machine()
        self.fake('sysbench', {'cpu --threads=12 --time=5 run': (0, 'CPU speed:\n    events per second: 17800.52\n'),
                               'memory*': (0, '102400.00 MiB transferred (11800.25 MiB/sec)\n')})
        first = self.call('hw', 'test', 'cpu')[1]['data']
        self.assertEqual((first['value'], first['unit'], first['previous'], first['best']), (17800.5, 'eventos/s', None, None))
        second = self.call('hw', 'test', 'cpu')[1]['data']
        self.assertEqual((second['previous']['value'], second['best'], len(second['recent'])), (17800.5, 17800.5, 2))
        self.assertEqual(self.call('hw', 'test', 'ram')[1]['data']['value'], 11800.2)
        saved = json.loads((self.home/'data/lw/hardware.json').read_text())['tests']
        self.assertEqual((len(saved['cpu']), len(saved['ram'])), (2, 1))
        for _ in range(25):
            self.hardware.remember('cpu', 1, 'eventos/s')
        self.assertEqual(len(self.hardware.history()['cpu']), 20)
        cpu = [i for i in self.call('hw', 'info')[1]['data']['items'] if i['id'] == 'cpu'][0]['test']
        # O melhor conta só o que ficou guardado (os 20 últimos).
        self.assertEqual((cpu['ready'], cpu['best'], len(cpu['recent'])), (True, 1, 5))

    def test_disk_gpu_and_network_tests(self):
        self.machine()
        target = self.home/'cache/lw/fio-teste.tmp'
        (self.bin/'fio').write_text(f'#!{sys.executable}\nimport json\nopen({str(target)!r}, "w").write("x")\n'
                                    'print("aviso"); print(json.dumps({"jobs": [{"read": {"bw": 3222656}}]}))\n')
        (self.bin/'fio').chmod(0o755)
        self.assertEqual(self.call('hw', 'test', 'disk')[1]['data']['value'], 3300.0)
        self.assertFalse(target.exists())
        self.fake('vkmark', {'': (0, '=====\n                                   vkmark Score: 9100\n')})
        self.assertEqual(self.call('hw', 'test', 'gpu')[1]['data']['value'], 9100)
        self.fake('iperf3', {'-c homelab -t 5 -J': (0, json.dumps({'end': {'sum_received': {'bits_per_second': 938000000}}}))})
        self.assertEqual(self.call('hw', 'test', 'net')[1]['error']['code'], 'invalid')
        (self.home/'.config/lw').mkdir(parents=True)
        (self.home/'.config/lw/config.toml').write_text('[devices]\niperf_server = "homelab"\n')
        self.assertEqual(self.call('hw', 'test', 'net')[1]['data']['value'], 938.0)

    def test_a_test_without_a_number_fails_and_saves_nothing(self):
        self.machine()
        self.fake('sysbench', {'*': (0, 'saída estranha\n')})
        code, result = self.call('hw', 'test', 'cpu')
        self.assertEqual((code, result['error']['code']), (1, 'failed'))
        self.assertIn('saída estranha', result['error']['message'])
        self.assertFalse((self.home/'data/lw/hardware.json').exists())
        self.assertEqual(self.call('hw', 'test', 'nada')[1]['error']['code'], 'invalid')

    # ---- HARDWARE ao vivo e saúde dos discos (lw hw live|disks|ack|check|btop)
    def sensors(self, cpu=91000, gpu='suspended'):
        """hwmon de mentira (coretemp, nvme, drivetemp), a NVIDIA e o /proc/stat e /proc/meminfo."""
        def hwmon(n, name, temps, device=None):
            base = self.home/'sys/class/hwmon'/f'hwmon{n}'
            base.mkdir(parents=True)
            (base/'name').write_text(name + '\n')
            for i, (label, value) in enumerate(temps, 1):
                (base/f'temp{i}_input').write_text(f'{value}\n')
                if label:
                    (base/f'temp{i}_label').write_text(label + '\n')
            if device:
                (base/'device'/device).mkdir(parents=True)
        hwmon(0, 'coretemp', [('Package id 0', cpu), ('Core 0', 50000)])
        hwmon(1, 'nvme', [('Composite', 36850), ('Sensor 1', 40000)], 'nvme0n1')
        hwmon(2, 'drivetemp', [(None, 70000)], 'block/sda')
        card = self.home/'sys/bus/pci/devices/0000:01:00.0'
        (card/'power').mkdir(parents=True)
        (card/'vendor').write_text('0x10de\n')
        (card/'class').write_text('0x030000\n')
        (card/'power/runtime_status').write_text(gpu + '\n')
        (self.home/'proc').mkdir(exist_ok=True)
        (self.home/'proc/stat').write_text('cpu  100 0 100 800 0 0 0 0 0 0\ncpu0 50 0 50 400 0 0 0 0\ncpu1 50 0 50 400 0 0 0 0\nintr 1\n')
        (self.home/'proc/meminfo').write_text('MemTotal:       16777216 kB\nMemFree:  1 kB\nMemAvailable:   12582912 kB\n'
                                              'SwapTotal:       8388608 kB\nSwapFree:        7340032 kB\n')

    def smart(self, active=True):
        """O lsblk com série e espaço, o systemctl e a pasta do smartd numa config."""
        disks = json.dumps({'blockdevices': [
            {'name': 'nvme0n1', 'type': 'disk', 'rm': False, 'tran': 'nvme', 'size': 256000000000, 'model': 'SWG256G', 'serial': 'S3543 07',
             'rota': False, 'children': [{'name': 'nvme0n1p2', 'type': 'part', 'mountpoints': ['/', '/home'], 'fssize': 255000000000,
                                          'fsused': 250000000000, 'fsavail': 5000000000}]},
            {'name': 'sda', 'type': 'disk', 'rm': False, 'tran': 'sata', 'size': 240000000000, 'model': 'Patriot Burst', 'serial': 'PBE1',
             'rota': False, 'children': [{'name': 'sda1', 'type': 'part', 'mountpoints': ['/mnt/dados'], 'fssize': 200000000000,
                                          'fsused': 20000000000, 'fsavail': 180000000000}]},
            {'name': 'zram0', 'type': 'disk', 'rm': False, 'size': 8000000000}]})
        self.fake('lsblk', {'-J -b -o NAME,MODEL,SERIAL*': (0, disks), '-J -b -o *': (0, pen(False)), '-J -b -d *': (0, pen(False))})
        self.fake('systemctl', {'is-active smartd': (0, 'active\n') if active else (3, 'inactive\n')})
        folder = self.home/'smartd'
        folder.mkdir(exist_ok=True)
        (self.home/'.config/lw').mkdir(parents=True, exist_ok=True)
        (self.home/'.config/lw/config.toml').write_text(f'[devices]\nsmartd_dir = "{folder}"\n')
        return folder

    def log(self, path, *fields, at=None):
        stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(at or time.time()))
        with open(path, 'a') as f:
            f.write(stamp + '\t' + '\t'.join(fields) + '\t\n')

    def test_live_reads_usage_and_temperatures_without_waking_the_nvidia(self):
        self.sensors()
        self.fake('nvidia-smi', {'*': (0, '50, 10\n')})
        def busier(_):
            (self.home/'proc/stat').write_text('cpu  175 0 125 900 0 0 0 0 0 0\ncpu0 100 0 50 400 0 0 0 0\ncpu1 75 0 75 450 0 0 0 0\n')
        with patch.object(self.health.time, 'sleep', busier):
            code, result = self.call('hw', 'live')
        self.assertEqual((code, result['action']), (0, 'hw live'))
        data = result['data']
        # 100 ocupados a mais em 200: 50%; o cpu0 só ocupado (100%), o cpu1 meio a meio.
        self.assertEqual((data['cpu']['usage'], data['cpu']['cores'], data['cpu']['temp']), (50.0, [100.0, 50.0], 91.0))
        self.assertEqual(data['ram'], {'used': 4.0, 'total': 16.0, 'percent': 25.0})
        self.assertEqual(data['swap'], {'used': 1.0, 'total': 8.0})
        self.assertEqual(data['gpu']['note'], 'dormindo (economia de energia)')
        self.assertNotIn('nvidia-smi', ' '.join(self.ran()))
        self.assertEqual(data['disks'], [{'name': 'nvme0n1', 'temp': 36.9}, {'name': 'sda', 'temp': 70.0}])
        self.assertEqual([a['id'] for a in data['alerts']], ['temp:CPU', 'temp:sda'])
        self.assertEqual(data['alerts'][0]['text'], 'CPU a 91 °C (limite 90 °C)')

    def test_live_asks_the_nvidia_only_when_awake_and_the_limit_comes_from_the_config(self):
        self.sensors(cpu=60000, gpu='active')
        self.fake('nvidia-smi', {'--query-gpu=temperature.gpu,utilization.gpu --format=csv,noheader,nounits': (0, '87.6, 12\n')})
        (self.home/'.config/lw').mkdir(parents=True)
        (self.home/'.config/lw/config.toml').write_text('[devices]\ngpu_temp_limit = 95\ndisk_temp_limit = 75\n')
        with patch.object(self.health.time, 'sleep', lambda _: None):
            data = self.call('hw', 'live')[1]['data']
        self.assertEqual((data['gpu']['temp'], data['gpu']['usage'], data['gpu']['limit']), (87.6, 12, 95))
        self.assertEqual((data['cpu']['usage'], data['alerts']), (0.0, []))

    def test_disks_read_the_smartd_log_and_warn_when_health_gets_worse(self):
        self.sensors()
        folder = self.smart()
        nvme = folder/'SWG256G-S3543_07.nvme.csv'
        sata = folder/'Patriot_Burst-PBE1.ata.csv'
        self.log(nvme, 'critical-warning;0;', 'temperature;318;', 'available-spare;100;', 'available-spare-threshold;10;',
                 'percentage-used;3;', 'media-errors;0;', 'power-on-hours;2140;', at=time.time() - 86400)
        self.log(nvme, 'critical-warning;0;', 'temperature;318;', 'available-spare;100;', 'available-spare-threshold;10;',
                 'percentage-used;4;', 'media-errors;0;', 'power-on-hours;2150;')
        # ATA: id;normalizado;bruto. A 194 guarda mínima/máxima nos bytes de cima do bruto.
        self.log(sata, '5;100;0;', '9;100;812;', f'194;65;{(20 << 16) | 35};', '231;95;95;', '197;100;0;')
        with patch.object(self.health, 'disk_temps', lambda: {'nvme0n1': 36.9}):
            code, result = self.call('hw', 'disks')
            self.assertEqual((code, result['action']), (0, 'hw disks'))
            data = result['data']
            found = {d['name']: d for d in data['disks']}
            self.assertEqual(list(found), ['nvme0n1', 'sda'])
            n, a = found['nvme0n1'], found['sda']
            self.assertEqual((n['health'], n['wear'], n['spare'], n['hours'], n['temp'], n['worse']), ('boa', 4, 100, 2150, 36.9, False))
            self.assertEqual(n['space'], [{'part': 'nvme0n1p2', 'mount': '/', 'size': '255.0 GB', 'used': '250.0 GB',
                                           'free': '5.0 GB', 'percent': 98.0}])
            # Sem sensor no kernel, a temperatura do SATA vem do smartd.
            self.assertEqual((a['health'], a['wear'], a['hours'], a['temp'], a['kind']), ('boa', 5, 812, 35.0, 'SSD'))
            self.assertEqual(data['smartd'], {'active': True, 'dir': str(folder), 'files': 2, 'note': ''})
            self.assertEqual([x['id'] for x in data['alerts']], ['full:nvme0n1p2'])
            base = json.loads((self.home/'data/lw/disks.json').read_text())['disks']
            self.assertEqual(base['PBE1'], {'health': 'boa', 'defects': {'setores realocados': 0, 'setores pendentes': 0},
                                            'at': base['PBE1']['at']})
            # Oito setores realocados: atenção, e piorou em relação à base.
            self.log(sata, '5;100;8;', '9;100;813;', '194;65;36;', '231;95;95;', '197;100;0;')
            a = {d['name']: d for d in self.call('hw', 'disks')[1]['data']['disks']}['sda']
            self.assertEqual((a['health'], a['reasons'], a['worse'], a['baseline']), ('atenção', ['setores realocados: 8'], True, 'boa'))
            alerts = self.call('hw', 'disks')[1]['data']['alerts']
            self.assertEqual(alerts[-1]['text'], 'sda: saúde piorou (boa → atenção) · lw hw ack sda aceita')
            self.assertEqual(self.call('hw', 'ack', 'sda')[1]['data']['health'], 'atenção')
            a = {d['name']: d for d in self.call('hw', 'disks')[1]['data']['disks']}['sda']
            self.assertEqual((a['health'], a['worse']), ('atenção', False))
            # Mais setores depois de aceitar: avisa de novo, pelo contador que cresceu.
            self.log(sata, '5;100;12;', '9;100;814;', '194;65;36;', '231;95;95;', '197;100;0;')
            alerts = self.call('hw', 'disks')[1]['data']['alerts']
            self.assertEqual(alerts[-1]['text'], 'sda: setores realocados: 8 → 12 · lw hw ack sda aceita')
            self.assertEqual(self.call('hw', 'ack', 'nada')[1]['error']['code'], 'invalid')
        self.assertFalse(any('smartctl' in line for line in self.ran()))

    def test_nvme_in_bad_shape_is_bad_and_old_data_is_marked(self):
        self.sensors()
        folder = self.smart(active=False)
        self.log(folder/'SWG256G-S3543_07.nvme.csv', 'critical_warning;4;', 'available_spare;5;', 'available_spare_threshold;10;',
                 'percentage_used;96;', at=time.time() - 5 * 3600)
        data = self.call('hw', 'disks')[1]['data']
        n = data['disks'][0]
        self.assertEqual((n['health'], n['stale'], n['wear']), ('ruim', True, 96))
        self.assertEqual(n['reasons'], ['aviso crítico do NVMe (4)', 'reserva no fim (5%)', 'desgaste 96%'])
        self.assertEqual(data['disks'][1]['health'], 'sem dados')
        self.assertEqual(data['smartd']['note'], 'o smartd parou: os números são da última vez que ele rodou')
        # Já começou ruim: não "piorou", mas o alerta de saúde ruim fica.
        self.assertEqual([a['id'] for a in data['alerts']], ['bad:S3543 07', 'full:nvme0n1p2', 'temp:sda'])

    def test_without_the_smartd_log_the_note_says_how_to_turn_it_on(self):
        self.sensors()
        self.smart(active=False)
        data = self.call('hw', 'disks')[1]['data']
        self.assertEqual({d['health'] for d in data['disks']}, {'sem dados'})
        self.assertEqual(data['smartd']['note'], 'sem smartmontools: sudo pacman -S smartmontools (e ative o smartd: veja o README do DISPOSITIVOS)')
        self.fake('smartctl', {})
        self.assertIn('o smartd não está rodando', self.call('hw', 'disks')[1]['data']['smartd']['note'])

    def test_check_notifies_each_problem_once(self):
        self.sensors()
        self.smart()
        self.fake('notify-send', {})
        with patch.object(self.health.time, 'sleep', lambda _: None):
            first = self.call('hw', 'check', '--notify')[1]['data']
            again = self.call('hw', 'check', '--notify')[1]['data']
            quiet = self.call('hw', 'check')[1]['data']
        self.assertEqual(first['sent'], ['temp:CPU', 'temp:sda', 'full:nvme0n1p2'])
        self.assertEqual((again['sent'], quiet['sent']), ([], []))
        sent = [line for line in self.ran() if line.startswith('notify-send')]
        self.assertEqual(len(sent), len(first['sent']))
        self.assertIn('notify-send -a LW -u critical DISPOSITIVOS CPU a 91 °C (limite 90 °C)', sent)

    def test_btop_opens_in_the_floating_kitty(self):
        code, result = self.call('hw', 'btop')
        self.assertEqual((code, result['error']['message']), (1, 'kitty não instalado: sudo pacman -S kitty'))
        self.fake('kitty', {})
        self.fake('btop', {})
        with patch.object(self.health.subprocess, 'Popen') as popen:
            data = self.call('hw', 'btop')[1]['data']
        self.assertEqual(popen.call_args[0][0], ['kitty', '--class', 'lw-btop', '--title', 'btop', '-e', 'btop'])
        self.assertTrue(popen.call_args[1]['start_new_session'])
        self.assertEqual(data['done'], 'btop aberto')
        lua = (Path(__file__).resolve().parents[1]/'config/hypr/rice-integration.lua').read_text()
        self.assertRegex(lua, r'hl\.window_rule\(\{ match = \{ class = "\^\(lw-btop\)\$" \}, float = true, center = true')


SEND_CONFIG = """[modules]
send = true

[send]
receive_dir = "~/Recebidos"

[send.destinations]
"Casa" = "pasta:~/casa"
"Samba" = "pasta:~/nao-montado"
"Servidor" = "rsync:servidor:/srv/entrada"
"Meu" = "kdeconnect:Celular Velho"
"Ruim" = "ftp:x"
"""
RSYNC_SENT = 'LW:{name}\n       3,000  45%    1.20MB/s    0:00:01\r       6,000 100%    2.40MB/s    0:00:00 (xfr#1, to-chk=0/1)\n'


class Send(unittest.TestCase):
    """lw send list|push|receive (módulo ENVIAR) com programas falsos."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        self.calls = self.home/'calls.txt'
        env = patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config'),
                                      'XDG_STATE_HOME': str(self.home/'state'), 'PATH': str(self.bin)})
        env.start()
        self.addCleanup(env.stop)
        (self.home/'.config/lw').mkdir(parents=True)
        (self.home/'.config/lw/config.toml').write_text(SEND_CONFIG)
        (self.home/'casa').mkdir()
        self.src = self.home/'src'
        self.src.mkdir()
        (self.src/'foto.jpg').write_bytes(b'x' * 3000)
        (self.src/'album').mkdir()
        (self.src/'album'/'a.txt').write_text('a')
        import send
        self.send = send

    def fake(self, name, table):
        """Um programa falso: responde conforme os argumentos e anota cada chamada."""
        (self.bin/name).write_text(DEVICE_FAKE.format(python=sys.executable, calls=str(self.calls), name=name, table=table))
        (self.bin/name).chmod(0o755)

    def phones(self):
        self.fake('kdeconnect-cli', {'--list-available --id-name-only': (0, 'abc123 Celular Novo\nf00 Celular Velho\n'), '*': (0, '')})

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(list(argv) + ['--json'])
        return code, json.loads(out.getvalue())

    def push(self, dest, *files):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(['send', 'push', dest, *map(str, files)])
        return code, [json.loads(line) for line in out.getvalue().splitlines()]

    def ran(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_a_destination_without_its_program_leaves_the_list(self):
        code, result = self.call('send', 'list')
        self.assertEqual((code, result['ok'], result['action']), (0, True, 'send list'))
        data = result['data']
        self.assertEqual([(d['id'], d['kind'], d['ready']) for d in data['destinations']],
                         [('Casa', 'pasta', True), ('Samba', 'pasta', False)])
        self.assertEqual(data['destinations'][0]['target'], str(self.home/'casa'))
        self.assertIn('samba', data['destinations'][1]['note'])
        self.assertEqual([(m['command'], m['package']) for m in data['missing']],
                         [('kdeconnect-cli', 'kdeconnect'), ('rsync', 'rsync'), ('zenity', 'zenity')])
        self.assertEqual(len(result['warnings']), 1)
        self.assertIn('"Ruim"', result['warnings'][0])
        self.assertEqual((data['receive']['dir'], data['receive']['exists'], data['receive']['kdeconnect']),
                         (str(self.home/'Recebidos'), False, False))

    def test_with_the_programs_the_server_and_the_phones_come_in(self):
        self.fake('rsync', {})
        self.phones()
        found = {d['id']: d for d in self.call('send', 'list')[1]['data']['destinations']}
        self.assertEqual(list(found), ['Casa', 'Samba', 'Servidor', 'Meu', 'kdeconnect:abc123'])
        self.assertTrue(found['Meu']['ready'])
        self.assertEqual((found['kdeconnect:abc123']['name'], found['kdeconnect:abc123']['auto']), ('Celular Novo', True))
        self.assertIn('BatchMode=yes', found['Servidor']['command'])
        (self.bin/'kdeconnect-cli').write_text('#!/bin/sh\nexit 0\n')
        found = {d['id']: d for d in self.call('send', 'list')[1]['data']['destinations']}
        self.assertEqual((list(found)[-1], found['Meu']['ready']), ('Meu', False))

    def test_a_folder_never_gets_a_file_overwritten(self):
        (self.home/'casa'/'foto.jpg').write_text('antiga')
        code, events = self.push('Casa', self.src/'foto.jpg', self.src/'album', self.src/'nada.txt')
        self.assertEqual(code, 1)
        done = [e for e in events if e.get('done')]
        self.assertEqual([Path(e['saved']).name for e in done], ['foto (2).jpg', 'album'])
        self.assertIn('ficou foto (2).jpg', done[0]['note'])
        self.assertEqual((self.home/'casa'/'foto.jpg').read_text(), 'antiga')
        self.assertEqual((self.home/'casa'/'foto (2).jpg').read_bytes(), b'x' * 3000)
        self.assertEqual((self.home/'casa'/'album'/'a.txt').read_text(), 'a')
        self.assertIn({'file': str(self.src/'foto.jpg'), 'percent': 100}, events)
        self.assertEqual([e for e in events if 'error' in e], [{'file': str(self.src/'nada.txt'), 'error': 'o arquivo não existe'}])
        self.assertEqual(events[-1], {'finished': True, 'sent': 2, 'failed': 1, 'dest': 'Casa'})
        self.assertEqual(sorted(p.name for p in (self.home/'casa').iterdir()), ['album', 'foto (2).jpg', 'foto.jpg'])

    def test_a_copy_stopped_halfway_leaves_nothing_behind(self):
        dest = {'target': str(self.home/'casa')}
        with patch.object(self.send.Meter, 'add', side_effect=KeyboardInterrupt), redirect_stdout(StringIO()):
            for source in (self.src/'foto.jpg', self.src/'album'):
                with self.assertRaises(KeyboardInterrupt):
                    self.send.to_folder(dest, source)
        self.assertEqual(list((self.home/'casa').iterdir()), [])

    def test_unknown_or_unready_destinations_send_nothing(self):
        for dest, text in (('Nada', 'destino desconhecido: Nada'), ('Samba', 'Samba: a pasta não existe'),
                           ('Servidor', 'destino desconhecido: Servidor')):
            with self.subTest(dest=dest):
                code, events = self.push(dest, self.src/'foto.jpg')
                self.assertEqual((code, len(events)), (1, 1))
                self.assertIn(text, events[0]['error'])

    def test_the_server_gets_rsync_without_password_or_overwrite(self):
        self.fake('rsync', {'*': (0, RSYNC_SENT.format(name='foto.jpg'))})
        code, events = self.push('Servidor', self.src/'foto.jpg')
        self.assertEqual(code, 0)
        self.assertEqual([e['percent'] for e in events if 'percent' in e], [0, 45, 100])
        self.assertEqual([e.get('speed') for e in events if 'percent' in e][1:], ['1.20MB/s', '2.40MB/s'])
        self.assertEqual(events[-2], {'file': str(self.src/'foto.jpg'), 'done': True, 'saved': 'servidor:/srv/entrada/foto.jpg', 'note': ''})
        self.assertEqual(self.ran(), [f"rsync -a --partial-dir=.lw-parcial --ignore-existing --info=progress2 --out-format=LW:%n "
                                      f"-e ssh -o BatchMode=yes -o ConnectTimeout=10 -- {self.src/'foto.jpg'} servidor:/srv/entrada/"])
        self.fake('rsync', {'*': (0, '           0 100%    0.00kB/s    0:00:00\n')})
        self.assertIn('não sobrescrevi', self.push('Servidor', self.src/'foto.jpg')[1][-2]['note'])
        self.fake('rsync', {'*': (255, 'ssh: connect to host servidor port 22: Connection refused\nrsync error\n')})
        code, events = self.push('Servidor', self.src/'foto.jpg')
        self.assertEqual(code, 1)
        self.assertEqual(events[-2]['error'], 'ssh: connect to host servidor port 22: Connection refused · o ssh precisa entrar sem senha (teste: ssh no servidor)')

    def test_the_phone_gets_files_but_not_folders(self):
        self.phones()
        code, events = self.push('kdeconnect:abc123', self.src/'foto.jpg', self.src/'album')
        self.assertEqual(code, 1)
        self.assertIn('entregue ao KDE Connect', [e for e in events if e.get('done')][0]['note'])
        self.assertIn('não manda pasta', [e for e in events if 'error' in e][0]['error'])
        self.assertIn(f"kdeconnect-cli -d abc123 --share {self.src/'foto.jpg'}", self.ran())
        self.push('Meu', self.src/'foto.jpg')
        self.assertIn(f"kdeconnect-cli -n Celular Velho --share {self.src/'foto.jpg'}", self.ran())

    def test_receive_writes_only_the_folder_line_with_a_backup(self):
        code, result = self.call('send', 'receive')
        self.assertEqual((code, result['ok']), (1, False))
        self.assertIn('pacman -S kdeconnect', result['error']['message'])
        self.phones()
        kc = self.home/'.config/kdeconnect'
        kc.mkdir(parents=True)
        self.assertIn('nenhum aparelho pareado', self.call('send', 'receive')[1]['error']['message'])
        (kc/'trusted_devices').write_text('[abc123]\nname=Celular Novo\ntype=phone\n\n[f00]\nname=Celular Velho\n')
        old = kc/'f00/kdeconnect_share/config'
        old.parent.mkdir(parents=True)
        old.write_text('[General]\nautoshare=true\nincoming_path=/tmp/velha\n\n[Outra]\nincoming_path=fica\n')
        code, result = self.call('send', 'receive')
        self.assertEqual(code, 0)
        data = result['data']
        folder = self.home/'Recebidos'
        self.assertTrue(folder.is_dir())
        self.assertEqual(sorted(data['changed']), ['Celular Novo', 'Celular Velho'])
        self.assertEqual(old.read_text(), f'[General]\nautoshare=true\nincoming_path="{folder}"\n\n[Outra]\nincoming_path=fica\n')
        self.assertEqual((kc/'abc123/kdeconnect_share/config').read_text(), f'[General]\nincoming_path="{folder}"\n')
        self.assertEqual(len(data['backups']), 1)
        self.assertIn('incoming_path=/tmp/velha', Path(data['backups'][0]).read_text())
        self.assertTrue(data['receive']['ready'])
        self.assertEqual(self.call('send', 'receive')[1]['data']['changed'], [])
        (folder/'IMG_2041.jpg').write_bytes(b'12345')
        recent = self.call('send', 'list')[1]['data']['receive']['recent']
        self.assertEqual([(r['name'], r['size']) for r in recent], [('IMG_2041.jpg', 5)])

    def test_the_module_starts_off(self):
        (self.home/'.config/lw/config.toml').write_text('')
        code, result = self.call('send', 'list')
        self.assertEqual((code, result['error']['message']), (1, 'módulo ENVIAR desligado · lw modules enable enviar'))



AI_CONFIG = """[modules]
ai = true

[ai]
url = "{url}"
"""


class FakeOllama:
    """Um servidor ollama falso (http.server numa thread): as rotas que o lw usa, com os campos do ollama de verdade.
    hold: enquanto não for liberado, o /api/chat fica parado depois do primeiro pedaço (para ver a fila)."""

    def __init__(self):
        import http.server
        import threading
        self.requests = []
        self.tags = [{'name': 'qwen2.5-coder:7b', 'size': 4683087332,
                      'details': {'parameter_size': '7.6B', 'quantization_level': 'Q4_K_M', 'family': 'qwen2'}},
                     {'name': 'llama3.2:3b', 'size': 2019393189,
                      'details': {'parameter_size': '3.2B', 'quantization_level': 'Q4_K_M', 'family': 'llama'}}]
        self.ps = [{'name': 'qwen2.5-coder:7b', 'model': 'qwen2.5-coder:7b', 'size': 5000000000, 'size_vram': 4000000000,
                    'expires_at': '2099-01-01T00:00:00.123456789-03:00',
                    'details': {'parameter_size': '7.6B', 'quantization_level': 'Q4_K_M'}}]
        self.reply = ['Troque ', 'assim:\n', '```\nsed -i s/a/b/ x\n```\n']
        self.hold = threading.Event()
        self.hold.set()
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, value, code=200):
                body = json.dumps(value).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def stream(self, items):
                self.send_response(200)
                self.send_header('Content-Type', 'application/x-ndjson')
                self.end_headers()
                try:
                    for i, item in enumerate(items):
                        self.wfile.write((json.dumps(item) + '\n').encode())
                        self.wfile.flush()
                        if i == 0:
                            fake.hold.wait(20)
                except (BrokenPipeError, ConnectionResetError):
                    pass            # o lw cancelou (x): o ollama de verdade também só para de mandar

            def body(self):
                size = int(self.headers.get('Content-Length') or 0)
                return json.loads(self.rfile.read(size)) if size else None

            def do_GET(self):
                fake.requests.append(('GET', self.path, None))
                if self.path == '/api/version':
                    return self.send({'version': '0.12.0'})
                if self.path == '/api/ps':
                    return self.send({'models': fake.ps})
                if self.path == '/api/tags':
                    return self.send({'models': fake.tags})
                self.send({'error': 'not found'}, 404)

            def do_DELETE(self):
                body = self.body()
                fake.requests.append(('DELETE', self.path, body))
                if not any(m['name'] == body['model'] for m in fake.tags):
                    return self.send({'error': f"model '{body['model']}' not found"}, 404)
                fake.tags = [m for m in fake.tags if m['name'] != body['model']]
                self.send_response(200)
                self.send_header('Content-Length', '0')
                self.end_headers()

            def do_POST(self):
                body = self.body()
                fake.requests.append(('POST', self.path, body))
                if self.path == '/api/show':
                    return self.send({'model_info': {'general.architecture': 'qwen2', 'qwen2.context_length': 32768}})
                if self.path == '/api/chat':
                    done = {'done': True, 'eval_count': 80, 'eval_duration': 2000000000, 'total_duration': 2500000000,
                            'message': {'role': 'assistant', 'content': ''}}
                    return self.stream([{'message': {'role': 'assistant', 'content': p}, 'done': False} for p in fake.reply] + [done])
                if self.path == '/api/generate':
                    if 'prompt' not in body:
                        return self.send({'model': body['model'], 'done': True, 'done_reason': 'unload' if body.get('keep_alive') == 0 else 'load'})
                    return self.stream([{'response': 'feat: ', 'done': False}, {'response': 'algo', 'done': False},
                                        {'response': '', 'done': True, 'eval_count': 10, 'eval_duration': 500000000}])
                if self.path == '/api/pull':
                    return self.stream([{'status': 'pulling manifest'},
                                        {'status': 'pulling abc', 'digest': 'abc', 'total': 200, 'completed': 50},
                                        {'status': 'pulling abc', 'digest': 'abc', 'total': 200, 'completed': 200},
                                        {'status': 'success'}])
                self.send({'error': 'not found'}, 404)

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.hold.set()
        self.server.shutdown()
        self.server.server_close()

    def posted(self, path):
        return [b for method, p, b in self.requests if p == path and method != 'GET']


class Ai(unittest.TestCase):
    """lw ai … (módulo IA) contra um servidor ollama falso."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        (self.home/'run').mkdir()
        self.ollama = FakeOllama()
        self.addCleanup(self.ollama.close)
        self.env = {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config'), 'XDG_DATA_HOME': str(self.home/'data'),
                    'XDG_STATE_HOME': str(self.home/'state'), 'XDG_RUNTIME_DIR': str(self.home/'run'), 'PATH': str(self.bin)}
        env = patch.dict(os.environ, self.env)
        env.start()
        self.addCleanup(env.stop)
        (self.home/'proc').mkdir()
        proc = patch.object(agents, 'PROC', self.home/'proc')      # nenhum agente: o /proc de verdade fica de fora
        proc.start()
        self.addCleanup(proc.stop)
        self.config(self.ollama.url)

    def config(self, url):
        (self.home/'.config/lw').mkdir(parents=True, exist_ok=True)
        (self.home/'.config/lw/config.toml').write_text(AI_CONFIG.format(url=url))

    def program(self, name, text='#!/bin/sh\nexit 0\n'):
        (self.bin/name).write_text(text)
        (self.bin/name).chmod(0o755)

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(list(argv) + ['--json'])
        return code, json.loads(out.getvalue())

    def flow(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(list(argv))
        return code, [json.loads(line) for line in out.getvalue().splitlines()]

    def spawn(self, *argv):
        """Um lw ai em outro processo (a fila é entre processos)."""
        return subprocess.Popen([sys.executable, str(Path(__file__).resolve().parents[1]/'extras/rice.py'), 'ai', *argv],
                                env=dict(self.env, PATH=str(self.bin) + ':/usr/bin:/bin'), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def started(self, *argv):
        proc = self.spawn(*argv)
        self.addCleanup(lambda: (proc.kill(), proc.communicate()))
        return proc

    def until(self, test, limit=15):
        end = time.time() + limit
        while time.time() < end:
            value = test()
            if value:
                return value
            time.sleep(0.05)
        self.fail('não aconteceu a tempo')

    def tasks(self):
        return self.call('ai', 'status')[1]['data']['tasks']

    def test_without_ollama_it_says_how_to_install(self):
        self.config('http://127.0.0.1:9')       # porta fechada: ninguém responde
        code, result = self.call('ai', 'status')
        self.assertEqual((code, result['ok'], result['action']), (0, True, 'ai status'))
        data = result['data']
        self.assertEqual((data['installed'], data['running'], data['loaded'], data['processes']), (False, False, [], []))
        self.assertIn('sudo pacman -S --needed ollama', data['install'])
        self.assertIn('127.0.0.1:9', data['error'])
        # Instalado e parado: o mesmo status, com o comando de subir.
        self.program('ollama')
        data = self.call('ai', 'status')[1]['data']
        self.assertEqual((data['installed'], data['running']), (True, False))
        self.assertIn('sudo systemctl enable --now ollama', data['start'])
        # Os comandos que precisam do servidor falham com a mensagem, sem travar.
        code, result = self.call('ai', 'models')
        self.assertEqual((code, result['ok']), (1, False))
        self.assertIn('não responde', result['error']['message'])
        code, lines = self.flow('ai', 'ask', 'oi')
        self.assertEqual(code, 1)
        self.assertIn('não responde', lines[-1]['error'])

    def test_status_shows_only_what_ollama_gives(self):
        data = self.call('ai', 'status')[1]['data']
        self.assertEqual((data['running'], data['version'], data['model']), (True, '0.12.0', 'qwen2.5-coder:7b'))
        [m] = data['loaded']
        self.assertEqual((m['name'], m['size'], m['vram'], m['gpu'], m['ctx'], m['quant']),
                         ('qwen2.5-coder:7b', 5000000000, 4000000000, 80, None, 'Q4_K_M'))
        self.assertGreater(m['expires_in'], 10 ** 9)
        # Sem pedido do lw, o carregado está ocioso; nada de pid, CPU ou tarefa inventada.
        self.assertEqual([(p['model'], p['state'], p['tasks']) for p in data['processes']], [('qwen2.5-coder:7b', 'ociosa', [])])
        self.assertEqual(data['tasks'], [])
        # [ai] model manda mais que o carregado.
        (self.home/'.config/lw/config.toml').write_text(AI_CONFIG.format(url=self.ollama.url) + 'model = "llama3.2:3b"\n')
        self.assertEqual(self.call('ai', 'status')[1]['data']['model'], 'llama3.2:3b')

    def test_models_list_the_installed_with_what_is_loaded(self):
        code, result = self.call('ai', 'models')
        self.assertEqual((code, result['action']), (0, 'ai models'))
        rows = result['data']['models']
        self.assertEqual([(m['name'], m['loaded'], m['ctx'], m['quant'], m['uses'], m['pulling']) for m in rows],
                         [('qwen2.5-coder:7b', True, 32768, 'Q4_K_M', 0, None), ('llama3.2:3b', False, 32768, 'Q4_K_M', 0, None)])

    def test_a_question_streams_and_the_conversation_is_kept(self):
        attached = self.home/'erro.txt'
        attached.write_text("style.css:42: unknown property 'gap'")
        code, lines = self.flow('ai', 'ask', 'por que a waybar não sobe?', '--attach', f'file:{attached}')
        self.assertEqual(code, 0)
        self.assertEqual([l['state'] for l in lines[:2]], ['na fila', 'rodando'])
        self.assertEqual(''.join(l.get('token', '') for l in lines), ''.join(self.ollama.reply))
        end = lines[-1]
        self.assertEqual((end['done'], end['tps'], end['tokens'], end['seconds'], end['code']), (True, 40.0, 80, 2.5, 'sed -i s/a/b/ x'))
        ident = lines[0]['chat']
        # O contexto vai para o ollama, mas a conversa mostra só a pergunta e o nome do anexo.
        [sent] = self.ollama.posted('/api/chat')
        self.assertEqual(sent['model'], 'qwen2.5-coder:7b')
        self.assertIn("unknown property 'gap'", sent['messages'][0]['content'])
        convo = self.call('ai', 'chat', ident)[1]['data']
        self.assertEqual([(m['role'], m['content']) for m in convo['messages']],
                         [('user', 'por que a waybar não sobe?'), ('assistant', ''.join(self.ollama.reply))])
        self.assertEqual(convo['messages'][0]['context'], [str(attached)])
        # A segunda pergunta leva a conversa inteira.
        code, lines = self.flow('ai', 'ask', 'e agora?', '--chat', ident)
        self.assertEqual(code, 0)
        self.assertEqual([m['role'] for m in self.ollama.posted('/api/chat')[1]['messages']], ['user', 'assistant', 'user'])
        data = self.call('ai', 'chats')[1]['data']
        self.assertEqual([(c['id'], c['title'], c['count'], c['ago']) for c in data['chats']],
                         [(ident, 'por que a waybar não sobe?', 4, 'agora')])
        self.assertEqual([c['id'] for c in data['contexts']], ['kitty', 'hypr', 'file'])
        # O uso conta para o MODELOS e o tok/s fica para a barra lateral.
        self.assertEqual(self.call('ai', 'models')[1]['data']['models'][0]['uses'], 2)
        self.assertEqual(self.call('ai', 'status')[1]['data']['last']['tps'], 40.0)
        # Conversa que não existe e id com barra.
        self.assertEqual(self.call('ai', 'chat', 'nada')[1]['error']['code'], 'not_found')
        self.assertEqual(self.call('ai', 'chat', '../x')[1]['error']['code'], 'invalid')

    def test_requests_wait_in_the_lw_queue_in_order(self):
        self.ollama.hold.clear()
        first = self.started('ask', 'primeira')
        self.until(lambda: [t['state'] for t in self.tasks()] == ['rodando'])
        second = self.started('ask', 'segunda')
        self.until(lambda: [t['state'] for t in self.tasks()] == ['rodando', 'na fila'])
        data = self.call('ai', 'status')[1]['data']
        [proc] = data['processes']
        self.assertEqual((proc['model'], proc['state'], [t['title'] for t in proc['tasks']]),
                         ('qwen2.5-coder:7b', 'ocupada', ['chat · primeira', 'chat · segunda']))
        self.assertEqual(proc['tasks'][0]['pid'], first.pid)
        self.assertEqual(len(self.ollama.posted('/api/chat')), 1)     # a segunda não chegou ao ollama
        self.ollama.hold.set()
        self.assertEqual((first.wait(15), second.wait(15)), (0, 0))
        self.assertEqual([b['messages'][-1]['content'] for b in self.ollama.posted('/api/chat')], ['primeira', 'segunda'])
        self.assertEqual(self.tasks(), [])

    def test_cancel_stops_the_request_and_keeps_what_came(self):
        self.ollama.hold.clear()
        asking = self.started('ask', 'longa')
        [task] = self.until(lambda: [t for t in self.tasks() if t['state'] == 'rodando' and t['tokens']])
        code, result = self.call('ai', 'cancel', task['id'])
        self.assertEqual((code, result['data']['title']), (0, 'chat · longa'))
        self.assertEqual(asking.wait(10), 130)
        self.assertEqual(self.tasks(), [])
        [c] = self.call('ai', 'chats')[1]['data']['chats']
        last = self.call('ai', 'chat', c['id'])[1]['data']['messages'][-1]
        self.assertEqual((last['content'], last['cut']), ('Troque ', True))
        # Um pedido cujo processo morreu sai sozinho da fila.
        stale = self.home/'data/lw/ai/fila/1-999999.json'
        stale.write_text(json.dumps({'id': '1-999999', 'pid': 999999999, 'lane': 'gerar', 'state': 'rodando', 'model': 'x', 'kind': 'chat', 'title': 't'}))
        self.assertEqual(self.tasks(), [])
        self.assertFalse(stale.exists())
        self.assertEqual(self.call('ai', 'cancel', 'nada')[1]['error']['code'], 'not_found')

    def test_load_unload_pull_and_remove_use_the_api(self):
        self.assertEqual(self.call('ai', 'load', 'llama3.2:3b')[1]['data'], {'model': 'llama3.2:3b', 'loaded': True})
        self.assertEqual(self.call('ai', 'unload', 'llama3.2:3b')[1]['data'], {'model': 'llama3.2:3b', 'loaded': False})
        self.assertEqual(self.ollama.posted('/api/generate'), [{'model': 'llama3.2:3b'}, {'model': 'llama3.2:3b', 'keep_alive': 0}])
        code, lines = self.flow('ai', 'pull', 'gemma3:12b')
        self.assertEqual(code, 0)
        self.assertEqual([l.get('percent') for l in lines if 'status' in l], [None, 25, 100, None])
        self.assertTrue(lines[-1]['done'])
        self.assertEqual(self.ollama.posted('/api/pull'), [{'model': 'gemma3:12b', 'stream': True}])
        code, result = self.call('ai', 'rm', 'llama3.2:3b')
        self.assertEqual((code, result['data']['removed']), (0, True))
        self.assertEqual([m['name'] for m in self.call('ai', 'models')[1]['data']['models']], ['qwen2.5-coder:7b'])
        code, result = self.call('ai', 'rm', 'llama3.2:3b')
        self.assertEqual((code, result['error']['message']), (1, "ollama: model 'llama3.2:3b' not found"))
        self.assertEqual(self.call('ai', 'load', 'a b')[1]['error']['code'], 'invalid')

    def test_prompts_are_saved_with_backup_and_run_through_the_queue(self):
        data = self.call('ai', 'prompt', 'list')[1]['data']
        self.assertTrue(data['examples'])
        self.assertEqual([p['id'] for p in data['prompts']], ['explicar', 'commit', 'resumir', 'traduzir'])
        self.assertEqual(data['prompts'][1]['command'], 'lw ai run commit')
        code, result = self.call('ai', 'prompt', 'save', 'revisar', '--name', 'revisar C', '--template', 'Aponte bugs:\n{{entrada}}')
        self.assertEqual((code, result['data']['created'], result['data']['backup']), (0, True, None))
        saved = json.loads((self.home/'.config/lw/ai/prompts.json').read_text())['prompts']
        self.assertEqual([p['id'] for p in saved], ['explicar', 'commit', 'resumir', 'traduzir', 'revisar'])
        result = self.call('ai', 'prompt', 'save', 'revisar', '--name', 'revisar código')[1]
        self.assertTrue(Path(result['data']['backup']).exists())
        self.assertEqual(result['data']['prompt']['template'], 'Aponte bugs:\n{{entrada}}')
        self.assertEqual(self.call('ai', 'prompt', 'save', 'novo')[1]['error']['code'], 'invalid')
        self.assertEqual(self.call('ai', 'prompt', 'remove', 'traduzir')[1]['data']['removed'], True)
        self.assertNotIn('traduzir', [p['id'] for p in self.call('ai', 'prompt', 'list')[1]['data']['prompts']])
        # --lines para a tela; sem ele, só o texto (para o pipe).
        code, lines = self.flow('ai', 'run', 'revisar', 'int x;', '--lines')
        self.assertEqual((code, ''.join(l.get('token', '') for l in lines), lines[-1]['tps']), (0, 'feat: algo', 20.0))
        self.assertEqual(self.ollama.posted('/api/generate')[-1]['prompt'], 'Aponte bugs:\nint x;')
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(['ai', 'run', 'commit', 'diff']), 0)
        self.assertEqual(out.getvalue(), 'feat: algo\n')
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(['ai', 'run', 'nada', 'x']), 1)

    def test_contexts_come_from_the_real_programs(self):
        self.program('hyprctl', '#!/bin/sh\n[ "$1" = configerrors ] && echo "linha 3: erro"\n')
        self.assertEqual(self.call('ai', 'context', 'hypr')[1]['data']['text'], 'linha 3: erro')
        self.program('kitty', '#!/bin/sh\necho "$*" > "$HOME/kitty-args"; echo "make: *** erro 2"\n')
        self.assertEqual(self.call('ai', 'context', 'kitty')[1]['error']['message'], 'nenhum kitty com controle remoto aberto')
        (self.home/'run/lw-kitty-42').write_text('')
        data = self.call('ai', 'context', 'kitty')[1]['data']
        self.assertEqual(data['text'], 'make: *** erro 2')
        self.assertEqual((self.home/'kitty-args').read_text().split()[:2], ['@', '--to'])
        self.assertIn('last_non_empty_output', (self.home/'kitty-args').read_text())
        self.assertEqual(self.call('ai', 'context', 'outro')[1]['error']['code'], 'invalid')

    def test_a_disabled_module_refuses(self):
        (self.home/'.config/lw/config.toml').write_text('')
        code, result = self.call('ai', 'status')
        self.assertEqual((code, result['error']['message']), (1, 'módulo IA desligado · lw modules enable ia'))


class AiAgents(unittest.TestCase):
    """lw ai status → agents e lw ai agent open|stop, com um /proc falso montado como o da sessão real
    (claude com o exe em versions/2.1.332, agy do Antigravity, codex node + binário nativo)."""
    config, program, call, until = Ai.config, Ai.program, Ai.call, Ai.until

    def setUp(self):
        Ai.setUp(self)
        self.proc = self.home/'proc'
        (self.proc/'uptime').write_text('10000.00 20000.00\n')
        (self.home/'work/rice').mkdir(parents=True)
        (self.home/'work/outro').mkdir(parents=True)

    def fake(self, pid, comm, argv, ppid=1, ticks=0, start=900000, rss_pages=1000, cwd=None):
        """Um processo no /proc falso: stat (utime, starttime), statm, cmdline, comm e o link cwd."""
        d = self.proc/str(pid)
        d.mkdir(exist_ok=True)
        rest = ['S', ppid, pid, pid, 0, -1, 0, 0, 0, 0, 0, ticks, 0, 0, 0, 20, 0, 1, 0, start, 0, rss_pages]
        (d/'stat').write_text(f'{pid} ({comm}) ' + ' '.join(map(str, rest)) + '\n')
        (d/'statm').write_text(f'5000 {rss_pages} 100 1 0 1 0\n')
        (d/'cmdline').write_text('\0'.join(argv) + '\0')
        (d/'comm').write_text(comm + '\n')
        if cwd and not (d/'cwd').is_symlink():
            (d/'cwd').symlink_to(cwd)

    def session(self):
        """Como estava a máquina: claude (com dois shells filhos que têm .claude na linha), agy, codex node → nativo."""
        home = str(self.home)
        self.fake(500, 'claude', ['claude', '-p', '--permission-mode', 'auto', '--append-system-prompt', 'SEGREDO do prompt'],
                  ppid=400, start=700000, rss_pages=70000, cwd=self.home/'work/rice')
        self.fake(501, 'zsh', ['/usr/bin/zsh', '-c', f'source {home}/.claude/shell-snapshots/snapshot-zsh.sh && make'],
                  ppid=500, rss_pages=2000, cwd=self.home/'work/rice')
        self.fake(502, 'make', ['make', 'test'], ppid=501, rss_pages=3000, cwd=self.home/'work/rice')
        # Outro claude aberto pelo shell do primeiro (claude -p dentro do claude): é outro agente.
        self.fake(503, 'claude', ['claude', '-p'], ppid=501, rss_pages=9000, cwd=self.home/'work/outro')
        self.fake(600, 'agy', [f'{home}/.local/bin/agy'], ppid=400, start=800000, rss_pages=40000, cwd=self.home/'work/outro')
        self.fake(700, 'node', ['node', f'{home}/.local/bin/codex', 'exec', 'conserta o teste'], ppid=400, rss_pages=10000,
                  cwd=self.home/'work/outro')
        self.fake(701, 'codex', [f'{home}/.local/lib/node_modules/@openai/codex/vendor/x86_64/codex/codex', 'exec'],
                  ppid=700, rss_pages=20000, cwd=self.home/'work/outro')
        # Não são agentes: um editor aberto na pasta .claude e o próprio servidor do ollama.
        self.fake(800, 'nvim', ['nvim', f'{home}/.claude/settings.json'], cwd=self.home/'work/rice')
        self.fake(900, 'ollama', ['/usr/bin/ollama', 'serve'])

    def test_agents_are_found_by_the_program_name_and_merged_per_tree(self):
        self.session()
        def busy(seconds):          # entre as duas leituras, o make (filho do claude) gastou 0,2 s de CPU
            self.fake(502, 'make', ['make', 'test'], ppid=501, ticks=20, rss_pages=3000)
        with patch.object(agents, 'wait', busy):
            data = self.call('ai', 'status')[1]['data']
        self.assertEqual(sorted((a['id'], a['pid']) for a in data['agents']),
                         [('antigravity', 600), ('claude', 500), ('claude', 503), ('codex', 700)])
        found = {a['id']: a for a in data['agents'] if a['pid'] != 503}
        claude = found['claude']
        self.assertEqual((claude['name'], claude['pid'], claude['cwd'], claude['children']),
                         ('Claude Code', 500, str(self.home/'work/rice'), 2))
        self.assertEqual(claude['age'], int(10000 - 700000 / agents.TICK))
        self.assertEqual(claude['ram'], (70000 + 2000 + 3000) * agents.PAGE)
        self.assertEqual(claude['state'], 'ocupado')
        self.assertGreater(claude['cpu'], 2)
        # O prompt não sai: só o programa e as opções.
        self.assertEqual(claude['command'], 'claude -p --permission-mode --append-system-prompt')
        self.assertNotIn('SEGREDO', json.dumps(data))
        self.assertEqual((found['antigravity']['name'], found['antigravity']['state'], found['antigravity']['cpu']),
                         ('Antigravity', 'parado', 0.0))
        # codex: o script node e o binário nativo são um agente só, com a RAM dos dois.
        codex = found['codex']
        self.assertEqual((codex['pid'], codex['children'], codex['ram'], codex['command']),
                         (700, 1, 30000 * agents.PAGE, 'node codex'))
        # Nada de tarefa inventada: só o que o /proc mostra.
        self.assertEqual(set(claude), {'id', 'name', 'pid', 'cwd', 'command', 'age', 'cpu', 'ram', 'children', 'state', 'start'})

    def test_the_cpu_window_is_the_time_between_two_readings(self):
        self.session()
        waits = []
        with patch.object(agents, 'wait', waits.append):
            self.call('ai', 'status')
            self.assertEqual(len(waits), 1)
            # A leitura anterior tem 1 s: vale como janela, sem esperar de novo.
            cache = agents.cache_path()
            saved = json.loads(cache.read_text())
            cache.write_text(json.dumps({'at': saved['at'] - 1, 'ticks': saved['ticks']}))
            self.fake(600, 'agy', [f'{self.home}/.local/bin/agy'], ppid=400, start=800000, ticks=50, rss_pages=40000)
            found = {a['id']: a for a in self.call('ai', 'status')[1]['data']['agents']}
            self.assertEqual(len(waits), 1)
        self.assertEqual(found['antigravity']['state'], 'ocupado')
        self.assertAlmostEqual(found['antigravity']['cpu'], 50 / agents.TICK * 100, delta=10)
        # O limite vem da config.
        (self.home/'.config/lw/config.toml').write_text(AI_CONFIG.format(url=self.ollama.url) + 'busy_cpu = 1000\n')
        with patch.object(agents, 'wait', lambda s: None):
            states = {a['id']: a['state'] for a in self.call('ai', 'status')[1]['data']['agents']}
        self.assertEqual(set(states.values()), {'parado'})

    def test_stop_and_open_terminal(self):
        sleeper = subprocess.Popen(['/bin/sleep', '60'])
        self.addCleanup(lambda: (sleeper.kill(), sleeper.wait()))
        self.fake(sleeper.pid, 'claude', ['claude'], start=123, cwd=self.home/'work/rice')
        self.fake(42, 'bash', ['bash'])
        # Não é agente, ou o pid virou outro processo: recusa.
        self.assertEqual(self.call('ai', 'agent', 'stop', '42')[1]['error']['message'], 'nenhum agente de IA com pid 42')
        code, result = self.call('ai', 'agent', 'stop', str(sleeper.pid), '--start', '999')
        self.assertEqual((code, result['ok']), (1, False))
        self.assertIsNone(sleeper.poll())
        # Terminal na pasta dele.
        self.program('kitty', '#!/bin/sh\necho "$*" > "$HOME/kitty-args"\n')
        code, result = self.call('ai', 'agent', 'open', str(sleeper.pid))
        self.assertEqual((code, result['data']['cwd']), (0, str(self.home/'work/rice')))
        self.until(lambda: (self.home/'kitty-args').exists())
        self.assertEqual((self.home/'kitty-args').read_text().split(), ['--directory', str(self.home/'work/rice')])
        # Encerrar: SIGTERM.
        code, result = self.call('ai', 'agent', 'stop', str(sleeper.pid), '--start', '123')
        self.assertEqual((code, result['data']['signal'], result['data']['name']), (0, 'SIGTERM', 'Claude Code'))
        self.assertEqual(sleeper.wait(5), -signal.SIGTERM)

    def test_models_show_the_ollama_folder_and_free_space(self):
        (self.home/'models').mkdir()
        self.program('systemctl', f'#!/bin/sh\necho "HOME=/var/lib/ollama OLLAMA_MODELS={self.home}/models"\n')
        store = self.call('ai', 'models')[1]['data']['store']
        self.assertEqual((store['path'], store['origin'], store['exists']),
                         (str(self.home/'models'), 'OLLAMA_MODELS do serviço ollama', True))
        st = os.statvfs(self.home)
        self.assertAlmostEqual(store['free'], st.f_bavail * st.f_frsize, delta=1 << 30)
        # Serviço sem OLLAMA_MODELS: o padrão do ollama no HOME do serviço; pasta que não existe mede o disco de cima.
        self.program('systemctl', f'#!/bin/sh\necho "HOME={self.home}/svc"\n')
        store = self.call('ai', 'models')[1]['data']['store']
        self.assertEqual((store['path'], store['exists']), (str(self.home/'svc/.ollama/models'), False))
        self.assertIsNotNone(store['free'])
        # Sem systemctl: ~/.ollama/models.
        (self.bin/'systemctl').unlink()
        self.assertEqual(self.call('ai', 'models')[1]['data']['store']['path'], str(self.home/'.ollama/models'))


MENUS_CONFIG = """[modules]
menus = true

[menus]
file_dirs = ["~/docs"]
history = 3
"""
DESKTOP = """[Desktop Entry]
Type=Application
Name={name}
Name[pt_BR]={name_pt}
Comment={about}
Exec={exec}
{extra}
[Desktop Action Nova]
Name=Janela nova
Exec=nao-use-esta
"""


class Menus(unittest.TestCase):
    """lw menu … (módulo MENUS) com .desktop, programas falsos e um HOME temporário. Nada encosta na sessão."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home/'bin'
        self.bin.mkdir()
        self.calls = self.home/'calls.txt'
        self.system = self.home/'usr/share'
        env = patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config'),
                                      'XDG_DATA_HOME': str(self.home/'.local/share'), 'XDG_DATA_DIRS': str(self.system),
                                      'XDG_STATE_HOME': str(self.home/'state'), 'XDG_CURRENT_DESKTOP': 'Hyprland',
                                      'LANG': 'pt_BR.UTF-8', 'PATH': str(self.bin)})
        env.start()
        self.addCleanup(env.stop)
        (self.home/'.config/lw').mkdir(parents=True)
        (self.home/'.config/lw/config.toml').write_text(MENUS_CONFIG)
        self.app('editor.desktop', 'Text Editor', 'Editor de texto', 'Escreve', 'gedit %U')
        self.app('calc.desktop', 'Calculator', 'Calculadora', 'Contas', 'gnome-calculator')
        self.app('btop.desktop', 'btop', 'btop', 'Monitor', 'btop', 'Terminal=true')
        self.app('escondido.desktop', 'Hidden', 'Escondido', '', 'x', 'NoDisplay=true')
        self.app('kde.desktop', 'KDE only', 'Só KDE', '', 'x', 'OnlyShowIn=KDE;')
        self.app('falta.desktop', 'Missing', 'Sem programa', '', 'x', 'TryExec=nao-existe')
        # O do usuário vale por cima do do sistema.
        self.app('calc.desktop', 'Calc', 'Minha calculadora', 'Contas', 'qalculate-gtk', base=self.home/'.local/share')
        (self.home/'docs/.oculto').mkdir(parents=True)
        (self.home/'docs/notas.md').write_text('')
        (self.home/'docs/.oculto/notas-velhas.md').write_text('')
        self.spawned = []
        spawn = patch('menus.spawn', side_effect=lambda argv: self.spawned.append(argv))
        spawn.start()
        self.addCleanup(spawn.stop)
        import menus
        self.menus = menus

    def app(self, file, name, name_pt, about, exec, extra='', base=None):
        folder = (base or self.system)/'applications'
        folder.mkdir(parents=True, exist_ok=True)
        (folder/file).write_text(DESKTOP.format(name=name, name_pt=name_pt, about=about, exec=exec, extra=extra))

    def fake(self, name, table):
        (self.bin/name).write_text(DEVICE_FAKE.format(python=sys.executable, calls=str(self.calls), name=name, table=table))
        (self.bin/name).chmod(0o755)

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main(list(argv) + ['--json'])
        return code, json.loads(out.getvalue())

    def data(self, *argv):
        code, result = self.call(*argv)
        self.assertEqual((code, result['ok']), (0, True), result)
        return result['data']

    def ran(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def titles(self, text):
        return [(i['group'], i['title']) for i in self.data('menu', 'search', text)['items']]

    def test_the_launcher_lists_the_desktop_files_that_would_show(self):
        found = self.menus.apps()
        self.assertEqual(sorted(found), ['btop.desktop', 'calc.desktop', 'editor.desktop'])
        self.assertEqual((found['calc.desktop']['name'], found['calc.desktop']['exec']), ('Minha calculadora', ['qalculate-gtk']))
        self.assertEqual(found['editor.desktop']['exec'], ['gedit'])
        self.assertTrue(found['btop.desktop']['terminal'])
        self.assertEqual(self.titles(''), [('APPS', 'btop'), ('APPS', 'Editor de texto'), ('APPS', 'Minha calculadora')])
        self.assertEqual(self.titles('edi')[0], ('APPS', 'Editor de texto'))

    def test_what_was_opened_comes_first_as_recent(self):
        self.data('menu', 'open', 'app:calc.desktop')
        self.data('menu', 'open', 'app:btop.desktop')
        self.assertEqual(self.spawned, [['qalculate-gtk'], ['kitty', '-e', 'btop']])
        self.assertEqual(self.titles('')[:2], [('RECENTES', 'btop'), ('RECENTES', 'Minha calculadora')])
        uso = json.loads((self.home/'.local/share/lw/menus/uso.json').read_text())
        self.assertEqual(uso['app:calc.desktop']['count'], 1)

    def test_uwsm_launches_the_desktop_id_when_it_exists(self):
        self.fake('uwsm', {'*': (0, '')})
        self.data('menu', 'open', 'app:editor.desktop')
        self.assertEqual(self.spawned, [['uwsm', 'app', '--', 'editor.desktop']])

    def test_the_prefixes_change_what_is_searched(self):
        found = self.data('menu', 'search', '>doc')
        self.assertEqual(found['mode'], 'COMANDO')
        self.assertIn(('COMANDOS DO LW', 'lw doctor'), [(i['group'], i['title']) for i in found['items']])
        sums = self.data('menu', 'search', '=2^10+1,5*2')
        self.assertEqual((sums['mode'], sums['items'][0]['preview']['big'], sums['items'][0]['id']), ('CONTA', '1027', 'calc:2^10+1,5*2'))
        bad = self.data('menu', 'search', "=__import__('os').system('x')")['items'][0]
        self.assertEqual((bad['id'], bad['preview']['line']), ('', 'não sei fazer essa conta'))
        self.assertEqual(self.data('menu', 'search', '=1/0')['items'][0]['preview']['line'], 'divisão por zero')
        self.assertEqual(self.data('menu', 'search', '=9**9**9')['items'][0]['preview']['line'], 'número grande demais')
        web = self.data('menu', 'search', '!gatos pretos')
        self.assertEqual((web['mode'], web['items'][0]['id']), ('WEB', 'web:gatos pretos'))
        self.assertIn('https://duckduckgo.com/?q=gatos%20pretos', web['items'][0]['preview']['cmd'])
        files = self.data('menu', 'search', '/notas')
        # Sem fd: a varredura pula as pastas ocultas.
        self.assertEqual([i['id'] for i in files['items']], ['file:' + str(self.home/'docs/notas.md')])
        self.assertEqual(files['items'][0]['sub'], '~/docs')
        self.assertEqual(self.titles('zzzz'), [('NADA ENCONTRADO', 'buscar "zzzz" na web')])

    def test_opening_files_sums_and_the_web(self):
        path = str(self.home/'docs/notas.md')
        self.data('menu', 'open', 'file:' + path)
        self.data('menu', 'open', 'file:' + path, '--how', 'editor')
        self.data('menu', 'open', 'file:' + path, '--how', 'folder')
        self.data('menu', 'open', 'web:a b')
        self.assertEqual(self.spawned, [['xdg-open', path], ['kitty', '-e', 'nvim', path], ['xdg-open', str(self.home/'docs')],
                                        ['xdg-open', 'https://duckduckgo.com/?q=a%20b']])
        code, result = self.call('menu', 'open', 'calc:2*3')
        self.assertEqual((code, result['error']['code']), (1, 'not_found'))
        self.fake('wl-copy', {'*': (0, '')})
        self.assertEqual(self.data('menu', 'open', 'calc:2*3'), {'copied': '6'})
        self.assertEqual(self.ran(), ['wl-copy -- 6'])
        code, result = self.call('menu', 'open', 'file:' + str(self.home/'sumiu.txt'))
        self.assertEqual((code, result['error']['message']), (1, 'não existe mais: ~/sumiu.txt'))

    def quick_fakes(self):
        self.fake('nmcli', {'-t -f WIFI radio': (0, 'disabled\n'), '-t -f TYPE,STATE,CONNECTION device': (0, 'ethernet:connected:Cabo casa\nwifi:unavailable:\n'),
                            '*': (0, '')})
        self.fake('bluetoothctl', {'show': (0, 'Controller AA\n\tPowered: yes\n'), 'devices Connected': (0, 'Device AC:80 Fone WH\n'), '*': (0, '')})
        self.fake('wpctl', {'get-volume @DEFAULT_AUDIO_SOURCE@': (0, 'Volume: 0.80 [MUTED]\n'), 'get-volume @DEFAULT_AUDIO_SINK@': (0, 'Volume: 0.55\n'),
                            '*': (0, '')})
        self.fake('brightnessctl', {'-m': (1, 'no backlight')})
        self.fake('pactl', {'-f json list sinks': (0, json.dumps([{'name': 'caixa', 'description': 'Caixa de som'}, {'name': 'fone', 'description': 'Fone'}])),
                            'get-default-sink': (0, 'fone\n'), '*': (0, '')})
        self.fake('playerctl', {'-p cliamp metadata*': (0, 'Playing\tEstrela\tBanda\t30000000\t120000000\n'), '*': (0, '')})
        self.fake('hyprctl', {'-j getoption animations:enabled': (0, '{"option": "animations:enabled", "int": 1}'), '*': (0, '')})

    def test_the_panel_reads_each_program(self):
        self.quick_fakes()
        (self.home/'bat/BAT0').mkdir(parents=True)
        (self.home/'bat/BAT0/capacity').write_text('80\n')
        (self.home/'bat/BAT0/status').write_text('Charging\n')
        with patch('menus.POWER', self.home/'bat'), patch('menus.procs', return_value=[]):
            info = self.data('menu', 'quick')
        toggles = {t['id']: (t['ready'], t['on'], t['text']) for t in info['toggles']}
        self.assertEqual(toggles, {'wifi': (True, False, 'off · cabo ligado'), 'bluetooth': (True, True, 'Fone WH'),
                                   'dnd': (True, False, 'off'), 'night': (False, False, 'desligada'),
                                   'mic': (True, False, 'mudo'), 'game': (True, False, 'off')})
        self.assertEqual(info['volume'], {'ready': True, 'value': 55, 'muted': False})
        self.assertEqual(info['brightness'], {'ready': False, 'value': 0})
        self.assertEqual([(s['name'], s['default']) for s in info['sinks']], [('caixa', False), ('fone', True)])
        self.assertEqual(info['player'], {'ready': True, 'playing': True, 'title': 'Estrela', 'artist': 'Banda', 'progress': 25})
        self.assertEqual((info['battery'], info['network']), ('bateria 80% · carregando', 'rede: cabo · Cabo casa'))

    def test_the_panel_changes_go_to_the_right_program(self):
        self.quick_fakes()
        for key, value in (('wifi', 'on'), ('bluetooth', 'off'), ('mic', 'on'), ('volume', '120'), ('sink', 'caixa')):
            self.data('menu', 'set', key, value)
        self.assertEqual([c for c in self.ran() if 'get' not in c and 'list' not in c],
                         ['nmcli radio wifi on', 'bluetoothctl power off', 'wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0',
                          'wpctl set-volume @DEFAULT_AUDIO_SINK@ 100%', 'pactl set-default-sink caixa'])
        code, result = self.call('menu', 'set', 'sink', 'outra')
        self.assertEqual((code, result['error']['message']), (1, 'saída de áudio desconhecida: outra'))
        code, result = self.call('menu', 'set', 'wifi', 'talvez')
        self.assertEqual((code, result['error']['code']), (1, 'invalid'))
        self.data('menu', 'media', 'next')
        self.assertEqual(self.ran()[-1], 'playerctl -p cliamp next')

    def test_game_mode_turns_animations_off_and_gives_them_back(self):
        self.quick_fakes()
        self.data('menu', 'set', 'game', 'on')
        self.assertEqual(self.ran()[-1], 'hyprctl keyword animations:enabled 0')
        self.assertTrue(self.data('menu', 'notif', 'list')['dnd'])
        self.assertFalse(self.data('menu', 'notif', 'add', '--app', 'x', '--summary', 'segura')['show'])
        self.data('menu', 'set', 'game', 'off')
        self.assertEqual(self.ran()[-1], 'hyprctl keyword animations:enabled 1')
        self.assertFalse(self.data('menu', 'notif', 'list')['dnd'])

    def test_reboot_and_poweroff_need_yes(self):
        self.fake('systemctl', {'*': (0, '')})
        code, result = self.call('menu', 'power', 'reboot')
        self.assertEqual((code, result['error']['message'], self.ran()), (1, 'reboot precisa de --yes', []))
        self.data('menu', 'power', 'poweroff', '--yes')
        self.data('menu', 'power', 'suspend')
        self.fake('noctalia', {'*': (0, '')})
        self.data('menu', 'power', 'lock')
        self.assertEqual(self.ran(), ['systemctl poweroff', 'systemctl suspend', 'noctalia msg session lock'])

    def test_do_not_disturb_holds_toasts_but_not_critical_ones(self):
        self.assertTrue(self.data('menu', 'notif', 'add', '--app', 'cliamp', '--summary', 'Tocando')['show'])
        self.data('menu', 'set', 'dnd', 'on')
        self.assertFalse(self.data('menu', 'notif', 'add', '--app', 'cliamp', '--summary', 'Outra')['show'])
        self.assertTrue(self.data('menu', 'notif', 'add', '--app', 'lw doctor', '--summary', 'Bateria', '--urgency', '2')['show'])
        self.data('menu', 'notif', 'add', '--app', 'JOGOS', '--summary', 'Baixou')
        found = self.data('menu', 'notif', 'list')
        # history = 3: a mais velha saiu.
        self.assertEqual((found['dnd'], found['total']), (True, 3))
        self.assertEqual([(g['app'], [i['summary'] for i in g['items']]) for g in found['groups']],
                         [('JOGOS', ['Baixou']), ('lw doctor', ['Bateria']), ('cliamp', ['Outra'])])
        self.assertEqual(self.data('menu', 'notif', 'clear', '--app', 'cliamp'), {'removed': 1, 'left': 2})
        self.assertEqual(self.data('menu', 'notif', 'clear'), {'removed': 2, 'left': 0})

    def test_status_only_reads_noctalia_and_the_shortcuts(self):
        hypr = self.home/'.config/hypr/config'
        hypr.mkdir(parents=True)
        binds = ('local noctCall = "noctalia msg "\n'
                 'hl.bind(mainMod .. " + Space",      hl.dsp.exec_cmd(noctCall .. "panel-toggle launcher"))\n'
                 'hl.bind(mainMod .. " + CONTROL + Space",    hl.dsp.exec_cmd(noctCall .. "panel-toggle session"))\n'
                 'hl.bind(mainMod .. " + ALT + Space", hl.dsp.window.float({ action = "toggle" }))\n'
                 'hl.bind(mainMod .. " + CONTROL + Right", hl.dsp.focus({ workspace = "m+1" }))\n'
                 'hl.bind(mainMod .. " + S", hl.dsp.workspace.toggle_special())\n'
                 'hl.bind("SUPER + BackSpace", hl.dsp.exec_cmd("lw gui"))\n'
                 '-- hl.bind("SUPER + Space", hl.dsp.exec_cmd("lw menu launcher"))\n')
        (hypr/'binds.lua').write_text(binds)
        (self.home/'.config/noctalia').mkdir()
        (self.home/'.config/noctalia/config.toml').write_text('[notification]\nenable_daemon = true\n')
        self.fake('busctl', {'--user status org.freedesktop.Notifications': (0, 'PID=1042\nPPID=1\nComm=noctalia\n')})
        info = self.data('menu', 'status')
        self.assertEqual((info['running'], info['owner'], info['ours']), (False, {'pid': 1042, 'program': 'noctalia'}, False))
        self.assertEqual([(b['keys'], b['file'], b['line'], b['ours']) for b in info['binds']],
                         [('SUPER+Espaço', '~/.config/hypr/config/binds.lua', 2, False),
                          ('SUPER+CTRL+Espaço', '~/.config/hypr/config/binds.lua', 3, False)])
        self.assertEqual([(s['id'], s['done']) for s in info['switch']],
                         [('noctalia', False), ('launcher', False), ('panel', False), ('autostart', False)])
        self.assertEqual(self.ran(), ['busctl --user status org.freedesktop.Notifications'])
        self.assertEqual((hypr/'binds.lua').read_text(), binds)
        # Feita a troca, a lista fica toda marcada.
        (hypr/'binds.lua').write_text('hl.bind("SUPER + Space", hl.dsp.exec_cmd("lw menu launcher"))\n'
                                      'hl.bind("SUPER + CONTROL + Space", hl.dsp.exec_cmd("lw menu panel"))\n'
                                      'hl.exec_cmd("lw menu run")\n')
        (self.home/'.config/noctalia/config.toml').write_text('[notification]\nenable_daemon = false\n')
        self.fake('busctl', {'*': (1, 'Unit name org.freedesktop.Notifications not found')})
        self.assertEqual([s['done'] for s in self.data('menu', 'status')['switch']], [True, True, True, True])

    def test_run_never_makes_a_second_notification_server(self):
        self.fake('qs', {'list --all': (0, '')})
        self.fake('busctl', {'--user status org.freedesktop.Notifications': (0, 'PID=1042\nComm=noctalia\n')})
        with patch('menus.daemon') as popen:
            code, result = self.call('menu', 'run')
        self.assertEqual((code, result['data']), (0, {'started': True, 'running': True, 'notifications': False}))
        self.assertIn('noctalia já é o servidor de notificações', result['warnings'][0])
        argv, env = popen.call_args.args
        self.assertEqual((argv[:3], env['LW_MENUS_NOTIFY'], env['LW_MENUS_TOAST']), (['qs', '-n', '-d'], '0', '5'))
        self.fake('busctl', {'*': (1, 'not found')})
        with patch('menus.daemon') as popen:
            code, result = self.call('menu', 'run')
        self.assertEqual((result['data']['notifications'], result['warnings'], popen.call_args.args[1]['LW_MENUS_NOTIFY']), (True, [], '1'))

    def test_a_part_turned_off_does_not_open(self):
        with open(self.home/'.config/lw/config.toml', 'a') as conf:
            conf.write('launcher = false\n')
        code, result = self.call('menu', 'launcher')
        self.assertEqual((code, result['error']['message']), (1, 'launcher desligado em [menus] no config.toml'))

    # ---- lw menu funcoes (SEM NOCTALIA) ----
    def funcs(self, procs=None, lines=(), env=None, nvidia=True, noctalia=None, bus=None, service=(3, 'inactive'), binds='', files=None, profile=True):
        """Monta uma sessão de mentira (processos, D-Bus, serviços, .lua, arquivos) e lê lw menu funcoes."""
        root = self.home/'repo'
        for rel, text in {'gui/Music.qml': 'execDetached(["wpctl"])', 'gui/Theme.qml': 'state/rice-minimal/current',
                          'scripts/session.py': 'waybar', **(files or {})}.items():
            (root/rel).parent.mkdir(parents=True, exist_ok=True)
            (root/rel).write_text(text)
        (self.home/'sys/nvidia').mkdir(parents=True, exist_ok=True) if nvidia else None
        (self.home/'profile.sh').write_text('export GBM_BACKEND=nvidia-drm\n' if profile else '')
        (self.home/'.config/hypr').mkdir(parents=True, exist_ok=True)
        (self.home/'.config/hypr/binds.lua').write_text(binds)
        self.fake('busctl', {f'--user status {name}': (0, f'PID={pid}\nComm={comm}\n') for name, (pid, comm) in (bus or {}).items()}
                  | {'*': (1, 'Unit name not found')})
        self.fake('systemctl', {'--user is-active hyprpolkitagent': service})
        self.fake('qs', {'list --all': (0, f'Process ID: 4242\n  Config path: {self.menus.SHELL}\n')})
        if noctalia is not None:
            self.fake('noctalia', {f'msg config-get {k}': (0, v) for k, v in noctalia.items()} | {'*': (1, 'unknown')})
        table = procs or {}
        with patch('menus.procs', side_effect=lambda name: table.get(name, [])), patch('menus.cmdlines', return_value=list(lines)), \
             patch('menus.environ_of', return_value=env or {}), patch('menus.ROOT', root), \
             patch('menus.SYS_MODULE', self.home/'sys'), patch('menus.PROFILE_D', self.home/'profile.sh'), \
             patch('menus.BACKLIGHT', self.home/'backlight'), patch('menus.POLKIT_UNIT', self.home/'polkit.service'):
            info = self.data('menu', 'funcoes')
        return info, {i['id']: i for i in info['items']}

    NOCTALIA_TODAY = {'shell': 'polkit_agent = true\nclipboard_enabled = true\n',
                      'notification': 'enable_daemon = true\n',
                      'lockscreen': 'enabled = true\nlock_before_suspend = true\n',
                      'idle': '[behavior.lock]\nenabled = false\ntimeout = 600.0\n',
                      'osd': 'enabled = true\n', 'wallpaper': 'enabled = true\n',
                      'nightlight': 'enabled = false\n', 'audio': 'enable_power_sounds = true\n'}
    NOCTALIA_BINDS = ('local noctCall = "noctalia msg "\n'
                      'hl.bind("ALT + Tab", hl.dsp.window.cycle_next())\n'
                      'hl.bind(mainMod .. " + Tab", hl.dsp.exec_cmd(noctCall .. "window-switcher"))\n'
                      'hl.bind(mainMod .. " + Minus", hl.dsp.exec_cmd("noctalia msg volume-down"))\n'
                      'hl.bind(mainMod .. " + L", hl.dsp.exec_cmd(noctCall .. "session lock"))\n'
                      'hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd(noctCall .. "volume-up"))\n'
                      'hl.bind(mainMod .. " + Space", hl.dsp.exec_cmd(noctCall .. "panel-toggle launcher"))\n'
                      'hl.bind(mainMod .. " + period", hl.dsp.exec_cmd(noctCall .. "panel-toggle launcher /emo"))\n'
                      'hl.bind(mainMod .. " + Z", hl.dsp.exec_cmd(noctCall .. "settings-toggle"))\n'
                      'hl.bind("Print", hl.dsp.exec_cmd(noctCall .. "screenshot-region"))\n')

    def test_funcoes_today_the_noctalia_does_almost_everything(self):
        noctalia_bus = (1033, 'noctalia')
        binds = self.NOCTALIA_BINDS
        info, rows = self.funcs(procs={'noctalia': [1033], 'blueman-applet': [1155], 'waybar': [900], 'Hyprland': [800]},
                                env={'GBM_BACKEND': 'nvidia-drm'}, noctalia=self.NOCTALIA_TODAY, binds=binds,
                                bus={'org.freedesktop.Notifications': noctalia_bus, 'org.freedesktop.ScreenSaver': noctalia_bus,
                                     'org.kde.StatusNotifierWatcher': noctalia_bus},
                                files={'gui/Music.qml': '["noctalia", "msg", "volume-up"]', 'scripts/session.py': "'bar-show'",
                                       'gui/Theme.qml': '/.config/noctalia/palettes/RiceMinimal.json'})
        self.assertEqual(info['noctalia'], {'running': True, 'pid': 1033, 'installed': True})
        self.assertEqual(len(info['items']), 29)
        self.assertEqual(rows['polkit'], {'id': 'polkit', 'f': 'F1', 'funcao': 'Senha de administrador (polkit)', 'antes': 'Noctalia',
                                          'substituto': 'hyprpolkitagent', 'estado': 'noctalia', 'opcional': False,
                                          'detalhe': 'hyprpolkitagent não instalado; o Noctalia ainda faz', 'sessao': 'S3',
                                          'passo': 'sudo pacman -S --needed hyprpolkitagent'})
        # Tecla sem atalho nenhum: nem o Noctalia faz (ele só age pelo atalho); sem backlight, brilho fica desligado.
        self.assertEqual({k: r['estado'] for k, r in rows.items() if r['estado'] != 'noctalia'},
                         {'idle': 'desligado', 'luz-noturna': 'desligado', 'brilho': 'desligado', 'midia': 'faltando',
                          'central': 'faltando', 'sessao': 'faltando', 'clipboard': 'faltando'})
        self.assertEqual(rows['midia']['detalhe'], 'XF86AudioPlay, XF86AudioPause, XF86AudioNext, XF86AudioPrev sem atalho; o Noctalia não faz')
        self.assertEqual((rows['idle']['estado'], rows['idle']['passo']), ('desligado', ''))
        self.assertIn('XF86AudioRaiseVolume, SUPER + Minus', rows['volume']['detalhe'])
        self.assertIn('VOL do MÚSICA', rows['volume']['detalhe'])
        self.assertEqual(rows['nvidia']['detalhe'], 'ainda vem do cachyos-hypr-noctalia')
        self.assertEqual((rows['greeter']['opcional'], rows['emoji']['opcional']), (True, True))
        # As 4 opcionais não contam; idle, luz noturna e brilho (desligados) estão prontos.
        self.assertEqual((info['pode_sair'], info['pendentes'], info['prontas'], info['total']), (False, 22, 3, 25))
        # Só leitura: nada além de config-get, busctl status, systemctl is-active e qs list; o .lua ficou igual.
        self.assertTrue(all(c.startswith(('noctalia msg config-get ', 'busctl --user status ', 'systemctl --user is-active ', 'qs list'))
                            for c in self.ran()), self.ran())
        self.assertEqual((self.home/'.config/hypr/binds.lua').read_text(), binds)

    def test_funcoes_without_noctalia_and_without_substitutes_is_missing(self):
        info, rows = self.funcs(procs={'Hyprland': [800]}, env={}, binds=self.NOCTALIA_BINDS, profile=False)
        self.assertEqual(info['noctalia'], {'running': False, 'pid': 0, 'installed': False})
        for ident in ('polkit', 'bloqueio', 'bloqueio-logind', 'bloqueio-suspender', 'notificacoes', 'wallpaper', 'volume', 'nvidia'):
            self.assertEqual(rows[ident]['estado'], 'faltando', ident)
        self.assertEqual(rows['bloqueio']['detalhe'], 'hyprlock não instalado; o Noctalia não faz')
        self.assertEqual(rows['nvidia']['detalhe'], 'o Hyprland não tem GBM_BACKEND; nem o cachyos-hypr-noctalia')
        # Sem idle ligado, nada a inibir; as opcionais viram "desligado" e não travam nada.
        for ident in ('idle', 'inibir-idle', 'luz-noturna', 'greeter', 'emoji', 'configuracoes', 'sons'):
            self.assertEqual(rows[ident]['estado'], 'desligado', ident)
        self.assertFalse(info['pode_sair'])
        self.assertEqual(self.ran().count('noctalia msg config-get shell'), 0)

    def test_funcoes_with_every_substitute_in_place_is_active(self):
        (self.home/'.config/hypr').mkdir(parents=True)
        (self.home/'.config/hypr/hyprlock.conf').write_text('general {\n}\n')
        (self.home/'.config/hypr/hypridle.conf').write_text('general {\n  lock_cmd = pidof hyprlock || hyprlock\n'
                                                            '  before_sleep_cmd = loginctl lock-session\n  # sem listeners\n}\n')
        (self.home/'.config/uwsm').mkdir(parents=True)
        (self.home/'.config/uwsm/env').write_text('# export GBM_BACKEND=velho\nexport GBM_BACKEND=nvidia-drm\n')
        (self.home/'.config/waypaper').mkdir(parents=True)
        (self.home/'.config/waypaper/config.ini').write_text('[Settings]\nwallpaper = ~/Imagens/mar.png\n')
        self.fake('hyprlock', {'*': (0, '')})
        self.fake('nmtui', {'*': (0, '')})
        self.fake('hyprctl', {'hyprpaper listactive': (0, 'HDMI-A-1 = /home/x/Imagens/mar.png\n')})
        binds = ''.join(f'hl.bind("{k}", hl.dsp.exec_cmd("{c}"))\n' for k, c in (
            ('SUPER + L', 'loginctl lock-session'), ('XF86AudioRaiseVolume', 'wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+'),
            ('XF86AudioLowerVolume', 'wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-'), ('XF86AudioMute', 'wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle'),
            ('XF86AudioMicMute', 'wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle'), ('SUPER + Minus', 'wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-'),
            ('SUPER + equal', 'wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+'), ('XF86AudioPlay', 'playerctl play-pause'),
            ('XF86AudioPause', 'playerctl play-pause'), ('XF86AudioNext', 'playerctl next'), ('XF86AudioPrev', 'playerctl previous'),
            ('SUPER + Space', 'lw menu launcher'), ('SUPER + X', 'lw menu panel'), ('SUPER + A', 'lw menu center'),
            ('SUPER + CONTROL + Space', 'lw menu panel'), ('SUPER + V', 'cliphist list | lw menu launcher'),
            ('Print', 'grim -g \\"$(slurp)\\" - | swash --stdin'), ('SUPER + Print', 'grim - | swash --stdin')))
        binds += 'hl.bind("SUPER + Tab", hl.dsp.window.cycle_next())\n'
        info, rows = self.funcs(procs={'hypridle': [70], 'hyprpaper': [71], 'blueman-applet': [72], 'waybar': [73], 'Hyprland': [800]},
                                lines=['wl-paste --watch cliphist store'], env={'GBM_BACKEND': 'nvidia-drm'}, service=(0, 'active'),
                                bus={'org.freedesktop.Notifications': (4242, 'qs'), 'org.freedesktop.ScreenSaver': (70, 'hypridle'),
                                     'org.kde.StatusNotifierWatcher': (73, 'waybar')}, binds=binds)
        active = {k for k, r in rows.items() if r['estado'] == 'ativo'}
        self.assertEqual(set(rows) - active, {'osd', 'brilho', 'idle', 'luz-noturna', 'greeter', 'emoji', 'configuracoes', 'sons'})
        self.assertEqual(rows['nvidia']['detalhe'], 'GBM_BACKEND vem de ~/.config/uwsm/env')
        self.assertEqual((rows['notificacoes']['detalhe'], rows['wallpaper']['passo']), ('os menus são o servidor de notificações', ''))
        self.assertEqual(rows['brilho'], rows['brilho'] | {'estado': 'desligado', 'detalhe': 'sem backlight (monitor externo); só com ddcutil'})
        # O OSD dos MENUS ainda não existe (sessão S5): é a única linha que ainda prende o Noctalia.
        self.assertEqual((rows['osd']['estado'], info['pendentes'], info['pode_sair']), ('faltando', 1, False))

    def test_funcoes_nvidia_follows_the_block_the_installer_writes(self):
        spec = importlib.util.spec_from_file_location('lw_install_nvidia', ROOT/'scripts/install.py')
        install = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(install)
        _, rows = self.funcs(procs={'Hyprland': [800]}, env={'GBM_BACKEND': 'nvidia-drm'})
        self.assertEqual((rows['nvidia']['estado'], rows['nvidia']['passo']),
                         ('noctalia', 'python3 scripts/install.py --apply e entre de novo na sessão'))
        (self.home/'.config/uwsm').mkdir(parents=True)
        (self.home/'.config/uwsm/env').write_text('export TERM=xterm-kitty\n\n'+install.NVIDIA_ENV)
        _, rows = self.funcs(procs={'Hyprland': [800]}, env={'GBM_BACKEND': 'nvidia-drm', 'EGL_PLATFORM': 'wayland'})
        self.assertEqual((rows['nvidia']['estado'], rows['nvidia']['detalhe'], rows['nvidia']['passo']),
                         ('ativo', 'GBM_BACKEND vem de ~/.config/uwsm/env', ''))
        # Sem o pacote (S8): continua ativo, porque vem do arquivo do usuário.
        _, rows = self.funcs(procs={'Hyprland': [800]}, env={'GBM_BACKEND': 'nvidia-drm'}, profile=False)
        self.assertEqual(rows['nvidia']['estado'], 'ativo')
        _, rows = self.funcs(procs={'Hyprland': [800]}, env={}, profile=False)
        self.assertEqual((rows['nvidia']['estado'], rows['nvidia']['passo']), ('erro', 'entre de novo na sessão'))

    def test_funcoes_flags_a_substitute_that_is_there_but_broken(self):
        (self.home/'.config/hypr').mkdir(parents=True)
        (self.home/'.config/hypr/hypridle.conf').write_text('general {\n  lock_cmd = hyprlock\n}\n')
        (self.home/'.config/uwsm').mkdir(parents=True)
        (self.home/'.config/uwsm/env').write_text('export GBM_BACKEND=nvidia-drm\n')
        self.fake('hyprctl', {'hyprpaper listactive': (1, "can't send")})
        binds = self.NOCTALIA_BINDS + 'hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+"))\n'
        _, rows = self.funcs(procs={'noctalia': [1033], 'hypridle': [70], 'hyprpaper': [71], 'Hyprland': [800]}, env={},
                             noctalia=self.NOCTALIA_TODAY, service=(0, 'active'), binds=binds,
                             bus={'org.freedesktop.Notifications': (555, 'dunst')})
        expected = {'polkit': 'dois agentes de polkit: hyprpolkitagent e o Noctalia (polkit_agent = true)',
                    'notificacoes': 'dunst tem o nome org.freedesktop.Notifications',
                    'bloqueio-logind': 'lock_cmd chama o hyprlock, que não está instalado',
                    'volume': 'XF86AudioRaiseVolume chama o Noctalia e wpctl ao mesmo tempo',
                    'wallpaper': 'hyprpaper no ar sem responder ao listactive',
                    'nvidia': 'GBM_BACKEND em ~/.config/uwsm/env, mas o Hyprland rodando não tem (entre de novo na sessão)'}
        self.assertEqual({k: rows[k]['detalhe'] for k in expected if rows[k]['estado'] == 'erro'}, expected)
        _, rows = self.funcs(service=(3, 'failed'))
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['detalhe']),
                         ('erro', 'hyprpolkitagent falhou (systemctl --user status hyprpolkitagent)'))

    def test_funcoes_polkit_goes_from_noctalia_to_hyprpolkitagent(self):
        """S3: cada passo do polkit, na ordem que o polkit aceita (um agente por sessão)."""
        (self.home/'polkit.service').write_text('[Service]\n')
        noct_off = 'noctalia msg config-set shell.polkit_agent false'
        today = dict(self.NOCTALIA_TODAY)
        procs = {'noctalia': [1033], 'Hyprland': [800]}
        # Instalado, serviço parado, Noctalia ainda agente: primeiro solta o do Noctalia, depois liga o serviço.
        _, rows = self.funcs(procs=procs, noctalia=today)
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['detalhe'], rows['polkit']['passo']),
                         ('noctalia', 'hyprpolkitagent inactive; o Noctalia ainda faz',
                          f'{noct_off} && systemctl --user enable --now hyprpolkitagent'))
        # Os dois ligados: erro, e o passo solta o do Noctalia e reinicia o serviço (o registro dele falhou).
        _, rows = self.funcs(procs=procs, noctalia=today, service=(0, 'active'))
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['passo']),
                         ('erro', f'{noct_off} && systemctl --user restart hyprpolkitagent'))
        # Noctalia sem agente e serviço parado: ninguém pede a senha.
        today['shell'] = 'polkit_agent = false\n'
        _, rows = self.funcs(procs=procs, noctalia=today)
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['detalhe'], rows['polkit']['passo']),
                         ('faltando', 'hyprpolkitagent inactive; o Noctalia não faz', 'systemctl --user enable --now hyprpolkitagent'))
        # Pronto da S3: o serviço no ar e o Noctalia com polkit_agent = false.
        _, rows = self.funcs(procs=procs, noctalia=today, service=(0, 'active'))
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['detalhe'], rows['polkit']['passo']),
                         ('ativo', 'hyprpolkitagent faz', ''))
        # Serviço que caiu: o passo manda ler o journal antes de reiniciar.
        _, rows = self.funcs(procs=procs, noctalia=today, service=(3, 'failed'))
        self.assertEqual((rows['polkit']['estado'], rows['polkit']['passo']),
                         ('erro', 'journalctl --user -u hyprpolkitagent -n 20, depois systemctl --user restart hyprpolkitagent'))
        self.assertFalse([c for c in self.ran() if 'config-set' in c or 'enable' in c or 'restart' in c])

    def test_the_module_off_refuses_its_commands(self):
        (self.home/'.config/lw/config.toml').write_text('')
        code, result = self.call('menu', 'status')
        self.assertEqual((code, result['error']['message']), (1, 'módulo MENUS desligado · lw modules enable menus'))

if __name__ == '__main__':
    unittest.main()
