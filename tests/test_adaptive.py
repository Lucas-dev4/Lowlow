"""Failure, cache, rollback, file-name safety and contrast tests."""
# Testes do motor de cores (theme.py): paleta, contraste, gerações, publicação e restauração.
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import shutil
import tempfile
import time
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'extras'))
from theme import theme
from wallpapers.wallpaper_tui import filtered

class Adaptive(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.old = theme.STATE
        theme.STATE = self.state
        self.addCleanup(setattr, theme, 'STATE', self.old)
        # O registro do vídeo fica no XDG_RUNTIME_DIR: o real não entra no teste.
        runtime = patch.dict(os.environ, {'XDG_RUNTIME_DIR': self.temp.name})
        runtime.start()
        self.addCleanup(runtime.stop)

    def publish(self, accent):
        colors = dict(theme.FALLBACK, accent=accent)
        return theme.publish({'colors':colors,'generator':'test'})

    def test_failed_generation_keeps_last_and_empty_state_has_emergency(self):
        with patch.object(theme,'generate', side_effect=RuntimeError('generator unavailable')):
            with patch.object(theme,'bar_contrast', return_value={}):
                theme.regenerate(Path('/missing'), force=True, reload=False)
            self.assertEqual(theme.read_palette()['generator'],'static-emergency')
            before = (self.state/'current').resolve()
            theme.regenerate(Path('/missing'), force=True, reload=False)
            self.assertEqual((self.state/'current').resolve(),before)
            self.assertEqual(json.loads((self.state/'status.json').read_text())['result'],'kept-last-palette')

    def test_invalid_palette_does_not_replace_working_generation(self):
        self.publish('#abcdef')
        before = (self.state/'current').resolve()
        with self.assertRaises(ValueError):
            self.publish('#abcd\"; os.execute("bad")')
        self.assertEqual((self.state/'current').resolve(),before)

    def test_restore_previous_and_reload_failure_rollback(self):
        self.publish('#abcabc')
        first = (self.state/'current').resolve()
        self.publish('#bcabca')
        second = (self.state/'current').resolve()
        theme.restore_previous(reload=False)
        self.assertEqual((self.state/'current').resolve(),first)
        self.assertEqual((self.state/'previous').resolve(),second)
        with patch.object(theme,'reload_components',side_effect=RuntimeError('reload failed')):
            with self.assertRaises(RuntimeError):
                theme.restore_previous()
        self.assertEqual((self.state/'current').resolve(),first)

    def test_cached_startup_never_generates_and_duplicate_event_reuses_cache(self):
        image = self.state/'wallpaper with spaces.png'
        image.write_bytes(b'fingerprint only')
        palette = {'colors':theme.FALLBACK.copy(),'generator':'test','fingerprint':theme.fingerprint(image)}
        theme.publish(palette)
        before = (self.state/'current').resolve()
        with patch.object(theme,'generate',side_effect=AssertionError('must not generate')):
            theme.cached()
            self.assertEqual(theme.regenerate(image,reload=False),'cached')
        self.assertEqual((self.state/'current').resolve(),before)

    def test_special_file_names_are_arguments_and_share_waypaper_state(self):
        chosen = Path('/tmp/space \' ; $monitor $(touch DO-NOT-CREATE).png')
        with patch.object(theme,'command') as command, patch.object(theme,'wallpaper_hook',return_value='ok') as hook:
            self.assertEqual(theme.apply_choice(chosen),'ok')
            command.assert_called_once_with(['waypaper','--wallpaper',chosen,'--no-post-command'])
            hook.assert_called_once_with(chosen,wait=False)
        self.assertEqual(filtered([chosen], 'SPACE'),[chosen])

    def run_hook(self, result, sync_error=None, profile='refined'):
        (self.state/'greeter-sync').touch()
        (self.state/'profile').write_text(profile+'\n')
        calls = []
        def command(args, **kwargs):
            calls.append(args)
            if sync_error:
                raise sync_error
        with patch.object(theme,'time') as clock, patch.object(theme,'selected_wallpaper',return_value=Path('/tmp/a.png')), \
             patch.object(theme,'set_wallpaper'), patch.object(theme,'regenerate',return_value=result), \
             patch.object(theme,'reveal'), patch.object(theme,'command',side_effect=command), \
             patch.object(theme,'image_file',side_effect=Path), patch.object(theme,'on_screen',return_value=False):
            clock.time_ns.return_value = 0
            clock.sleep.side_effect = lambda seconds: calls.append('settle') if seconds == theme.GREETER_SETTLE else None
            return theme.wallpaper_hook(), calls

    def test_new_palette_syncs_greeter_and_cached_event_does_not(self):
        sync = ['noctalia','msg','greeter-sync']
        self.assertEqual(self.run_hook('matugen'),('matugen',['settle',sync]))
        self.assertEqual(self.run_hook('cached'),('cached',[]))

    def test_minimal_profile_syncs_without_waiting_for_an_animation(self):
        sync = ['noctalia','msg','greeter-sync']
        self.assertEqual(self.run_hook('matugen',profile='minimal'),('matugen',[sync]))

    def test_apply_choice_does_not_wait_for_waypaper(self):
        with patch.object(theme,'command'), patch.object(theme,'wallpaper_hook',return_value='ok') as hook:
            theme.apply_choice(Path('/tmp/a.png'))
        hook.assert_called_once_with(Path('/tmp/a.png'),wait=False)

    def test_prune_keeps_newest_current_and_previous(self):
        made = []
        for index in range(25):
            folder = self.state/f'palette-{index:02d}'
            folder.mkdir()
            (folder/'palette.json').write_text('{}')
            os.utime(folder,(1000+index,1000+index))
            made.append(folder)
        (self.state/'current').unlink(missing_ok=True)
        (self.state/'current').symlink_to('palette-00')
        (self.state/'previous').unlink(missing_ok=True)
        (self.state/'previous').symlink_to('palette-01')
        (self.state/'palette-empty').mkdir()
        theme.prune(keep={made[0]})
        left = {p.name for p in self.state.glob('palette-*')}
        self.assertIn('palette-00',left)
        self.assertIn('palette-01',left)
        self.assertIn('palette-24',left)
        self.assertNotIn('palette-02',left)
        self.assertNotIn('palette-empty',left)
        self.assertEqual(len(left),22)

    def test_greeter_sync_failure_keeps_wallpaper_change(self):
        for error in (subprocess.CalledProcessError(1,'noctalia'),subprocess.TimeoutExpired('noctalia',30),FileNotFoundError('noctalia')):
            self.assertEqual(self.run_hook('matugen',error)[0],'matugen')

    def test_removed_flag_stops_automatic_sync_but_not_a_manual_one(self):
        with patch.object(theme,'command') as command, patch.object(theme.time,'sleep'):
            self.assertEqual(theme.sync_greeter(),'disabled')
            command.assert_not_called()
            self.assertEqual(theme.sync_greeter(force=True),'sent')
            command.assert_called_once_with(['noctalia','msg','greeter-sync'])

    def sync_all(self, regenerate='matugen', greeter='sent'):
        image = self.state/'a.png'
        image.touch()
        import lockscreen
        with patch.object(theme,'selected_wallpaper',return_value=image), patch.object(theme,'current_wallpaper',return_value=image), \
             patch.object(theme,'regenerate',return_value=regenerate), patch.object(theme,'reload_components') as reload, \
             patch.object(lockscreen,'validate'), patch.object(theme,'sync_greeter',return_value=greeter) as sync, \
             patch.object(theme,'set_wallpaper') as wallpaper:
            return theme.sync_all(), reload, sync, wallpaper

    def test_sync_all_runs_every_step_in_order_under_one_lock(self):
        steps, reload, sync, wallpaper = self.sync_all()
        self.assertEqual([s['step'] for s in steps],['wallpaper','palette','lock','greeter'])
        self.assertTrue(all(s['status'] == 'OK' for s in steps))
        reload.assert_not_called()
        wallpaper.assert_not_called()
        sync.assert_called_once_with(force=True)

    def test_sync_all_refreshes_components_when_palette_was_cached(self):
        self.assertEqual(self.sync_all('cached')[1].call_count,1)

    def test_sync_all_reports_failed_greeter_as_warning(self):
        self.assertEqual(self.sync_all(greeter='failed')[0][-1]['status'],'WARN')

    def test_busy_lock_times_out_and_is_logged(self):
        with theme.locked():
            with self.assertRaises(TimeoutError):
                with theme.locked(timeout=.2):
                    self.fail('lock must stay exclusive')
        with patch.object(theme,'locked',side_effect=TimeoutError('busy')):
            with self.assertRaises(TimeoutError):
                theme.sync_all()
        self.assertEqual(json.loads((self.state/'actions.jsonl').read_text().splitlines()[-1])['status'],'FAIL')

    def test_log_is_trimmed(self):
        with patch.object(theme,'LOG_LIMIT',200):
            for index in range(600):
                theme.log_action('step','OK',index)
        lines = (self.state/'actions.jsonl').read_text().splitlines()
        self.assertLessEqual(len(lines),501)
        self.assertEqual(json.loads(lines[-1])['detail'],'599')

    def stage_greeter(self, primary):
        stage = self.state/'stage'
        stage.mkdir()
        (stage/'sync.toml').write_text(f"""[appearance.palette]
primary = "{primary}"
surface = "#000000"
on_surface = "#ffffff"
outline = "#888888"
""")
        (stage/'wallpaper.png').write_bytes(b'image')
        generation = self.state/'palette-z'
        generation.mkdir(exist_ok=True)
        (generation/'noctalia.json').write_text(json.dumps({'dark':{'mPrimary':'#ABCDEF','mSurface':'#000000','mOnSurface':'#FFFFFF','mOutline':'#888888'}}))
        (self.state/'current').unlink(missing_ok=True)
        (self.state/'current').symlink_to('palette-z')
        wallpaper = self.state/'w.png'
        wallpaper.write_bytes(b'image')
        return stage, wallpaper

    def test_greeter_status_compares_what_was_really_sent(self):
        for primary, expected in (('#abcdef',True),('#123456',False)):
            with self.subTest(primary):
                stage, wallpaper = self.stage_greeter(primary)
                with patch.object(theme,'GREETER_STAGE',stage), patch.object(theme,'current_wallpaper',return_value=wallpaper):
                    status = theme.greeter_status()
                self.assertEqual((status['colors_match'],status['image_match']),(expected,True))
                import shutil
                shutil.rmtree(stage)

    def test_greeter_status_without_sync_since_boot(self):
        with patch.object(theme,'GREETER_STAGE',self.state/'missing'):
            self.assertFalse(theme.greeter_status()['staged'])

    def test_vivid_terminal_text_stays_readable_over_a_white_wallpaper(self):
        background = theme.mix(theme.FALLBACK['background'],'#ffffff',.15)  # Kitty opacity 0.85
        for hue in range(0,360,15):
            color = theme.hexcolor(theme.colorsys.hls_to_rgb(hue/360,.75,.15))
            self.assertGreaterEqual(theme.ratio(theme.vivid(color),background),4.5,color)

    def test_vivid_keeps_hue_and_leaves_pure_gray_alone(self):
        before = theme.colorsys.rgb_to_hls(*theme.rgb('#bcc8d3'))
        after = theme.colorsys.rgb_to_hls(*theme.rgb(theme.vivid('#bcc8d3')))
        self.assertAlmostEqual(before[0],after[0],delta=.01)
        self.assertGreater(after[2],.6)
        self.assertEqual(theme.vivid('#808080'),'#808080')

    def test_image_hue_follows_the_area_not_a_small_bright_spot(self):
        from PIL import Image
        image = self.state/'blue.png'
        picture = Image.new('RGB',(200,100),(30,70,200))
        picture.paste((230,120,60),(0,0,30,30))
        picture.save(image)
        result = theme.image_hue(image)
        self.assertLess(abs(result['hue']-225),15)
        self.assertGreater(result['colorful'],.9)

    def test_candidates_start_with_auto_and_find_the_vivid_spot(self):
        from PIL import Image
        image = self.state/'mix.png'
        picture = Image.new('RGB',(200,100),(110,70,40))        # muito marrom apagado
        picture.paste((40,60,120),(0,0,200,30))                 # um bom pedaço de azul escuro
        picture.paste((120,220,40),(150,60,180,90))             # e um verde forte pequeno
        picture.save(image)
        found = theme.image_candidates(image)
        # O verde é 4,5% da imagem, acima do limiar: ele é o auto e vem primeiro.
        auto = theme.image_hue(image)
        self.assertEqual(auto['source'],'vivo')
        self.assertEqual(found[0],{'hue':auto['hue'],'kind':'vivo','share':found[0]['share']})
        self.assertLessEqual(len(found),theme.CANDIDATE_LIMIT)
        hues = [c['hue'] for c in found]
        for i,a in enumerate(hues):
            for b in hues[i+1:]:
                self.assertGreaterEqual(theme.hue_distance(a,b),theme.VIVO_DISTANCIA)
        vivid = [c for c in found if c['kind'] == 'vivo']
        self.assertEqual(len(vivid),1)
        self.assertLess(abs(vivid[0]['hue']-95),12)
        self.assertTrue(any(abs(h-225) < 15 for h in hues))

    def test_gray_image_has_no_candidates(self):
        from PIL import Image
        image = self.state/'gray.png'
        Image.new('RGB',(50,50),(128,128,128)).save(image)
        self.assertEqual(theme.image_candidates(image),[])

    def test_real_wallpapers_auto_follows_the_strong_vivid_tone(self):
        # qzv6rd (quimono, 1,85% vivos) e vmjegm (luzes, 8,6%): o auto é o vivo. vm63pp (0,03%) e
        # xek3ll (0,02%): o auto continua o grupo maior, 25°; na xek3ll, suave.
        folder = Path.home()/'Imagens/Wallpapers'
        kimono, lights = folder/'wallhaven-qzv6rd_1920x1080.png', folder/'wallhaven-vmjegm_1920x1080.png'
        wolves, gray = folder/'wallhaven-vm63pp_1920x1080.png', folder/'wallhaven-xek3ll.jpg'
        if not all(p.is_file() for p in (kimono, lights, wolves, gray)):
            self.skipTest('wallpapers qzv6rd, vmjegm, vm63pp e xek3ll não estão todos em ~/Imagens/Wallpapers')
        for image,low,high in ((kimono,60,150),(lights,35,50)):
            auto = theme.image_hue(image)
            self.assertEqual(auto['source'],'vivo',image)
            self.assertTrue(low <= auto['hue'] <= high,(image,auto))
            self.assertEqual(theme.image_candidates(image)[0]['hue'],auto['hue'])
        for image in (wolves, gray):
            auto = theme.image_hue(image)
            self.assertEqual((auto['hue'],auto['source']),(25,'grupo'),image)
        accent = theme.terminal_accent({'colors':theme.FALLBACK,'terminal':theme.image_hue(gray)})
        self.assertLessEqual(theme.colorsys.rgb_to_hls(*theme.rgb(accent))[2],.46,accent)

    def test_vivid_light_close_to_auto_is_still_offered(self):
        # Luzes douradas num fundo laranja escuro: o vivo fica a ~20° do auto e não some pelos 40°.
        from PIL import Image
        image = self.state/'luzes.png'
        picture = Image.new('RGB',(200,100),(130,60,25))        # laranja escuro (colorido, não vivo)
        picture.paste((255,210,60),(20,20,40,40))               # luzes douradas pequenas (2%)
        picture.save(image)
        found = theme.image_candidates(image)
        area = next(c['hue'] for c in found if c['kind'] == 'grupo')
        vivid = [c for c in found if c['kind'] == 'vivo']
        self.assertEqual(len(vivid),1,found)
        self.assertGreaterEqual(theme.hue_distance(vivid[0]['hue'],area),theme.VIVO_DISTANCIA)
        self.assertLess(theme.hue_distance(vivid[0]['hue'],area),40)
        self.assertLess(abs(vivid[0]['hue']-46),6)

    def test_weak_vivid_tone_is_offered_but_auto_keeps_the_area(self):
        # Abaixo de 1% de pixels vivos o vivo é só candidato; o auto fica no grupo maior.
        from PIL import Image
        image = self.state/'fraco.png'
        picture = Image.new('RGB',(200,100),(40,60,120))        # azul escuro (colorido, não vivo)
        picture.paste((120,220,40),(20,20,35,30))               # um verde forte de 0,75%
        picture.save(image)
        found = theme.hue_bins(image)
        self.assertTrue(theme.VIVO_MINIMO <= found['vivos'] < theme.VIVO_AUTO,found['vivos'])
        auto = theme.image_hue(image)
        self.assertEqual(auto['source'],'grupo')
        self.assertLess(theme.hue_distance(auto['hue'],225),15)
        candidates = theme.image_candidates(image)
        self.assertEqual((candidates[0]['hue'],candidates[0]['kind']),(auto['hue'],'grupo'))
        self.assertTrue(any(c['kind'] == 'vivo' and theme.hue_distance(c['hue'],93) < 8 for c in candidates),candidates)

    def test_soft_pass_finds_faint_colors_in_a_nearly_gray_image(self):
        # Foto quase cinza: um pouco de cáqui (colorido) e um azul apagado (jeans) que só a passada suave vê.
        from PIL import Image
        image = self.state/'cinza.png'
        picture = Image.new('RGB',(200,100),(120,120,120))
        picture.paste((150,128,95),(0,0,200,10))                # cáqui: 10% da imagem
        picture.paste((100,110,130),(0,40,200,70))              # jeans: saturação ~23%
        picture.save(image)
        hue = theme.image_hue(image)
        self.assertLessEqual(theme.hue_distance(hue['hue'],36),15)   # o auto é o centro de uma faixa de 10°
        self.assertLess(theme.accent_saturation(hue['colorful']),.45)
        soft = [c for c in theme.image_candidates(image) if c['kind'] == 'suave']
        self.assertEqual(len(soft),1)
        self.assertLess(theme.hue_distance(soft[0]['hue'],220),5)

    def test_accent_goes_from_soft_to_vivid_without_a_step(self):
        values = [theme.accent_saturation(x/1000) for x in range(0,401)]
        self.assertEqual((values[0],values[-1]),(theme.ACCENT_SUAVE[1],theme.ACCENT_VIVO[1]))
        self.assertEqual(values,sorted(values))
        self.assertLess(max(b-a for a,b in zip(values,values[1:])),.01)
        self.assertLess(theme.accent_saturation(.088),.45)

    def test_real_wallpapers_soft_and_golden(self):
        # xek3ll: quase cinza (8,8% colorido) → auto suave + o jeans azul; vmjegm: as luzes douradas.
        folder = Path.home()/'Imagens/Wallpapers'
        gray, lights = folder/'wallhaven-xek3ll.jpg', folder/'wallhaven-vmjegm_1920x1080.png'
        if not (gray.is_file() and lights.is_file()):
            self.skipTest('wallpapers wallhaven-xek3ll e wallhaven-vmjegm não estão em ~/Imagens/Wallpapers')
        hue = theme.image_hue(gray)
        accent = theme.terminal_accent({'colors':theme.FALLBACK,'terminal':hue})
        self.assertLessEqual(theme.colorsys.rgb_to_hls(*theme.rgb(accent))[2],.46,accent)
        soft = [c for c in theme.image_candidates(gray) if c['kind'] == 'suave']
        self.assertTrue(any(215 <= c['hue'] <= 245 for c in soft),soft)
        vivid = [c for c in theme.image_candidates(lights) if c['kind'] == 'vivo']
        self.assertTrue(any(35 <= c['hue'] <= 50 for c in vivid),vivid)

    def test_gray_image_is_reported_as_colorless(self):
        from PIL import Image
        image = self.state/'gray.png'
        Image.new('RGB',(50,50),(128,128,128)).save(image)
        self.assertEqual(theme.image_hue(image)['colorful'],0)

    def hue_of(self, color):
        return theme.colorsys.rgb_to_hls(*theme.rgb(color))[0]*360

    def test_commands_never_share_the_error_hue(self):
        for hue in range(0,360,5):
            result = self.hue_of(theme.terminal_accent({'colors':theme.FALLBACK,'terminal':{'hue':hue,'colorful':.5}}))
            self.assertFalse(result >= 345 or result < 24,hue)

    def test_gray_image_gets_a_softer_accent(self):
        palette = {'colors':theme.FALLBACK,'terminal':{'hue':210,'colorful':.5}}
        gray = {'colors':theme.FALLBACK,'terminal':{'hue':210,'colorful':.01}}
        saturation = lambda color: theme.colorsys.rgb_to_hls(*theme.rgb(color))[2]
        self.assertLess(saturation(theme.terminal_accent(gray)),saturation(theme.terminal_accent(palette)))

    def test_old_palette_without_image_data_still_renders(self):
        self.assertTrue(theme.terminal_accent({'colors':theme.FALLBACK}).startswith('#'))

    def test_error_color_stays_readable(self):
        self.assertGreaterEqual(theme.ratio(theme.vivid('#ff4040',.95,.68),theme.TERMINAL_WORST_BACKGROUND),4.5)

    def test_workspace_halo_appears_only_when_contrast_is_low(self):
        colors = dict(theme.FALLBACK, **{key:'#ffffff' for key in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')})
        low = theme.render({'colors':colors,'generator':'test','contrast':{'modules_p10':{'workspace':3.7}}})['colors.css']
        high = theme.render({'colors':colors,'generator':'test','contrast':{'modules_p10':{'workspace':8}}})['colors.css']
        old = theme.render({'colors':colors,'generator':'test'})['colors.css']
        self.assertIn('rice_workspace_halo #000000',low)
        self.assertIn('rice_workspace_halo transparent',high)
        self.assertIn('rice_workspace_halo transparent',old)

    def test_bar_modules_keep_their_hue_on_dark_and_turn_readable_on_white(self):
        from PIL import Image
        tints = {'cpu':'#86ea93','memory':'#eadc86','volume':'#86dbea','clock':'#ea86a7','workspace':'#ea86a7'}
        hue = lambda color: theme.colorsys.rgb_to_hls(*theme.rgb(color))[0]
        for background in ('#000000','#ffffff'):
            image = self.state/'bar.png'
            Image.new('RGB',(400,225),background).save(image)
            colors = theme.FALLBACK.copy()
            with patch.object(theme,'command',side_effect=OSError):
                metrics = theme.bar_contrast(image,colors,(1920,1080),tints)['modules_p10']
            for name in ('cpu','memory','volume','clock'):
                self.assertGreaterEqual(metrics[name],4.5,(background,name))
            if background == '#000000':
                self.assertEqual(colors['bar_cpu'],tints['cpu'])
                self.assertNotEqual(colors['bar_cpu'],colors['bar_memory'])
            else:
                self.assertAlmostEqual(hue(colors['bar_cpu']),hue(tints['cpu']),delta=.05)

    def test_republishing_the_same_colors_keeps_the_real_previous_palette(self):
        self.publish('#111111')
        older = (self.state/'current').resolve()
        self.publish('#222222')
        self.assertEqual((self.state/'previous').resolve(),older)
        self.publish('#222222')
        self.assertEqual((self.state/'previous').resolve(),older)
        self.publish('#333333')
        self.assertNotEqual((self.state/'previous').resolve(),older)

    def test_neovim_gets_the_same_colors_as_kitty_in_pywal_format(self):
        files = theme.render({'colors':dict(theme.FALLBACK,**{k:'#777777' for k in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')}),'generator':'test'})
        kitty = dict(line.split(' ',1) for line in files['kitty.conf'].splitlines())
        wal = dict(line[6:].split(' = ') for line in files['colors-wal.vim'].splitlines() if line.startswith('let g:'))
        self.assertEqual(len(wal),19)
        for index in range(16):
            self.assertEqual(wal[f'color{index}'].strip("'"),kitty[f'color{index}'])
        self.assertEqual(wal['background'].strip("'"),kitty['background'])

    def test_cliamp_theme_has_all_six_colors_and_no_background(self):
        import tomllib
        files = theme.render({'colors':dict(theme.FALLBACK,**{k:'#777777' for k in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')}),'generator':'test'})
        data = tomllib.loads(files['cliamp.toml'])
        self.assertEqual(set(data),{'accent','bright_fg','fg','green','yellow','red'})
        self.assertTrue(all(len(value) == 7 and value.startswith('#') for value in data.values()))

    def test_yazi_theme_is_valid_toml_using_the_terminal_accent(self):
        import tomllib
        colors = dict(theme.FALLBACK,**{k:'#777777' for k in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')})
        files = theme.render({'colors':colors,'generator':'test'})
        data = tomllib.loads(files['yazi-theme.toml'])
        accent = theme.terminal_accent({'colors':colors})
        self.assertEqual(data['indicator']['current']['bg'],accent)
        rules = data['filetype']['rules']
        self.assertEqual((rules[-1]['url'],rules[-1]['fg']),('*/',accent))
        self.assertEqual(len(rules),10)

    def test_fish_sets_bat_and_fzf_from_the_palette(self):
        colors = dict(theme.FALLBACK,**{k:'#777777' for k in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')})
        fish = theme.render({'colors':colors,'generator':'test'})['colors.fish']
        self.assertIn('set -gx BAT_THEME ansi',fish)
        self.assertIn('hl:'+theme.terminal_accent({'colors':colors}),fish)
        self.assertIn('bg:-1',fish)
        self.assertIn("rice_accent_sgr '38;2;",fish)
        self.assertIn("--pointer='>'",fish)

    def test_only_the_terminal_gets_vivid_colors(self):
        colors = dict(theme.FALLBACK, **{key:'#777777' for key in ('bar_clock','bar_volume','bar_memory','bar_cpu','bar_workspace','bar_window')})
        files = theme.render({'colors':colors,'generator':'test'})
        accent = theme.terminal_accent({'colors':colors})
        self.assertIn('fish_color_command '+accent[1:],files['colors.fish'])
        self.assertIn('LS_COLORS',files['colors.fish'])
        self.assertIn('color2 '+theme.vivid(colors['green']),files['kitty.conf'])
        self.assertNotIn(theme.vivid(colors['green']).lower(),files['noctalia.json'].lower())

    def test_bar_text_flips_for_light_and_dark_background(self):
        from PIL import Image
        for background, expect_light in (('white',False),('black',True)):
            image = self.state/(background+'.png')
            Image.new('RGB',(300,180),background).save(image)
            colors = theme.FALLBACK.copy()
            metadata = theme.bar_contrast(image,colors)
            self.assertEqual(theme.luminance(colors['bar_foreground'])>.5,expect_light)
            self.assertGreaterEqual(metadata['text_contrast_p10'], 7)

    def test_lock_excludes_other_processes(self):
        with theme.locked():
            code = 'import fcntl,sys; f=open(sys.argv[1],"a"); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)'
            p = subprocess.run([sys.executable,'-c',code,str(self.state/'generation.lock')],capture_output=True)
            self.assertNotEqual(p.returncode,0)
            self.assertIn(b'BlockingIOError',p.stderr)

    def test_mixed_wallpaper_uses_different_text_on_each_side(self):
        from PIL import Image
        image = self.state/'mixed.png'
        canvas = Image.new('RGB',(1920,1080),'white')
        canvas.paste('black',(960,0,1920,1080))
        canvas.save(image)
        colors = theme.FALLBACK.copy()
        metadata = theme.bar_contrast(image,colors)
        self.assertLess(theme.luminance(colors['bar_workspace']),.3)
        self.assertGreater(theme.luminance(colors['bar_cpu']),.5)
        self.assertGreaterEqual(metadata['modules_p10']['cpu'],4.5)

    def test_corrupt_cache_starts_with_static_emergency_without_matugen(self):
        self.publish('#abcdef')
        (self.state/'current/palette.json').write_text('{broken')
        with patch.object(theme,'generate',side_effect=AssertionError('must not generate')):
            theme.cached()
        self.assertEqual(theme.read_palette()['generator'],'static-emergency')

if __name__ == '__main__':
    unittest.main()


class Reveal(unittest.TestCase):
    """theme.reveal(): prepara o desenho e abre o gui/reveal, sem nunca fazer a troca falhar."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.image = self.root/'nova.png'
        self.image.write_bytes(b'png')
        for patcher in (patch.object(theme,'STATE',self.root),
                        patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-1','XDG_RUNTIME_DIR':str(self.root)}),
                        patch.object(theme,'monitor_size',return_value=(1920,1080)),
                        patch.object(theme.time,'sleep'),
                        # O Noctalia diz que outra imagem está na tela.
                        patch.object(theme.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'/outra.png\n',''))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def reveal(self, **prepare):
        from theme import drawing
        with patch.object(drawing,'prepare',**prepare) as made, patch.object(theme.subprocess,'Popen') as popen:
            theme.reveal(self.image)
        return made, popen

    def test_cached_drawing_goes_to_the_layer(self):
        files = {'strokes':'/c/strokes.json','flat':'/c/flat.png','mask':'/c/mask.png'}
        made, popen = self.reveal(return_value=files)
        made.assert_called_once_with(self.image.resolve(),(1920,1080))
        env = popen.call_args.kwargs['env']
        self.assertEqual((env['RICE_REVEAL_STROKES'],env['RICE_REVEAL_FLAT'],env['RICE_REVEAL_MASK']),tuple(files.values()))
        self.assertEqual(env['RICE_REVEAL_IMAGE'],str(self.image.resolve()))

    def test_failed_drawing_still_opens_with_color_only(self):
        _, popen = self.reveal(side_effect=ValueError('não é uma imagem'))
        popen.assert_called_once()
        env = popen.call_args.kwargs['env']
        self.assertFalse({'RICE_REVEAL_STROKES','RICE_REVEAL_FLAT','RICE_REVEAL_MASK'} & set(env))

    def test_reveal_off_opens_nothing(self):
        (self.root/'reveal-off').touch()
        made, popen = self.reveal(return_value={})
        made.assert_not_called()
        popen.assert_not_called()

    def test_same_image_opens_nothing(self):
        with patch.object(theme.subprocess,'run',return_value=subprocess.CompletedProcess([],0,f'{self.image}\n','')):
            made, popen = self.reveal(return_value={})
        made.assert_not_called()
        popen.assert_not_called()

    def test_layer_files_exist_and_old_shader_is_gone(self):
        folder = ROOT/'gui/reveal'
        self.assertTrue((folder/'shell.qml').is_file() and (folder/'drawing.js').is_file())
        self.assertFalse((folder/'reveal.frag').exists() or (folder/'reveal.frag.qsb').exists())
        self.assertIn('import "drawing.js" as Drawing',(folder/'shell.qml').read_text())


class MpvpaperControl(unittest.TestCase):
    """video.start monta o comando do mpvpaper; video.play fala com o socket do mpv."""
    def test_start_paused_at_the_frame_with_auto_pause(self):
        from theme import video
        helps = {'--auto-mode':'  --auto-mode FULL|MAX', '':'  -p, --auto-pause'}
        for text, flags in (('--auto-mode',['--auto-pause','--auto-mode','FULL']),('',['--auto-pause'])):
            with patch.object(video,'tool',side_effect=lambda name: '/usr/bin/'+name), \
                 patch.object(video.subprocess,'run',return_value=subprocess.CompletedProcess([],0,helps[text],'')), \
                 patch.object(video.subprocess,'Popen') as popen:
                popen.return_value.pid = 77
                self.assertEqual(video.start(Path('/v/clipe.mp4'),1.5,True,'full','/run/x.sock'),77)
            args = popen.call_args[0][0]
            self.assertEqual(args[:1+len(flags)],['/usr/bin/mpvpaper',*flags])
            options = args[args.index('-o')+1].split()
            self.assertIn('pause=yes',options)
            self.assertIn('start=1.500',options)
            self.assertIn('input-ipc-server=/run/x.sock',options)
            self.assertEqual(args[-2:],['*','/v/clipe.mp4'])
        with patch.object(video,'tool',side_effect=lambda name: name), patch.object(video.subprocess,'Popen') as popen:
            video.start(Path('/v/c.mp4'),0,False,'off','/s')
        self.assertNotIn('--auto-pause',popen.call_args[0][0])
        self.assertIn('pause=no',popen.call_args[0][0][2].split())

    def test_play_unpauses_through_the_mpv_socket(self):
        import threading
        from theme import video
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'mpv.sock'
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(str(path))
            server.listen(1)
            got = []
            def answer():
                conn, _ = server.accept()
                with conn:
                    got.append(json.loads(conn.recv(4096)))
                    conn.sendall(b'{"event":"pause"}\n{"data":null,"request_id":0,"error":"success"}\n')
            thread = threading.Thread(target=answer)
            thread.start()
            self.assertTrue(video.play(path))
            thread.join(2)
            server.close()
        self.assertEqual(got,[{'command':['set_property','pause',False]}])


FAKE_FFMPEG = r"""#!{python}
# ffmpeg falso: lista os codificadores, recusa o NVENC (placa ausente), grava o quadro na hora e
# demora {delay} s para gravar a cópia. Cada chamada fica anotada em {log}.
import sys, time
args = sys.argv[1:]
with open({log!r}, 'a') as log:
    log.write(' '.join(args) + '\n')
if '-encoders' in args:
    print(' V....D h264_nvenc   NVIDIA NVENC H.264 encoder')
    print(' V....D libx264      libx264 H.264')
    sys.exit(0)
if 'h264_nvenc' in args:
    print('No capable devices found', file=sys.stderr)
    sys.exit(1)
if 'libx264' in args:
    time.sleep({delay})
open(args[-1], 'wb').write(b'copia')
"""
FAKE_FFPROBE = r"""#!{python}
print('{{"streams":[{{"width":3840,"height":2160,"codec_name":"h264"}}],"format":{{"duration":"20.0"}}}}')
"""


class BackgroundCopy(unittest.TestCase):
    """A cópia 1080p não segura o desenho: começa solta, não duplica e o original toca até ela existir."""
    DELAY = 2.0

    def setUp(self):
        from theme import video
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        bin_dir = self.root/'bin'
        bin_dir.mkdir()
        self.log = self.root/'ffmpeg.log'
        for name, text in (('ffmpeg',FAKE_FFMPEG),('ffprobe',FAKE_FFPROBE)):
            (bin_dir/name).write_text(text.format(python=sys.executable, delay=self.DELAY, log=str(self.log)))
            (bin_dir/name).chmod(0o755)
        self.video = self.root/'clipe.mp4'
        self.video.write_bytes(b'video 4k')
        cache = self.root/'cache'
        for patcher in (patch.dict(os.environ,{'PATH':f'{bin_dir}:{os.environ["PATH"]}','XDG_CACHE_HOME':str(cache),
                                               'XDG_RUNTIME_DIR':str(self.root)}),
                        patch.object(video,'CACHE',cache/'rice-minimal/video'),
                        patch.object(theme,'STATE',self.root),
                        patch.object(theme,'monitor_size',return_value=(1920,1080))):
            patcher.start()
            self.addCleanup(patcher.stop)
        video.encoders.cache_clear()
        self.addCleanup(video.encoders.cache_clear)

    def wait_copy(self, target, limit=15):
        deadline = time.monotonic()+limit
        while not target.is_file() and time.monotonic() < deadline:
            time.sleep(.05)
        return target.is_file()

    def test_hook_starts_the_drawing_while_a_slow_copy_runs(self):
        from theme import video
        size = (1920,1080)
        target = video.copy_target(self.video,size)
        started = time.monotonic()
        with patch.object(video,'tool',side_effect=lambda name: name if name == 'mpvpaper' else shutil.which(name)), \
             patch.object(theme,'selected_wallpaper',return_value=self.video), patch.object(theme,'on_screen',return_value=False), \
             patch.object(theme,'reveal',return_value=4321) as layer, patch.object(theme,'set_wallpaper'), \
             patch.object(theme,'stop_video'), patch.object(theme,'regenerate',return_value='matugen'), \
             patch.object(theme,'sync_greeter'), patch.object(theme,'play_after') as later, patch.object(theme,'log_action'):
            theme.wallpaper_hook(wait=False)
        elapsed = time.monotonic()-started
        self.assertLess(elapsed,self.DELAY)          # o gancho não esperou a cópia
        layer.assert_called_once()
        later.assert_called_once_with(4321,self.video)
        # Enquanto a cópia roda: o original é o que tocaria, e pedir de novo não abre outra cópia.
        self.assertFalse(target.is_file())
        self.assertEqual(video.best(self.video,size),self.video)
        time.sleep(.3)
        self.assertTrue(video.copying(target))
        self.assertEqual(video.background_copy(self.video,size),'running')
        self.assertTrue(self.wait_copy(target))
        self.assertEqual(video.best(self.video,size),target)
        self.assertEqual(video.background_copy(self.video,size),'ready')
        encodes = [line for line in self.log.read_text().splitlines() if '-c:v' in line]
        # O NVENC listado foi tentado, falhou, e uma só cópia saiu pelo libx264 na altura do monitor.
        self.assertEqual([line.split('-c:v ')[1].split()[0] for line in encodes],['h264_nvenc','libx264'])
        self.assertIn('scale=-2:1080:flags=lanczos',encodes[-1])
        self.assertIn('-an',encodes[-1].split())

    def test_small_video_needs_no_copy(self):
        from theme import video
        with patch.object(video,'probe',return_value={'duration':4.0,'width':1920,'height':1080,'codec':'h264'}):
            self.assertEqual(video.background_copy(self.video,(1920,1080)),'not-needed')
            self.assertEqual(video.best(self.video,(1920,1080)),self.video)


class LockUsesTheVideoFrame(unittest.TestCase):
    """Com vídeo aplicado, o bloqueio (e o greeter, pelo Noctalia) mostram o quadro numa cópia estável."""
    def setUp(self):
        from PIL import Image
        from theme import video
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root/'state'
        self.state.mkdir()
        cache = self.root/'cache'
        cache.mkdir()
        self.frames = {}
        for name, color in (('a','red'),('b','blue')):
            clip = self.root/f'{name}.mp4'
            clip.write_bytes(b'video '+name.encode())
            frame = cache/f'quadro-{name}.png'
            Image.new('RGB',(64,36),color).save(frame)
            self.frames[clip] = frame
        self.image = self.root/'foto.png'
        Image.new('RGB',(64,36),'green').save(self.image)
        for patcher in (patch.object(theme,'STATE',self.state),
                        patch.dict(os.environ,{'XDG_RUNTIME_DIR':str(self.root)}),
                        patch.object(video,'is_video',side_effect=lambda p: Path(p).suffix == '.mp4'),
                        patch.object(theme,'palette_image',side_effect=lambda p: self.frames.get(Path(p),Path(p)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def publish(self, wallpaper, **extra):
        theme.publish(dict({'colors':theme.FALLBACK.copy(),'generator':'test','wallpaper':str(wallpaper)},**extra))
        return tomllib.loads((self.state/'current/lockscreen.toml').read_text())['lockscreen']['wallpaper']

    def test_video_lock_points_to_an_existing_png_that_changes_with_the_video(self):
        clip_a, clip_b = self.frames
        first = Path(self.publish(clip_a))
        self.assertEqual(first.parent,self.state/'stills')
        self.assertEqual(first.suffix,'.png')
        self.assertEqual(first.read_bytes(),self.frames[clip_a].read_bytes())
        self.assertEqual(json.loads((self.state/'current/palette.json').read_text())['still'],str(first))
        # Limpar o cache não tira a imagem do bloqueio.
        self.frames[clip_a].unlink()
        self.assertTrue(first.is_file())
        second = Path(self.publish(clip_b))
        self.assertNotEqual(second,first)
        self.assertEqual(second.read_bytes(),self.frames[clip_b].read_bytes())
        # Imagem: igual a antes, o próprio arquivo e sem "still".
        self.assertEqual(self.publish(self.image),str(self.image))
        self.assertNotIn('still',json.loads((self.state/'current/palette.json').read_text()))

    def test_old_palette_with_a_video_and_no_still_gets_the_frame_when_republished(self):
        clip_b = list(self.frames)[1]
        lock = self.publish(clip_b, still=str(self.root/'sumiu.png'))
        self.assertEqual(Path(lock).parent,self.state/'stills')
        self.assertTrue(Path(lock).is_file())

    def test_lock_check_refuses_what_is_not_an_image(self):
        import lockscreen
        clip_a = list(self.frames)[0]
        self.publish(self.image)
        candidate = self.state/'current/lockscreen.toml'
        text = candidate.read_text().replace(json.dumps(str(self.image)),json.dumps(str(clip_a)))
        candidate.unlink()
        candidate.write_text(text)
        with patch.object(theme,'command') as command:
            with self.assertRaisesRegex(ValueError,'não é imagem: a.mp4'):
                lockscreen.validate()
            command.assert_not_called()
            self.publish(clip_a)
            self.assertIn('OK',lockscreen.validate())

    def test_every_apply_syncs_the_lock_even_when_the_palette_is_kept(self):
        clip_a, clip_b = self.frames
        self.publish(self.image)
        with patch.object(theme,'reload_components',return_value=[]), patch.object(theme,'log_action'):
            self.assertTrue(theme.sync_lock(clip_b))   # paleta mantida: o bloqueio ainda mostrava a foto
            lock = tomllib.loads((self.state/'current/lockscreen.toml').read_text())['lockscreen']['wallpaper']
            self.assertEqual(Path(lock),theme.still_image(clip_b))
            self.assertFalse(theme.sync_lock(clip_b))  # já mostra: nada a republicar
            self.assertTrue(theme.sync_lock(self.image))
        self.assertEqual(json.loads((self.state/'current/palette.json').read_text())['wallpaper'],str(self.image.resolve()))


class SameImageAndNonImages(unittest.TestCase):
    """O gancho não reaplica a imagem que já está na tela e recusa o que não é imagem."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        from PIL import Image
        self.image = self.root/'foto.png'
        Image.new('RGB',(64,36),'blue').save(self.image)
        # Um .mp4 de verdade começa com a caixa "ftyp"; o Pillow não abre.
        self.video = self.root/'clipe.mp4'
        self.video.write_bytes(b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + bytes(64))
        for patcher in (patch.object(theme,'STATE',self.root),
                        patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-1','XDG_RUNTIME_DIR':str(self.root)}),
                        patch.object(theme,'monitor_size',return_value=(1920,1080)),
                        patch.object(theme.time,'sleep')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def noctalia(self, shown=None, slow=False):
        """O "noctalia msg wallpaper-get" falso: mostra uma imagem ou demora mais que o limite."""
        def run(args, **kwargs):
            if slow:
                raise subprocess.TimeoutExpired(args,kwargs.get('timeout'))
            return subprocess.CompletedProcess(args,0,f'{shown}\n','')
        return patch.object(theme.subprocess,'run',side_effect=run)

    def hook(self, chosen, **noctalia):
        with self.noctalia(**noctalia), patch.object(theme,'selected_wallpaper',return_value=chosen), \
             patch.object(theme,'set_wallpaper') as setter, patch.object(theme,'regenerate',return_value='cached'), \
             patch.object(theme.subprocess,'Popen') as popen, patch.object(theme,'log_action'):
            result = theme.wallpaper_hook(wait=False)
        return result, setter, popen

    def test_same_image_neither_animates_nor_asks_noctalia_again(self):
        result, setter, popen = self.hook(self.image,shown=self.image)
        self.assertEqual(result,'cached')
        setter.assert_not_called()
        popen.assert_not_called()

    def test_relative_path_from_its_folder_counts_as_the_same_image(self):
        here = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir,here)
        _, setter, popen = self.hook(Path('foto.png'),shown=self.image)
        setter.assert_not_called()
        popen.assert_not_called()

    def test_slow_noctalia_skips_the_animation_but_still_applies(self):
        _, setter, popen = self.hook(self.image,slow=True)
        popen.assert_not_called()
        setter.assert_called_once_with(self.image)

    def test_other_image_animates_and_applies(self):
        _, setter, popen = self.hook(self.image,shown=self.root/'outra.png')
        popen.assert_called_once()
        setter.assert_called_once_with(self.image)

    def test_unreadable_video_is_refused_before_the_screen_changes(self):
        with self.assertRaisesRegex(ValueError,'Não é imagem nem vídeo: clipe.mp4'):
            self.hook(self.video,shown=self.image)
        with patch.object(theme,'set_wallpaper') as setter, patch.object(theme.subprocess,'Popen') as popen, \
             patch.object(theme,'selected_wallpaper',return_value=self.video):
            with self.assertRaises(ValueError):
                theme.wallpaper_hook(wait=False)
        setter.assert_not_called()
        # O ffprobe também passa pelo Popen; a camada do desenho (qs) não pode ter aberto.
        self.assertFalse([c for c in popen.call_args_list if c.args and c.args[0][:1] == ['qs']])

    def test_video_hook_draws_on_the_frame_without_waiting_for_the_copy(self):
        from theme import video
        calls = []
        record = lambda name: (lambda *a, **k: calls.append((name, a, k)))
        frame = self.root/'quadro.png'
        frame.write_bytes(b'png')
        still = self.root/'stills'/'quadro.png'   # a cópia estável, fora do cache
        with patch.object(video,'is_video',side_effect=lambda p: Path(p).suffix == '.mp4'), \
             patch.object(video,'tool',return_value='/usr/bin/mpvpaper'), \
             patch.object(video,'probe',return_value={'duration':4.0,'width':640,'height':360,'codec':'h264'}), \
             patch.object(video,'frame',return_value=frame), \
             patch.object(video,'playable',side_effect=AssertionError('o gancho não espera a cópia')), \
             patch.object(video,'background_copy',side_effect=record('copy')), \
             patch.object(theme,'selected_wallpaper',return_value=self.video), patch.object(theme,'on_screen',return_value=False), \
             patch.object(theme,'reveal',side_effect=lambda *a, **k: calls.append(('reveal',a,k)) or 4321), \
             patch.object(theme,'set_wallpaper',side_effect=record('set')), \
             patch.object(theme,'stop_video',side_effect=record('stop')), \
             patch.object(theme,'start_video',side_effect=record('start')), \
             patch.object(theme,'regenerate',side_effect=lambda *a: calls.append(('regenerate',a,{})) or 'matugen'), \
             patch.object(theme,'sync_greeter',side_effect=record('greeter')), \
             patch.object(theme,'noctalia_draws',side_effect=record('draws')), \
             patch.object(theme,'play_after',side_effect=record('play')), patch.object(theme,'log_action'):
            self.assertEqual(theme.wallpaper_hook(wait=False),'matugen')
        # A cópia só começa (processo solto); o mpvpaper abre depois, pelo ajudante.
        self.assertEqual([c[0] for c in calls],['copy','reveal','set','stop','regenerate','greeter','play'])
        self.assertEqual(calls[1][2],{'image':still})
        self.assertEqual(calls[2][1],(still,))
        self.assertEqual(still.read_bytes(),b'png')
        self.assertEqual(calls[6][1],(4321,self.video))

    def test_video_hook_refuses_without_mpvpaper_before_the_screen_changes(self):
        from theme import video
        with patch.object(video,'is_video',return_value=True), patch.object(video,'probe',return_value={'duration':4.0}), \
             patch.object(video,'tool',side_effect=RuntimeError('mpvpaper não está instalado: sudo pacman -S mpvpaper')), \
             patch.object(theme,'selected_wallpaper',return_value=self.video), patch.object(theme,'on_screen',return_value=False), \
             patch.object(theme,'reveal') as layer:
            with self.assertRaisesRegex(RuntimeError,'pacman -S mpvpaper'):
                theme.wallpaper_hook(wait=False)
        layer.assert_not_called()

    def test_helper_opens_the_video_when_the_layer_is_gone_unless_superseded(self):
        order = []
        with patch.object(theme,'start_video',side_effect=lambda p, paused: order.append(('start',paused))), \
             patch.object(theme,'noctalia_draws',side_effect=lambda on: order.append(('draws',on))), \
             patch.object(theme,'play_video',side_effect=lambda: order.append(('play',)) or 'playing'), \
             patch.object(theme.subprocess,'Popen') as popen:
            self.assertEqual(theme.play_after(4321,self.video),'later')
            self.assertEqual(popen.call_args[0][0][-3:],['video-play','--after','4321'])
            self.assertEqual(order,[])   # nada abre enquanto a camada roda
            self.assertEqual(theme.video_after_layer(4321),'playing')
            self.assertEqual(order,[('start',True),('draws',False),('play',)])
            self.assertFalse((self.root/theme.VIDEO_NEXT).exists())
            # Outra escolha antes de a camada sumir: o ajudante antigo não abre nada.
            order.clear()
            theme.play_after(4321,self.video)
            theme.play_after(5555,self.video)
            self.assertEqual(theme.video_after_layer(4321),'superseded')
            theme.forget_next_video()   # o que o gancho de imagem faz
            self.assertEqual(theme.video_after_layer(5555),'superseded')
            self.assertEqual(order,[])
            # Sem camada (reveal desligado), abre na hora.
            self.assertEqual(theme.play_after(None,self.video),'playing')
            self.assertEqual(order,[('start',True),('draws',False),('play',)])

    def test_start_video_plays_the_original_while_the_copy_is_missing(self):
        from theme import video
        copy = self.root/'copia.mp4'
        (self.root/'quadro.png').write_bytes(b'png')
        with patch.object(video,'is_video',return_value=True), patch.object(video,'probe',return_value={'duration':4.0,'width':3840,'height':2160,'codec':'h264'}), \
             patch.object(video,'frame',return_value=self.root/'quadro.png'), \
             patch.object(video,'copy_target',return_value=copy), \
             patch.object(video,'background_copy',return_value='started') as background, \
             patch.object(video,'start',return_value=99) as start, patch.object(video,'ready',return_value=True), \
             patch.object(theme,'shown_by_noctalia',return_value=self.root/'stills'/'quadro.png'), \
             patch.object(theme,'stop_video'), patch.object(theme,'video_auto_pause',return_value='full'):
            self.assertEqual(theme.start_video(self.video)['file'],str(self.video))
            background.assert_called_once()
            copy.write_bytes(b'x')   # na vez seguinte a cópia existe
            self.assertEqual(theme.start_video(self.video)['file'],str(copy))
        self.assertEqual(start.call_args_list[0][0][0],self.video)
        self.assertEqual(start.call_args_list[1][0][0],copy)

    def test_same_video_again_only_regenerates(self):
        from theme import video
        with patch.object(video,'is_video',return_value=True), patch.object(video,'probe',return_value={'duration':4.0}), \
             patch.object(theme,'selected_wallpaper',return_value=self.video), patch.object(theme,'on_screen',return_value=True), \
             patch.object(theme,'regenerate',return_value='cached'), patch.object(theme,'reveal') as layer, \
             patch.object(theme,'start_video') as start, patch.object(theme,'sync_lock') as lock:
            self.assertEqual(theme.wallpaper_hook(wait=False),'cached')
        layer.assert_not_called()
        start.assert_not_called()
        lock.assert_called_once_with(self.video.resolve())   # o bloqueio é conferido mesmo assim

    def test_image_after_video_gives_the_wallpaper_back_to_noctalia(self):
        from theme import video
        (self.root/theme.VIDEO_RECORD).write_text(json.dumps({'video':str(self.video),'pid':999999,
                                                               'control':str(self.root/'v.sock')}))
        commands = []
        with patch.object(theme,'command',side_effect=lambda args, **k: commands.append(args)), \
             patch.object(video,'stop') as stop, patch.object(theme,'log_action'):
            self.assertTrue(theme.stop_video())
        self.assertEqual(commands,[['noctalia','msg','config-set','wallpaper.enabled','true']])
        stop.assert_called_once_with(999999)
        self.assertFalse((self.root/theme.VIDEO_RECORD).exists())
        self.assertFalse(theme.stop_video())   # sem vídeo, nada a fazer
        # No gancho, a imagem nova vai para o Noctalia antes de o mpvpaper fechar.
        order = []
        with self.noctalia(shown=self.root/'outra.png'), patch.object(theme,'selected_wallpaper',return_value=self.image), \
             patch.object(theme,'set_wallpaper',side_effect=lambda p: order.append('set')), \
             patch.object(theme,'stop_video',side_effect=lambda: order.append('stop')), \
             patch.object(theme,'regenerate',return_value='cached'), patch.object(theme.subprocess,'Popen'):
            theme.wallpaper_hook(wait=False)
        self.assertEqual(order,['set','stop'])

    def test_playing_video_is_the_current_wallpaper(self):
        from theme import video
        (self.root/theme.VIDEO_RECORD).write_text(json.dumps({'video':str(self.video),'pid':1}))
        with patch.object(video,'running',return_value=True):
            self.assertEqual(theme.current_wallpaper(),self.video.resolve())
            self.assertTrue(theme.on_screen(self.video))
            self.assertFalse(theme.on_screen(self.image))
        with patch.object(video,'running',return_value=False), self.noctalia(shown=self.image):
            self.assertEqual(theme.current_wallpaper(),self.image)

    def test_login_plays_a_chosen_video_and_reenables_noctalia_for_an_image(self):
        from theme import video
        (self.root/'current').mkdir()
        with patch.object(theme,'render',return_value={}), patch.object(theme,'read_palette',return_value={'generator':'x'}), \
             patch.object(theme,'activate'), \
             patch.object(video,'is_video',side_effect=lambda p: Path(p).suffix == '.mp4'):
            with patch.object(theme,'selected_wallpaper',return_value=self.video), patch.object(theme,'show') as show:
                theme.cached(restore_wallpaper=True)
            show.assert_called_once_with(self.video)
            commands = []
            def command(args, **k):
                commands.append(args)
                return 'false' if 'config-get' in args else ''
            with patch.object(theme,'selected_wallpaper',return_value=self.image), patch.object(theme,'command',side_effect=command), \
                 patch.object(theme,'set_wallpaper') as setter:
                theme.cached(restore_wallpaper=True)
            self.assertIn(['noctalia','msg','config-set','wallpaper.enabled','true'],commands)
            setter.assert_called_once_with(self.image)

    def test_auto_pause_comes_from_the_config_with_full_as_default(self):
        import settings
        for chosen, expected in (('max','max'),('off','off'),('qualquer','full')):
            with patch.object(settings,'get',return_value=chosen):
                self.assertEqual(theme.video_auto_pause(),expected)
        with patch.object(settings,'get',side_effect=KeyError('x')):
            self.assertEqual(theme.video_auto_pause(),'full')

    def test_relative_waypaper_choice_is_found_from_anywhere(self):
        config = self.root/'config.ini'
        config.write_text(f'[Settings]\nfolder = {self.root}\nwallpaper = foto.png\n')
        with patch.object(theme,'WAYPAPER',config):
            self.assertEqual(theme.selected_wallpaper(),self.image)
