# Testes do emulators.py: edição de INI/cfg/JSON sem estragar o resto, backups, controle
# como player 1, detecção de controles, índices SDL do teste ao vivo e controllers.txt.
import io
import json
import os
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extras'))
import emulators  # noqa: E402

GAMESIR = '''I: Bus=0003 Vendor=3537 Product=1041 Version=0111
N: Name="GameSir Nova Lite"
P: Phys=usb-0000:00:14.0-2/input0
H: Handlers=event21 js0
B: EV=1b

I: Bus=0011 Vendor=0001 Product=0001 Version=ab41
N: Name="AT Translated Set 2 keyboard"
H: Handlers=sysrq kbd event3 leds
B: EV=120013
'''


class Emulators(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)/'home'
        self.root = Path(self.tmp.name)/'root'
        self.home.mkdir()
        self.root.mkdir()
        for p in (patch.dict(os.environ, {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home/'.config'),
                                          'XDG_DATA_HOME': str(self.home/'.local/share'),
                                          'XDG_STATE_HOME': str(self.home/'.local/state')}),
                  patch.object(emulators, 'ROOT', self.root),
                  patch.object(emulators.shutil, 'which', lambda name: '/usr/bin/' + name)):
            p.start()
            self.addCleanup(p.stop)

    def file(self, rel, text):
        path = self.home/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def by_id(self):
        return {e['id']: e for e in emulators.listing()['emulators']}

    def test_ini_set_changes_only_the_key(self):
        text = '[UI]\nStartFullscreen = true\n\n[Pad1]\nType = DualShock2\n'
        self.assertEqual(emulators.ini_set(text, 'UI', 'StartFullscreen', 'false'), '[UI]\nStartFullscreen = false\n\n[Pad1]\nType = DualShock2\n')
        self.assertEqual(emulators.ini_set(text, 'UI', 'HideMouseCursor', 'true'),
                         '[UI]\nStartFullscreen = true\nHideMouseCursor = true\n\n[Pad1]\nType = DualShock2\n')
        self.assertTrue(emulators.ini_set(text, 'EmuCore/GS', 'upscale_multiplier', '3').endswith('\n[EmuCore/GS]\nupscale_multiplier = 3\n'))
        cfg = 'video_fullscreen = "true"\nmenu_driver = "xmb"\n'
        self.assertEqual(emulators.ini_set(cfg, None, 'video_vsync', 'false', quote=True), cfg + 'video_vsync = "false"\n')
        self.assertEqual(emulators.ini_get(cfg, None, 'video_fullscreen'), 'true')

    def test_set_writes_each_emulator_format_with_a_backup(self):
        pcsx2 = self.file('.config/PCSX2/inis/PCSX2.ini', '[UI]\nStartFullscreen = true\n')
        self.file('.config/dolphin-emu/Dolphin.ini', '[Display]\nFullscreen = True\n')
        retro = self.file('.config/retroarch/retroarch.cfg', 'video_fullscreen = "true"\n')
        ryu = self.file('.config/Ryujinx/Config.json', json.dumps({'version': 72, 'res_scale': 1, 'vsync_mode': 0, 'start_fullscreen': True}))
        e = self.by_id()
        self.assertEqual({s['key']: s['value'] for s in e['retroarch']['settings']}, {'fullscreen': True, 'vsync': True, 'fps': False})
        self.assertEqual(e['shadps4']['settings'], [])
        r = emulators.set_value('pcsx2', 'res', '3')
        self.assertIn('[EmuCore/GS]\nupscale_multiplier = 3', pcsx2.read_text())
        self.assertEqual(Path(r['backup']).read_text(), '[UI]\nStartFullscreen = true\n')
        emulators.set_value('pcsx2', 'vsync', 'true')
        self.assertIn('VsyncEnable = true', pcsx2.read_text())
        emulators.set_value('dolphin', 'res', '2')
        self.assertEqual((self.home/'.config/dolphin-emu/GFX.ini').read_text(), '[Settings]\nInternalResolution = 2\n')
        emulators.set_value('retroarch', 'vsync', 'false')
        self.assertIn('video_vsync = "false"', retro.read_text())
        emulators.set_value('ryujinx', 'vsync', 'false')
        emulators.set_value('ryujinx', 'res', '2')
        doc = json.loads(ryu.read_text())
        self.assertEqual((doc['vsync_mode'], doc['enable_vsync'], doc['res_scale'], doc['version']), (1, False, 2, 72))
        with self.assertRaises(ValueError):
            emulators.set_value('pcsx2', 'res', '7')
        with self.assertRaises(ValueError):
            emulators.set_value('retroarch', 'res', '2')
        with self.assertRaisesRegex(ValueError, 'abra o PPSSPP'):
            emulators.set_value('ppsspp', 'fullscreen', 'true')

    def test_apply_pad_pcsx2_and_dolphin(self):
        pcsx2 = self.file('.config/PCSX2/inis/PCSX2.ini', '[UI]\nStartFullscreen = true\n')
        dolphin = self.file('.config/dolphin-emu/Dolphin.ini', '[Display]\nFullscreen = True\n')
        emulators.apply_pad('pcsx2')
        text = pcsx2.read_text()
        self.assertIn('[InputSources]\nSDL = true', text)
        self.assertIn('Cross = SDL-0/FaceSouth', text)
        self.assertIn('StartFullscreen = true', text)
        (self.root/'proc/bus/input').mkdir(parents=True)
        (self.root/'proc/bus/input/devices').write_text(GAMESIR)
        emulators.apply_pad('dolphin')
        pad = (self.home/'.config/dolphin-emu/GCPadNew.ini').read_text()
        self.assertIn('Device = SDL/0/GameSir Nova Lite', pad)
        self.assertIn('Buttons/A = `Button S`', pad)
        self.assertIn('[Core]\nSIDevice0 = 6', dolphin.read_text())
        with self.assertRaises(ValueError):
            emulators.apply_pad('ryujinx')

    def test_pads_guid_mapping_and_battery(self):
        self.assertEqual(emulators.sdl_guid(3, 0x3537, 0x1041, 0x0111), '03000000373500004110000011010000')
        (self.root/'proc/bus/input').mkdir(parents=True)
        (self.root/'proc/bus/input/devices').write_text(GAMESIR)
        battery = self.root/'sys/class/input/event21/device/device/power_supply/hid-x-battery'
        battery.mkdir(parents=True)
        (battery/'capacity').write_text('80\n')
        self.file('.local/share/lw/controllers.txt', '# c\n03000000373500004110000000000000,GameSir Nova Lite,a:b0,platform:Linux,\n')
        pads = emulators.pads()['pads']
        self.assertEqual(len(pads), 1)                                     # the keyboard is not a pad
        self.assertEqual((pads[0]['name'], pads[0]['event'], pads[0]['id'], pads[0]['mapped'], pads[0]['battery']),
                         ('GameSir Nova Lite', 'event21', '3537:1041', True, 80))

    def test_layout_and_watch_give_sdl_indices(self):
        caps = self.root/'sys/class/input/event5/device/capabilities'
        caps.mkdir(parents=True)
        # BTN_SOUTH (0x130), BTN_EAST (0x131) and BTN_TRIGGER_HAPPY1 (0x2c0); ABS_X, ABS_Y, ABS_HAT0X, ABS_HAT0Y.
        key = (1 << 0x130) | (1 << 0x131) | (1 << 0x2c0)
        words = [f'{(key >> (64*i)) & (2**64 - 1):x}' for i in range(12)]
        (caps/'key').write_text(' '.join(reversed(words)) + '\n')
        (caps/'abs').write_text(f'{(1 << 0) | (1 << 1) | (1 << 0x10) | (1 << 0x11):x}\n')
        buttons, axes = emulators.layout('event5')
        self.assertEqual((buttons, axes), ({0x130: 0, 0x131: 1, 0x2c0: 2}, {0: 0, 1: 1}))
        dev = self.root/'dev/input/event5'
        dev.parent.mkdir(parents=True)
        ev = lambda kind, code, value: struct.pack('llHHi', 0, 0, kind, code, value)
        dev.write_bytes(ev(1, 0x131, 1) + ev(3, 0x10, -1) + ev(3, 0, 32767) + ev(0, 0, 0))
        out = io.StringIO()
        emulators.watch('event5', out)
        lines = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual(lines, [{'ready': True, 'buttons': 3, 'axes': 2}, {'t': 'b', 'i': 1, 'v': 1},
                                 {'t': 'h', 'i': 0, 'v': 8}, {'t': 'a', 'i': 0, 'v': 1.0}])
        with self.assertRaises(ValueError):
            emulators.watch('../../etc/passwd')

    # ---- pad-nav: o controle nos menus
    def fake_pad(self, mapping=None, vendor='3537'):
        """Um controle falso (event21): BTN_SOUTH a BTN_START, analógico e direcional; devolve o pad."""
        (self.root/'proc/bus/input').mkdir(parents=True)
        (self.root/'proc/bus/input/devices').write_text(GAMESIR.replace('Vendor=3537', 'Vendor=' + vendor))
        caps = self.root/'sys/class/input/event21/device/capabilities'
        caps.mkdir(parents=True)
        key = sum(1 << c for c in range(0x130, 0x13f))
        (caps/'key').write_text(' '.join(f'{(key >> (64*i)) & (2**64 - 1):x}' for i in reversed(range(12))) + '\n')
        (caps/'abs').write_text(f'{0b11 | (0b11 << 0x10):x}\n')
        (self.root/'dev/input').mkdir(parents=True)
        if mapping:
            self.file('.local/share/lw/controllers.txt', f'03000000{vendor[2:]}{vendor[:2]}00004110000000000000,Pad,{mapping},platform:Linux,\n')
        return emulators.pads()['pads'][0]

    def nav_of(self, pad, *events, at=None):
        """O que o pad-nav diz para estes (tipo, código, valor), sem as repetições. `at`: a hora de cada
        um em ms (sem ela, um a cada 100 ms)."""
        at = at or [100*i for i in range(len(events))]
        dev = self.root/'dev/input/event21'
        dev.write_bytes(b''.join(struct.pack('llHHi', ms//1000, ms%1000*1000, *e) for ms, e in zip(at, events)))
        said = []
        with open(dev, 'rb', buffering=0) as f:
            emulators.nav_read(f, pad, said.append, lambda: True)
        return [(s['k'], s['v']) for s in said if not s.get('r')]

    def test_nav_names_the_buttons_by_the_mapping(self):
        # No mapeamento o "a" é o segundo botão, e o R1 é o oitavo.
        pad = self.fake_pad('a:b1,b:b0,rightshoulder:b7,dpup:h0.1,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,leftx:a0,lefty:a1')
        self.assertTrue(pad['mapped'])
        self.assertEqual(self.nav_of(pad, (1, 0x131, 1), (1, 0x131, 0), (1, 0x130, 1), (1, 0x130, 0), (1, 0x137, 1), (1, 0x137, 0)),
                         [('a', 1), ('a', 0), ('b', 1), ('b', 0), ('r1', 1), ('r1', 0)])
        self.assertEqual(self.nav_of(pad, (3, 0x11, -1), (3, 0x11, 0), (3, 0x10, 1), (3, 0x10, -1), (3, 0x10, 0)),
                         [('up', 1), ('up', 0), ('right', 1), ('right', 0), ('left', 1), ('left', 0)])

    def test_nav_without_a_mapping_uses_the_kernel_codes(self):
        pad = self.fake_pad()
        self.assertEqual(self.nav_of(pad, (1, 0x130, 1), (1, 0x130, 0), (1, 0x133, 1), (1, 0x133, 0), (1, 0x13c, 1)),
                         [('a', 1), ('a', 0), ('x', 1), ('x', 0)])        # o guide não é do menu

    def test_nav_sony_pads_swap_x_and_y(self):
        self.assertEqual(self.nav_of(self.fake_pad(vendor='054c'), (1, 0x134, 1), (1, 0x134, 0)), [('x', 1), ('x', 0)])

    def test_nav_stick_has_slack_and_one_direction_at_a_time(self):
        pad = self.fake_pad()
        full = 32767
        # Inclina para baixo, treme em volta do limite, inclina um pouco para o lado e solta.
        self.assertEqual(self.nav_of(pad, (3, 1, int(full*.3)), (3, 1, int(full*.7)), (3, 1, int(full*.5)), (3, 1, int(full*.7)),
                                     (3, 0, int(full*.65)), (3, 0, 0), (3, 1, 0)), [('down', 1), ('down', 0)])
        # O direcional e o analógico na mesma direção apertam uma vez só.
        self.assertEqual(self.nav_of(pad, (3, 0x11, 1), (3, 1, full), (3, 0x11, 0), (3, 1, 0)), [('down', 1), ('down', 0)])

    def test_nav_releases_what_was_held_when_the_pad_leaves_or_events_are_lost(self):
        pad = self.fake_pad()
        self.assertEqual(self.nav_of(pad, (1, 0x134, 1)), [('y', 1), ('y', 0)])
        self.assertEqual(self.nav_of(pad, (3, 0x11, 1), (0, 3, 0), (1, 0x130, 1), (1, 0x130, 0)),
                         [('down', 1), ('down', 0), ('a', 1), ('a', 0)])

    def test_nav_ignores_a_bouncing_button(self):
        # Gravado do R1 de um GameSir: dois apertos de verdade, com 3 e 2 repiques (ms).
        times = [37991, 38022, 38051, 38074, 38103, 38110, 38231, 38262, 38291, 38314]
        events = [(1, 0x137, 1), (1, 0x137, 0)]*5
        self.assertEqual(self.nav_of(self.fake_pad(), *events, at=times), [('r1', 1), ('r1', 0)]*2)
        # O L1 do mesmo controle, apertado depressa: cada um conta.
        times = [38495, 38582, 38691, 38787, 38875, 38995]
        self.assertEqual(self.nav_of(emulators.pads()['pads'][0], *[(1, 0x136, 1), (1, 0x136, 0)]*3, at=times), [('l1', 1), ('l1', 0)]*3)

    def test_nav_tells_the_release_without_waiting_for_another_event(self):
        pad = self.fake_pad()
        r, w = os.pipe()
        os.write(w, struct.pack('llHHi', 1, 0, 1, 0x134, 1) + struct.pack('llHHi', 1, 100000, 1, 0x134, 0))
        said, end = [], time.monotonic() + 2
        with os.fdopen(r, 'rb', buffering=0) as dev:
            emulators.nav_read(dev, pad, said.append, lambda: len(said) < 2 and time.monotonic() < end)
        os.close(w)
        self.assertEqual(said, [{'k': 'y', 'v': 1}, {'k': 'y', 'v': 0}])
        self.assertLess(time.monotonic(), end)

    def test_nav_tells_the_battery_when_it_changes(self):
        pad = self.fake_pad()
        supply = self.root/'sys/class/input/event21/device/device/power_supply/x-battery'
        self.assertIsNone(emulators.battery_state('event21'))
        supply.mkdir(parents=True)
        def charge(value, status='Discharging'):
            (supply/'capacity').write_text(f'{value}\n')
            (supply/'status').write_text(status + '\n')
        for value, status, low in ((21, 'Discharging', None), (20, 'Discharging', 20), (10, 'Discharging', 10), (5, 'Charging', None)):
            charge(value, status)
            self.assertEqual(emulators.battery_state('event21'), {'battery': value, 'low': low})
        charge(50)
        r, w = os.pipe()
        said, end = [], time.monotonic() + 0.3
        def alive():
            if len(said) == 1: charge(15)
            return time.monotonic() < end
        with os.fdopen(r, 'rb', buffering=0) as dev, patch.object(emulators, 'BATTERY_EVERY', 0.02), patch.object(emulators, 'NAV_WAIT', 0.02):
            emulators.nav_read(dev, pad, said.append, alive)
        os.close(w)
        self.assertEqual(said, [{'battery': 50, 'low': None}, {'battery': 15, 'low': 20}])

    def test_nav_repeats_a_held_direction_but_not_a_button(self):
        pad = self.fake_pad()
        for event, name, repeats in (((3, 0x11, 1), 'down', True), ((1, 0x130, 1), 'a', False)):
            with self.subTest(name=name):
                r, w = os.pipe()
                os.write(w, struct.pack('llHHi', 0, 0, *event))
                said, end = [], time.monotonic() + 0.3
                with os.fdopen(r, 'rb', buffering=0) as dev, patch.object(emulators, 'REPEAT_DELAY', 0.05), \
                     patch.object(emulators, 'REPEAT_RATE', 0.02), patch.object(emulators, 'NAV_WAIT', 0.05):
                    emulators.nav_read(dev, pad, said.append, lambda: time.monotonic() < end)
                os.close(w)
                self.assertEqual((said[0], said[-1]), ({'k': name, 'v': 1}, {'k': name, 'v': 0}))
                self.assertEqual({'k': name, 'v': 1, 'r': True} in said, repeats)

    def test_nav_waits_for_a_pad_and_tells_when_it_leaves(self):
        self.fake_pad()
        devices = self.root/'proc/bus/input/devices'
        on = devices.read_text()
        dev = self.root/'dev/input/event21'
        steps = iter([lambda: dev.write_bytes(struct.pack('llHHi', 0, 0, 1, 0x130, 1)) and devices.write_text(on),
                      lambda: devices.write_text(''), lambda: None])
        devices.write_text('')
        turns = [True]
        def sleep(_):
            step = next(steps, None)
            if step: step()
            else: turns.clear()
        out = io.StringIO()
        with patch.object(emulators.time, 'sleep', sleep):
            emulators.nav(out, lambda: bool(turns))
        self.assertEqual([json.loads(l) for l in out.getvalue().splitlines()],
                         [{'pad': None}, {'pad': 'GameSir Nova Lite'}, {'k': 'a', 'v': 1}, {'k': 'a', 'v': 0}, {'pad': None}])

    def test_nav_complains_once_about_a_pad_that_does_not_open(self):
        self.fake_pad()                 # sem o arquivo em /dev/input
        turns = [1]*6
        out = io.StringIO()
        with patch.object(emulators.time, 'sleep', lambda _: turns.pop()):
            emulators.nav(out, lambda: bool(turns))
        lines = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual([list(l) for l in lines], [['error']])

    def test_pad_save_replaces_the_line_of_that_controller(self):
        path = self.file('.local/share/lw/controllers.txt', '# meu comentário\n03000000373500004110000011010000,Velho,a:b9,platform:Linux,\n')
        r = emulators.pad_save('03000000373500004110000011010000', 'GameSir, Nova', ['a=b0', 'dpup=h0.1', 'lefttrigger=a5', 'leftx=a0'])
        self.assertEqual(path.read_text(), '# meu comentário\n03000000373500004110000011010000,GameSir  Nova,a:b0,dpup:h0.1,lefttrigger:a5,leftx:a0,platform:Linux,\n')
        self.assertIn('Velho', Path(r['backup']).read_text())
        with self.assertRaises(ValueError):
            emulators.pad_save('03000000373500004110000011010000', 'X', ['a=rm -rf'])
        with self.assertRaises(ValueError):
            emulators.pad_save('nope', 'X', ['a=b0'])


if __name__ == '__main__':
    unittest.main()
