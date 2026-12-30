"""JSON envelope and launcher behaviour of the GUI command layer."""
# Testes dos subcomandos "lw ... --json" (o contrato entre a GUI e o Python).
import json
import importlib.util
import os
from pathlib import Path
import shutil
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
import notifications
import terminal
from theme import theme
from theme import video as cmd_video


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

    def test_apply_refuses_what_is_neither_image_nor_video_before_touching_waypaper(self):
        # Um .mp4 quebrado (o ffprobe não lê) e um texto qualquer: os dois param antes do Waypaper.
        broken = self.folder/'clipe.mp4'
        broken.write_bytes(b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + bytes(64))
        for path in (broken, self.other):
            with patch.object(theme,'apply_choice') as choice, patch.object(cmd_video,'CACHE',self.state/'video'):
                code, result = self.run_cli('wallpaper','apply',str(path),'--json')
            self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
            self.assertIn(f'Não é imagem nem vídeo: {path.name}',result['error']['message'])
            self.assertIn('GIF animado',result['error']['message'])
            choice.assert_not_called()

    def test_apply_hands_waypaper_an_absolute_path(self):
        here = os.getcwd()
        os.chdir(self.folder)
        self.addCleanup(os.chdir,here)
        (code, result), choice, _ = self.apply_relative()
        self.assertEqual(code,0)
        choice.assert_called_once_with(self.image.resolve())
        self.assertEqual(result['data']['requested'],str(self.image.resolve()))

    def apply_relative(self):
        with patch.object(theme,'apply_choice',return_value='cached') as choice, patch.object(theme,'current_wallpaper',return_value=self.image), \
             patch.object(cmd_system.signal,'signal') as block:
            outcome = self.run_cli('wallpaper','apply',self.image.name,'--json')
        return outcome, choice, block

    def test_apply_missing_file_fails_before_touching_anything(self):
        with patch.object(theme,'apply_choice') as choice:
            code, result = self.run_cli('wallpaper','apply','/missing.png','--json')
        self.assertEqual((code,result['error']['code']),(1,'not_found'))
        choice.assert_not_called()


class Monthly(Envelope):
    # lw wallpaper monthly: um wallpaper sorteado na primeira vez de cada mês.
    def setUp(self):
        super().setUp()
        from PIL import Image
        self.walls = [self.state/f'{name}.png' for name in 'abc']
        for path in self.walls:
            Image.new('RGB',(8,8),'red').save(path)
        self.broken = self.state/'broken.png'
        self.broken.write_text('não é imagem')
        self.shown = self.walls[0]
        self.month = '2027-01'
        self.enabled = True
        self.applied = []
        def choose(path):
            self.applied.append(path)
            self.shown = path
            return 'matugen'
        real = time.strftime
        for patcher in (patch.object(theme,'images',side_effect=lambda: [*self.walls,self.broken]),
                        patch.object(theme,'current_wallpaper',side_effect=lambda: self.shown),
                        patch.object(theme,'apply_choice',side_effect=choose),
                        patch.object(cmd_system.settings,'get',side_effect=lambda *key: self.enabled),
                        patch.object(cmd_system.signal,'signal'),
                        patch.object(cmd_system.time,'strftime',side_effect=lambda form,*when: real(form,*when) if when else self.month)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def monthly(self):
        code, result = self.run_cli('wallpaper','monthly','--json')
        self.assertEqual(code,0,result)
        return result['data']

    def palette_from(self, *date):
        created = int(time.mktime((*date,12,0,0,0,0,-1))*1e9)
        (self.state/'current/palette.json').write_text(json.dumps({'colors':{},'created_ns':created}))

    def test_changes_once_per_month(self):
        self.assertTrue(self.monthly()['changed'])
        self.assertEqual(self.monthly(),{'changed':False,'reason':'already-done','month':'2027-01'})
        self.month = '2027-02'
        self.assertTrue(self.monthly()['changed'])
        self.assertEqual(len(self.applied),2)

    def test_first_time_counts_the_month_of_the_current_palette(self):
        self.palette_from(2027,1,20)
        self.assertEqual(self.monthly()['reason'],'already-done')
        self.palette_from(2026,12,20)
        self.assertTrue(self.monthly()['changed'])

    def test_does_not_repeat_until_all_were_shown(self):
        for number in range(1,7):
            self.month = f'2027-{number:02d}'
            before = self.shown
            self.monthly()
            self.assertNotEqual(self.shown,before)
        # A que já está na tela conta como usada: cada volta são as outras duas.
        self.assertEqual(set(self.applied[:2]),set(self.walls[1:]))
        self.assertEqual(set(self.applied[2:4]),set(self.walls)-{self.applied[1]})
        self.assertEqual(set(self.applied[4:6]),set(self.walls)-{self.applied[3]})
        self.assertNotIn(self.broken,self.applied)

    def test_disabled_changes_nothing(self):
        self.enabled = False
        self.assertEqual(self.monthly()['reason'],'disabled')
        self.assertEqual(self.applied,[])

    def test_failure_leaves_the_month_open(self):
        with patch.object(theme,'apply_choice',side_effect=RuntimeError('caiu')):
            self.assertEqual(self.run_cli('wallpaper','monthly','--json')[0],1)
        self.assertFalse((self.state/'monthly.json').exists())
        with patch.object(theme,'apply_choice',return_value='matugen'):   # outra imagem ficou na tela
            self.run_cli('wallpaper','monthly','--json')
        self.assertFalse((self.state/'monthly.json').exists())
        self.assertTrue(self.monthly()['changed'])

    def test_folder_without_another_image_is_an_error(self):
        self.walls = self.walls[:1]
        self.assertEqual(self.run_cli('wallpaper','monthly','--json')[0],1)
        self.assertEqual(self.applied,[])


class Groups(Envelope):
    # lw wallpaper groups: a troca rápida por cor (gui/quick).
    HUES = {'vermelho':0,'laranja':30,'amarelo':57,'verde':110,'ciano':180,'azul':225,'roxo':272,'rosa':320}

    def setUp(self):
        super().setUp()
        from PIL import Image
        import colorsys
        self.folder = self.state/'walls'
        self.folder.mkdir()
        self.walls = {}
        def solid(name, hue, saturation=.8, value=.8):
            r, g, b = (round(c*255) for c in colorsys.hsv_to_rgb(hue/360, saturation, value))
            path = self.folder/(name+'.png')
            Image.new('RGB',(400,250),(r,g,b)).save(path)
            self.walls[name] = path
        for name, hue in self.HUES.items():
            solid(name, hue)
        solid('vermelho-volta', 350)
        solid('cinza', 0, 0, .5)
        # Pouca cor (menos de 5%), mas com luzes vivas azuis sobre um vermelho escuro maior.
        lights = Image.new('RGB',(400,400),(60,60,60))
        lights.paste((100,0,0),(0,0,400,10))
        lights.paste((40,90,230),(0,388,400,393))
        self.walls['luzes'] = self.folder/'luzes.png'
        lights.save(self.walls['luzes'])
        self.broken = self.folder/'quebrada.png'
        self.broken.write_text('not an image')
        for p in (patch.object(cmd_system,'THUMBS',self.state/'thumbs'),patch.object(cmd_system,'GROUPS',self.state/'groups'),
                  patch.object(theme,'images',return_value=[*self.walls.values(),self.broken]),
                  patch.object(theme,'current_wallpaper',return_value=self.walls['azul'])):
            p.start()
            self.addCleanup(p.stop)

    def groups(self):
        code, result = self.run_cli('wallpaper','groups','--json')
        self.assertEqual(code,0,result)
        return result

    def by_name(self, result):
        return {Path(i['path']).stem:i for i in result['data']['images']}

    def test_each_synthetic_color_lands_in_its_group(self):
        images = self.by_name(self.groups())
        for name in self.HUES:
            self.assertEqual(images[name]['group'],name,images[name])
        self.assertEqual(images['vermelho-volta']['group'],'vermelho')
        self.assertEqual(images['cinza']['group'],'neutro')
        self.assertTrue(images['azul']['active'])
        self.assertFalse(images['verde']['active'])
        self.assertTrue(all(Path(i['thumb']).is_file() for i in images.values()))

    def test_groups_are_only_the_non_empty_ones_in_circle_order(self):
        Path(self.walls['roxo']).unlink()
        with patch.object(theme,'images',return_value=[p for p in self.walls.values() if p.exists()]):
            groups = self.groups()['data']['groups']
        self.assertEqual([g['id'] for g in groups],['vermelho','laranja','amarelo','verde','ciano','azul','rosa','neutro'])
        self.assertEqual({g['id']:g['count'] for g in groups}['vermelho'],2)
        self.assertTrue(all(g['color'].startswith('#') for g in groups))

    def test_vivid_lights_escape_neutral(self):
        found = theme.image_hue(self.walls['luzes'])
        self.assertLess(found['colorful'],cmd_system.NEUTRAL_COLORFUL)   # a imagem tem pouca cor
        lights = self.by_name(self.groups())['luzes']
        self.assertEqual((lights['source'],lights['group']),('vivo','azul'),lights)

    def test_chosen_accent_moves_the_image_without_recomputing(self):
        self.groups()
        theme.set_accent_choice(self.walls['vermelho'],225)
        theme.set_accent_choice(self.walls['cinza'],110)
        with patch.object(theme,'hue_bins',side_effect=AssertionError('recalculou')):
            images = self.by_name(self.groups())
        self.assertEqual((images['vermelho']['group'],images['vermelho']['hue'],images['vermelho']['source']),('azul',225,'escolhido'))
        self.assertTrue(images['vermelho']['chosen'])
        self.assertEqual(images['cinza']['group'],'verde')   # escolhido nunca é neutro

    def test_cache_is_named_after_the_thumbnail_and_reused(self):
        self.groups()
        cached = self.state/'groups'/(cmd_system.thumb_path(self.walls['verde']).stem+'.json')
        self.assertTrue(cached.is_file())
        with patch.object(theme,'hue_bins',side_effect=AssertionError('recalculou')):
            self.assertEqual(self.by_name(self.groups())['verde']['group'],'verde')
        os.utime(self.walls['verde'],ns=(1,1))   # imagem mudou: outra miniatura, outro cache
        with patch.object(theme,'hue_bins',wraps=theme.hue_bins) as bins:
            self.groups()
        self.assertEqual(bins.call_count,2)   # image_hue e image_candidates, só da imagem nova

    def test_broken_image_is_a_warning(self):
        result = self.groups()
        self.assertNotIn('quebrada',self.by_name(result))
        self.assertTrue(any('quebrada.png' in w for w in result['warnings']))

    def test_hue_ranges_wrap_around_red(self):
        for hue, group in ((344,'rosa'),(345,'vermelho'),(359,'vermelho'),(0,'vermelho'),(14,'vermelho'),
                           (15,'laranja'),(69,'amarelo'),(70,'verde'),(254,'azul'),(255,'roxo'),(360,'vermelho')):
            self.assertEqual(cmd_system.hue_group(hue),group,hue)


class Drawing(Envelope):
    def setUp(self):
        super().setUp()
        from PIL import Image, ImageDraw
        from theme import drawing
        self.cache = self.state/'drawing'
        for patcher in (patch.object(drawing,'CACHE',self.cache), patch.object(theme,'monitor_size',return_value=(1920,1080))):
            patcher.start()
            self.addCleanup(patcher.stop)
        # Imagem sintética: degradê com formas claras e escuras (bordas fortes e áreas para hachura).
        self.image = self.state/'desenho.png'
        image = Image.linear_gradient('L').resize((1200,700)).convert('RGB')
        draw = ImageDraw.Draw(image)
        draw.ellipse((300,150,700,550),fill=(230,180,90))
        draw.rectangle((800,100,1100,600),fill=(20,30,60))
        draw.polygon([(0,700),(400,420),(900,700)],fill=(40,90,50))
        image.save(self.image)

    def test_strokes_inside_range_and_cache_reused(self):
        code, result = self.run_cli('wallpaper','drawing',str(self.image),'--json')
        self.assertEqual(code,0)
        data = result['data']
        self.assertFalse(data['cached'])
        self.assertGreater(data['count'],0)
        strokes = json.loads(Path(data['strokes']).read_text())
        self.assertEqual(len(strokes['pens']),8)
        points = [v for pen in strokes['pens'] for s in pen['strokes'] for v in s['points']]
        points += [v for h in strokes['hatch'] for v in (h['x'],h['y'])]
        self.assertTrue(all(isinstance(v,int) and 0 <= v <= 10000 for v in points))
        self.assertEqual(sum(len(pen['strokes']) for pen in strokes['pens']),data['count'])
        from PIL import Image
        with Image.open(data['mask']) as mask:
            self.assertEqual(mask.mode,'RGBA')
        with Image.open(data['flat']) as flat:
            self.assertEqual(flat.size,(240,135))
        again = self.run_cli('wallpaper','drawing',str(self.image),'--json')[1]['data']
        self.assertTrue(again['cached'])
        self.assertEqual((again['dir'],again['count']),(data['dir'],data['count']))
        self.assertEqual(len(list(self.cache.iterdir())),1)

    def test_changed_image_gets_new_drawing(self):
        first = self.run_cli('wallpaper','drawing',str(self.image),'--json')[1]['data']['dir']
        os.utime(self.image,(1,1))
        self.assertNotEqual(self.run_cli('wallpaper','drawing',str(self.image),'--json')[1]['data']['dir'],first)

    def test_broken_video_is_refused_with_a_clear_error(self):
        video = self.state/'clipe.mp4'
        video.write_bytes(b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + bytes(64))
        with patch.object(cmd_video,'CACHE',self.state/'video'):
            code, result = self.run_cli('wallpaper','drawing',str(video),'--json')
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
        self.assertIn('Não é imagem nem vídeo: clipe.mp4',result['error']['message'])

    def test_invalid_and_missing_image_fail_in_envelope(self):
        broken = self.state/'quebrada.png'
        broken.write_text('not an image')
        code, result = self.run_cli('wallpaper','drawing',str(broken),'--json')
        self.assertEqual((code,result['ok'],result['error']['code']),(1,False,'invalid'))
        self.assertEqual(self.run_cli('wallpaper','drawing','/missing.png','--json')[1]['error']['code'],'not_found')
        self.assertEqual(list(self.cache.glob('*')) if self.cache.exists() else [],[])


def synthetic_video(path, size='640x360', seconds=3, rate=10):
    """Um vídeo de teste do ffmpeg (barras coloridas que mudam com o tempo)."""
    subprocess.run(['ffmpeg','-v','error','-nostdin','-y','-f','lavfi','-i',f'testsrc=size={size}:rate={rate}',
                    '-t',str(seconds),'-pix_fmt','yuv420p',str(path)],check=True,timeout=60)
    return path


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'sem ffmpeg/ffprobe')
class Videos(Envelope):
    """Wallpaper em vídeo: lista, quadro da paleta, cópia leve, desenho e prévia a partir do quadro."""
    def setUp(self):
        super().setUp()
        from PIL import Image
        from theme import drawing
        self.folder = self.state/'walls'
        self.folder.mkdir()
        self.video = synthetic_video(self.folder/'clipe.mp4')
        self.image = self.folder/'foto.png'
        Image.new('RGB',(320,180),'green').save(self.image)
        # Monitor menor que o vídeo: a cópia leve e o quadro saem reduzidos para 320x180.
        for patcher in (patch.object(cmd_video,'CACHE',self.state/'video'), patch.object(cmd_system,'THUMBS',self.state/'thumbs'),
                        patch.object(cmd_system,'GROUPS',self.state/'groups'), patch.object(drawing,'CACHE',self.state/'drawing'),
                        patch.object(theme,'monitor_size',return_value=(320,180)),
                        patch.object(theme,'library',return_value=(self.folder,False)),
                        patch.object(theme,'current_wallpaper',return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_list_has_videos_with_type_duration_size_and_frame_thumbnail(self):
        from PIL import Image
        (self.folder/'nota.txt').write_text('fora da lista')
        data = self.run_cli('wallpaper','list','--json')[1]['data']
        clip, photo = data['images']
        self.assertEqual((clip['name'],clip['type'],clip['size'],clip['duration'],clip['frame']),('clipe.mp4','video',[640,360],3.0,1.5))
        self.assertEqual((photo['type'],photo['size']),('image',[320,180]))
        out = StringIO()
        with redirect_stdout(out):
            cli.main(['wallpaper','thumbs'])
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(lines),2)
        thumb = next(line['thumb'] for line in lines if line['path'] == str(self.video))
        with Image.open(thumb) as image:
            self.assertEqual(image.size,(320,180))
        self.assertEqual(self.run_cli('wallpaper','list','--json')[1]['data']['images'][0]['thumb'],thumb)

    def test_frame_is_kept_per_video_and_changes_thumbnail_and_fingerprint(self):
        from PIL import Image
        before_thumb, before_print = cmd_system.thumb_path(self.video), theme.fingerprint(self.video)
        code, result = self.run_cli('wallpaper','frame',str(self.video),'--at','2','--json')
        self.assertEqual(code,0,result)
        data = result['data']
        self.assertEqual((data['at'],data['choice'],data['duration']),(2.0,2.0,3.0))
        with Image.open(data['frame']) as frame:
            self.assertEqual(frame.size,(320,180))
        self.assertEqual(json.loads((self.state/'frames.json').read_text()),{str(self.video.resolve()):2.0})
        self.assertEqual(theme.palette_image(self.video),Path(data['frame']))
        self.assertNotEqual(cmd_system.thumb_path(self.video),before_thumb)
        self.assertNotEqual(theme.fingerprint(self.video),before_print)
        auto = self.run_cli('wallpaper','frame',str(self.video),'--at','auto','--json')[1]['data']
        self.assertEqual((auto['at'],auto['choice']),(1.5,'auto'))
        self.assertEqual(json.loads((self.state/'frames.json').read_text()),{})
        self.assertEqual(theme.fingerprint(self.video),before_print)

    def test_frame_refuses_bad_seconds_and_images(self):
        for at in ('9','-1','meio'):
            code, result = self.run_cli('wallpaper','frame',str(self.video),'--at',at,'--json')
            self.assertEqual((code,result['error']['code']),(1,'invalid'),at)
        code, result = self.run_cli('wallpaper','frame',str(self.image),'--json')
        self.assertEqual((code,result['error']['code']),(1,'invalid'))
        self.assertIn('Só vídeo tem quadro',result['error']['message'])
        self.assertFalse((self.state/'frames.json').exists())

    def test_light_copy_only_when_the_video_is_bigger_than_the_monitor(self):
        copy = cmd_video.playable(self.video,(320,180))
        self.assertNotEqual(copy,self.video)
        self.assertEqual(cmd_video.probe(copy)['width'],320)
        self.assertEqual(cmd_video.probe(copy)['codec'],'h264')
        self.assertEqual(cmd_video.playable(self.video,(320,180)),copy)   # do cache
        self.assertEqual(cmd_video.playable(self.video,(1920,1080)),self.video)
        self.assertEqual(list((self.state/'video').rglob('.tmp-*')),[])

    def test_preview_of_a_video_starts_the_light_copy_in_the_background(self):
        palette = ({'colors':theme.FALLBACK.copy(),'generator':'test','fingerprint':'x'},False)
        with patch.object(cmd_system,'preview_palette',return_value=palette), \
             patch.object(cmd_video,'background_copy',return_value='started') as background:
            code, result = self.run_cli('wallpaper','preview',str(self.video),'--json')
            self.assertEqual(code,0,result)
            self.assertEqual((result['data']['type'],result['data']['copy']),('video','started'))
            background.assert_called_once_with(self.video.resolve(),(320,180))
            background.reset_mock()
            self.assertIsNone(self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']['copy'])
            background.assert_not_called()
        # Sem o mock: a cópia de verdade sai num processo solto e uma segunda prévia não duplica.
        self.assertEqual(cmd_video.background_copy(self.video,(320,180)),'started')
        self.assertIn(cmd_video.background_copy(self.video,(320,180)),('running','started','ready'))
        target = cmd_video.copy_target(self.video,(320,180))
        deadline = time.monotonic()+30
        while not target.is_file() and time.monotonic() < deadline:
            time.sleep(.1)
        self.assertEqual(cmd_video.best(self.video,(320,180)),target)
        self.assertEqual(cmd_video.probe(target)['height'],180)

    def test_animated_gif_is_video_and_still_gif_is_image(self):
        from PIL import Image
        moving, still = self.folder/'anda.gif', self.folder/'parado.gif'
        frames = [Image.new('RGB',(32,18),c) for c in ('red','blue','green')]
        frames[0].save(moving,save_all=True,append_images=frames[1:],duration=200,loop=0)
        Image.new('RGB',(32,18),'red').save(still)
        self.assertTrue(cmd_video.is_video(moving))
        self.assertFalse(cmd_video.is_video(still))
        self.assertEqual(theme.wallpaper_file(moving),moving.resolve())
        self.assertEqual(theme.palette_image(still),still)
        self.assertEqual(theme.palette_image(moving).suffix,'.png')

    def test_drawing_and_groups_come_from_the_frame(self):
        code, result = self.run_cli('wallpaper','drawing',str(self.video),'--json')
        self.assertEqual(code,0,result)
        self.assertGreater(result['data']['count'],0)
        frame = theme.palette_image(self.video)
        with patch.object(theme,'image_hue',wraps=theme.image_hue) as hue:
            cmd_system.image_colors(self.video)
        hue.assert_called_once_with(frame)

    def test_apply_hands_the_video_to_the_hook(self):
        with patch.object(theme,'apply_choice',return_value='matugen') as choice, \
             patch.object(cmd_system.signal,'signal'), patch.object(theme,'current_wallpaper',return_value=self.video):
            code, result = self.run_cli('wallpaper','apply',str(self.video),'--json')
        self.assertEqual((code,result['warnings']),(0,[]))
        choice.assert_called_once_with(self.video.resolve())


# O Matugen falso: responde no formato do 4.2 e conta as chamadas (prévia sem o Matugen real).
FAKE_MATUGEN = """#!/usr/bin/env python3
import json, sys
from pathlib import Path
calls = Path(__file__).with_name('calls')
calls.write_text(str(int(calls.read_text() or 0) + 1) if calls.exists() else '1')
colors = {'background': '#141218', 'on_surface': '#e6e0e9', 'primary': '#d0bcff', 'outline': '#948f99',
          'error': '#f2b8b5', 'secondary': '#ccc2dc', 'tertiary': '#efb8c8'}
print(json.dumps({'colors': {k: {'dark': {'color': v}} for k, v in colors.items()}}))
"""


class Preview(Envelope):
    """lw wallpaper preview: a paleta que sairia, do cache na segunda vez, sem tocar no estado."""
    def setUp(self):
        super().setUp()
        from PIL import Image, ImageDraw
        from theme import drawing
        self.cache = self.state/'cache'
        self.bin = self.state/'bin'
        self.bin.mkdir()
        (self.bin/'matugen').write_text(FAKE_MATUGEN)
        (self.bin/'hyprctl').write_text('#!/bin/sh\necho "[]"\n')
        for tool in ('matugen','hyprctl'):
            (self.bin/tool).chmod(0o755)
        for patcher in (patch.object(cmd_system,'PREVIEWS',self.cache/'preview'), patch.object(drawing,'CACHE',self.cache/'drawing'),
                        patch.object(theme,'monitor_size',return_value=(1920,1080)),
                        patch.dict(os.environ,{'PATH':f"{self.bin}:{os.environ['PATH']}"})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.image = self.state/'roxo.png'
        image = Image.new('RGB',(960,540),(60,30,90))
        ImageDraw.Draw(image).ellipse((300,100,700,450),fill=(200,120,220))
        image.save(self.image)

    def calls(self):
        return int((self.bin/'calls').read_text()) if (self.bin/'calls').exists() else 0

    def files(self):
        return sorted((str(p),p.stat().st_mtime_ns) for p in self.state.rglob('*') if p.is_file() and self.cache not in p.parents and self.bin not in p.parents)

    def test_colors_come_from_matugen_and_the_cache_is_reused(self):
        before = self.files()
        code, result = self.run_cli('wallpaper','preview',str(self.image),'--json')
        self.assertEqual((code,result['warnings']),(0,[]))
        data = result['data']
        self.assertFalse(data['cached'])
        self.assertEqual(self.calls(),1)
        self.assertEqual([s['name'] for s in data['swatches']],['fundo','superfície','contorno','texto','destaque','primário','terciário'])
        self.assertEqual(data['swatches'][0]['color'],theme.subdued('#141218'))
        self.assertEqual(list(data['terminal']),['red','green','yellow','blue','magenta','cyan','accent'])
        self.assertEqual(data['accent']['new'],data['terminal']['accent'])
        self.assertTrue(all(c.startswith('#') and len(c) == 7 for c in data['terminal'].values()))
        self.assertTrue({'clock','cpu','memory','volume','workspace'} <= set(data['bar']))
        self.assertFalse(data['same'])
        self.assertGreater(data['drawing']['count'],0)
        again = self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']
        self.assertTrue(again['cached'])
        self.assertEqual(self.calls(),1)
        self.assertEqual((again['swatches'],again['terminal']),(data['swatches'],data['terminal']))
        # Nada no estado do tema mudou (só o cache).
        self.assertEqual(self.files(),before)
        self.assertEqual(list((self.cache/'preview').glob('*.tmp')),[])

    def test_the_palette_already_on_screen_is_reported(self):
        self.run_cli('wallpaper','preview',str(self.image),'--json')
        # Publica a mesma paleta que a prévia calculou (o que aplicar a imagem faria).
        (self.state/'palette-a'/'palette.json').write_text(next((self.cache/'preview').glob('*.json')).read_text())
        data = self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']
        self.assertTrue(data['same'])
        self.assertEqual(data['accent']['current'],data['accent']['new'])

    def test_broken_drawing_becomes_a_warning(self):
        from theme import drawing
        with patch.object(drawing,'compute',side_effect=RuntimeError('sem memória')):
            code, result = self.run_cli('wallpaper','preview',str(self.image),'--json')
        self.assertEqual(code,0)
        self.assertIsNone(result['data']['drawing'])
        self.assertEqual(len(result['warnings']),1)
        self.assertIn('sem memória',result['warnings'][0])
        self.assertTrue(result['data']['swatches'])

    def test_video_and_matugen_failure_fail_in_the_envelope(self):
        video = self.state/'clipe.mp4'
        video.write_bytes(b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + bytes(64))
        self.assertEqual(self.run_cli('wallpaper','preview',str(video),'--json')[1]['error']['code'],'invalid')
        (self.bin/'matugen').write_text('#!/bin/sh\necho "imagem ruim" >&2\nexit 1\n')
        code, result = self.run_cli('wallpaper','preview',str(self.image),'--json')
        self.assertEqual((code,result['ok']),(1,False))
        self.assertFalse((self.cache/'preview').exists() and any((self.cache/'preview').iterdir()))


    def test_preview_offers_accent_candidates_and_keeps_the_choice(self):
        data = self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']
        self.assertIsNone(data['accent_choice'])
        self.assertGreaterEqual(len(data['accents']),1)
        self.assertEqual(data['accents'][0]['hue'],theme.image_hue(self.image)['hue'])
        self.assertTrue(all(a['color'].startswith('#') and a['kind'] in ('grupo','vivo','suave') for a in data['accents']))
        auto = data['terminal']['accent']
        code, result = self.run_cli('wallpaper','accent',str(self.image),'--hue','150','--json')
        self.assertEqual((code,result['data']['choice']),(0,150))
        chosen = self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']
        self.assertEqual(chosen['accent_choice'],150)
        self.assertFalse(chosen['cached'])   # a escolha entra na impressão digital
        self.assertNotEqual(chosen['terminal']['accent'],auto)
        self.assertEqual(chosen['terminal']['accent'],theme.terminal_accent({'colors':chosen['colors'],'terminal':{'hue':150,'colorful':1}}))
        self.run_cli('wallpaper','accent',str(self.image),'--hue','auto','--json')
        back = self.run_cli('wallpaper','preview',str(self.image),'--json')[1]['data']
        self.assertEqual((back['accent_choice'],back['terminal']['accent'],back['cached']),(None,auto,True))

    def test_bad_accent_is_refused_in_the_envelope(self):
        for hue in ('verde','360','-5'):
            code, result = self.run_cli('wallpaper','accent',str(self.image),'--hue',hue,'--json')
            self.assertEqual((code,result['error']['code']),(1,'invalid'),hue)
        self.assertFalse((self.state/theme.ACCENTS).exists())

    def test_every_intensity_keeps_terminal_and_bar_readable(self):
        from PIL import Image
        light = self.state/'claro.png'
        Image.new('RGB',(480,270),(235,235,225)).save(light)
        saturations = []
        for name in theme.INTENSITIES:
            theme.set_intensity(name)
            for image in (self.image, light):
                palette = theme.generate(image)
                self.assertIn(f'/ {name} /',palette['generator'])
                self.assertTrue(all(v >= 4.5 for v in palette['contrast']['modules_p10'].values()),(name,image,palette['contrast']))
                for key,color in theme.terminal_colors(palette).items():
                    self.assertGreaterEqual(theme.ratio(color,theme.TERMINAL_WORST_BACKGROUND),4.5,(name,key))
            saturations.append(theme.colorsys.rgb_to_hls(*theme.rgb(palette['colors']['accent']))[2])
        self.assertEqual(saturations,sorted(saturations))
        self.assertGreater(saturations[-1],saturations[0]+.3)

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
        old = hashlib.sha256(f'{image.resolve()}:{stat.st_size}:{stat.st_mtime_ns}:neutral-v6'.encode()).hexdigest()
        # Discreta + auto + neutral: a tag mais curta (a de antes da intensidade, com a versão do algoritmo).
        theme.set_intensity('discreta')
        self.assertEqual(theme.fingerprint(image),old)
        theme.set_scheme('scheme-expressive')
        self.assertNotEqual(theme.fingerprint(image),old)

    def test_intensity_and_accent_choice_change_the_fingerprint(self):
        image = self.state/'a.png'
        image.write_bytes(b'x')
        self.assertEqual(theme.intensity(),'media')
        seen = set()
        for name in theme.INTENSITIES:
            theme.set_intensity(name)
            seen.add(theme.fingerprint(image))
        theme.set_accent_choice(image,120)
        seen.add(theme.fingerprint(image))
        self.assertEqual(len(seen),4)
        self.assertEqual(theme.accent_choice(image),120)
        theme.set_accent_choice(image,None)
        self.assertIsNone(theme.accent_choice(image))
        with self.assertRaises(ValueError):
            theme.set_intensity('forte')
        (self.state/'intensity').write_text('lixo\n')
        (self.state/theme.ACCENTS).write_text('{quebrado')
        self.assertEqual((theme.intensity(),theme.accent_choice(image)),('media',None))

    def test_regenerate_with_scheme_saves_it_or_rolls_it_back(self):
        with patch.object(theme,'regenerate',return_value='matugen 4.2 / scheme-vibrant / dark'), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.assertTrue(self.run_cli('palette','regenerate','--scheme','vibrant','--json')[1]['ok'])
        self.assertEqual(theme.scheme(),'scheme-vibrant')
        with patch.object(theme,'regenerate',return_value='kept-last-palette'), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.run_cli('palette','regenerate','--scheme','expressive','--json')
        self.assertEqual(theme.scheme(),'scheme-vibrant')

    def test_regenerate_with_intensity_saves_it_or_rolls_it_back(self):
        with patch.object(theme,'regenerate',return_value='matugen 4.2 / scheme-neutral / viva / dark'), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.assertTrue(self.run_cli('palette','regenerate','--intensity','viva','--json')[1]['ok'])
        self.assertEqual(theme.intensity(),'viva')
        self.assertEqual(self.run_cli('palette','show','--json')[1]['data']['intensities'],['discreta','media','viva'])
        with patch.object(theme,'regenerate',side_effect=RuntimeError('matugen sumiu')), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.assertFalse(self.run_cli('palette','regenerate','--intensity','discreta','--scheme','vibrant','--json')[1]['ok'])
        self.assertEqual((theme.intensity(),theme.scheme()),('viva','scheme-neutral'))

    def test_restore_brings_back_the_intensity_of_that_palette(self):
        theme.set_intensity('viva')
        (self.state/'palette-b'/'palette.json').write_text(json.dumps({'colors':{'accent':'#222222'},'wallpaper':'/b.png',
            'generator':'matugen 4.2 / scheme-vibrant / dark'}))   # de antes da intensidade: discreta
        def restored():
            (self.state/'current').unlink()
            (self.state/'current').symlink_to('palette-b')
            return 'palette-b'
        with patch.object(theme,'restore_previous',side_effect=restored), patch.object(theme,'sync_greeter'), patch.object(cmd_system.signal,'signal'):
            self.assertTrue(self.run_cli('palette','restore','--json')[1]['ok'])
        self.assertEqual((theme.scheme(),theme.intensity()),('scheme-vibrant','discreta'))


class Profile(Envelope):
    def set_profile(self, name, previous=None):
        (self.state/'profile').write_text(name+'\n')
        if previous:
            (self.state/'previous-profile').write_text(previous+'\n')

    def test_differences_come_from_the_files_that_apply_the_profiles(self):
        rows = {r['setting']:r for r in cmd_system.profile_differences()}
        self.assertEqual(rows['animações do hyprland']['refined'],'sim')
        self.assertEqual(rows['troca de workspace']['minimal'],'instantâneo')
        self.assertRegex(rows['troca de workspace']['refined'],r'^slide \d+ ms$')
        self.assertEqual(rows['noctalia shell.animation.enabled']['minimal'],'não')
        self.assertEqual(rows['login espera as cores']['refined'],f'{theme.GREETER_SETTLE} s')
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
                         {'system':True,'music':False,'games':True,'terminal':True,'devices':True,'send':False,'ai':False})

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
        self.assertEqual([m['id'] for m in given],['system','music','games','terminal','devices','send','ai'])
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
                          ('send',False,False),('ai',False,False)])
        out = self.run_cli('modules','list')[1].splitlines()
        self.assertEqual([line.split() for line in out],[['ligado','sistema','SISTEMA','(obrigatório)'],
                                                         ['ligado','musica','MÚSICA'],['desligado','jogos','JOGOS'],
                                                         ['ligado','terminal','TERMINAL'],['ligado','dispositivos','DISPOSITIVOS'],
                                                         ['desligado','enviar','ENVIAR'],['desligado','ia','IA']])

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
                'ai':'módulo IA desligado · lw modules enable ia'}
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


class Notifications(unittest.TestCase):
    """lw notifications get|set|apply|dnd|receive: quem mostra, não perturbe, markup e histórico."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        env = patch.dict(os.environ,{'HOME':str(self.home),'XDG_CONFIG_HOME':str(self.home/'.config'),
                                     'XDG_STATE_HOME':str(self.home/'state'),'XDG_DATA_HOME':str(self.home/'data')})
        env.start()
        self.addCleanup(env.stop)
        # Nada de Noctalia nem Quickshell de verdade: run anota e responde; o daemon "sobe" no qs -d.
        self.ran, self.pids = [], []
        def run(*args, timeout=5):
            self.ran.append(args)
            if args[:2] == ('qs','-n'):
                self.pids.append(4242)
            out = ''
            if args[:2] == ('qs','list'):
                out = ''.join(f'Process ID: {p}\nConfig path: {notifications.DAEMON}\n' for p in self.pids)
            return subprocess.CompletedProcess(args,0,out,'')
        for target in (patch.object(notifications,'run',run), patch.object(notifications.shutil,'which',return_value='/usr/bin/x'),
                       patch.object(notifications.time,'sleep'), patch.object(notifications.os,'kill',lambda pid,sig: self.pids.remove(pid))):
            target.start()
            self.addCleanup(target.stop)

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(StringIO()):
            code = cli.main([*argv,'--json'])
        return code, json.loads(out.getvalue())

    def receive(self, replaced=False, **note):
        return self.call('notifications','receive',json.dumps(note),*(['--replaced'] if replaced else []))[1]['data']

    def test_starts_with_noctalia_and_set_lw_hands_the_server_over(self):
        data = self.call('notifications','get')[1]['data']
        self.assertEqual((data['daemon'],[c['id'] for c in data['choices']],data['quiet']),('noctalia',['lw','noctalia'],['discord','steam']))
        code, result = self.call('notifications','set','lw')
        self.assertEqual((code,result['ok'],result['data']['changed'],result['data']['running']),(0,True,True,True))
        self.assertEqual((self.home/'.config/lw/config.toml').read_text(),'[system]\nnotifications = "lw"\n')
        self.assertIn('enable_daemon = false',(self.home/'.config/noctalia/rice-avisos.toml').read_text())
        self.assertIn(('noctalia','msg','config-reload'),self.ran)
        self.assertIn(('qs','-n','-d','-p',str(notifications.DAEMON)),self.ran)
        # De novo: nada muda e nada recarrega.
        self.ran.clear()
        self.assertEqual(self.call('notifications','apply')[1]['data']['applied'],[])
        self.assertNotIn(('noctalia','msg','config-reload'),self.ran)
        # De volta ao Noctalia: o daemon do LW para e o Noctalia assume.
        data = self.call('notifications','set','noctalia')[1]['data']
        self.assertEqual((data['daemon'],self.pids),('noctalia',[]))
        self.assertIn('enable_daemon = true',(self.home/'.config/noctalia/rice-avisos.toml').read_text())

    def test_set_refuses_what_it_does_not_know(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(['notifications','set','dunst','--json'])
        self.assertFalse((self.home/'.config').exists())

    def test_body_keeps_only_bold_and_italic(self):
        data = self.receive(app='firefox',summary='Download',urgency=1,
                            body='<b>a.tar.gz</b> &amp; <a href="x">link</a> <u>u</u><br><i>2ª <img src="y">linha')
        self.assertEqual(data['body'],'<b>a.tar.gz</b> &amp; link u<br><i>2ª linha</i>')
        self.assertEqual(self.receive(app='x',summary='s',body='1 < 2 & 3')['body'],'1 &lt; 2 &amp; 3')
        self.assertEqual(self.receive(app='x',summary='s',body='<script>alert(1)</script>')['body'],'alert(1)')

    def test_terminal_marks_quiet_apps_and_dnd(self):
        data = self.receive(app='terminal',summary='✗ make · 48 s (código 2)',urgency=2)
        self.assertEqual((data['show'],data['mark'],data['title'],data['critical']),(True,'✗','make · 48 s (código 2)',True))
        self.assertEqual(self.receive(app='Discord',summary='oi')['show'],False)
        self.call('notifications','set','lw')
        self.assertEqual(self.call('notifications','dnd','toggle')[1]['data']['dnd'],True)
        self.assertEqual(self.receive(app='firefox',summary='oi',urgency=1)['show'],False)
        self.assertEqual(self.receive(app='agenda',summary='Prova',urgency=2)['show'],True)   # crítico passa
        self.assertEqual(self.call('notifications','dnd','off')[1]['data']['dnd'],False)
        # O atalho (Super+Ctrl+N) avisa o novo estado por 2 s, crítico para passar pelo próprio não perturbe.
        self.call('notifications','dnd','toggle','--notify')
        self.assertEqual(self.ran[-1],('notify-send','-a','lw','-u','critical','-t','2000','não perturbe: ligado'))

    def test_history_keeps_the_last_50_and_skips_replacements(self):
        for n in range(55):
            self.receive(app='a',summary=f'n{n}',body=f'<b>{n}</b>',urgency=n % 3)
        self.receive(replaced=True,app='a',summary='troca',body='x')
        rows = [json.loads(l) for l in (self.home/'data/lw/notifications.jsonl').read_text().splitlines()]
        self.assertEqual((len(rows),rows[0]['summary'],rows[-1]['summary'],rows[-1]['body'],rows[-1]['urgency']),
                         (50,'n5','n54','54','low'))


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
        """O que foi rodado, sem as consultas do pacman (-Si/-Q só leem, nunca instalam)."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [c for c in lines if not c.startswith(('pacman -Si', 'pacman -Q'))]

    def deps_of(self, data, module):
        return {d['name']: d for m in data['modules'] if m['id'] == module for d in m['dependencies']}

    def test_batch_lists_every_module_and_joins_everything_in_one_command_per_source(self):
        self.pacman_with()
        code, result = self.lw('modules','batch','--required','system','--pick','cava','--pick','wine')
        self.assertEqual((code,result['ok'],result['action']),(0,True,'modules batch'))
        data = result['data']
        self.assertEqual([m['id'] for m in data['modules']],list(cli.modules.load()[0]))
        self.assertTrue(all({'enabled','required','dependencies'} <= set(m) for m in data['modules']))
        commands = data['install']['commands']
        self.assertEqual(len(commands),1)
        self.assertEqual(commands[0][:4],['sudo','pacman','-S','--needed'])
        for package in ('quickshell','matugen','waypaper','neovim','ttf-jetbrains-mono-nerd','waybar','cava','wine'):
            self.assertIn(package,commands[0])
        self.assertNotIn('wpctl',commands[0])  # opcional de SISTEMA, não pedida
        self.assertEqual(sorted(data['packages']),sorted(commands[0][4:]))
        self.assertEqual(self.calls(),[])

    def test_batch_sends_what_is_not_in_the_repositories_to_one_aur_command(self):
        # O pacman falso não acha matugen nem waypaper (como no Arch puro).
        (self.bin/'pacman').write_text(f'''#!/bin/sh
if [ "$1" = "-Si" ]; then for p in "$@"; do case $p in matugen|waypaper) echo "error: package '$p' was not found" >&2;; esac; done; exit 1; fi
[ "$1" = "-Qq" ] && exit 0
echo "pacman $*" >> {self.log}
''')
        plan = self.lw('modules','batch','--required','system')[1]['data']['install']
        self.assertEqual((plan['aur'],plan['helper']),(['matugen','waypaper'],None))
        self.assertNotIn('matugen',plan['commands'][0])
        self.assertIn('AUR, sem paru nem yay: instale matugen waypaper com um deles',plan['blocked'])
        self.fake('paru')
        code, result = self.lw('modules','batch','--required','system','--pick','cava','--yes')
        self.assertEqual((code,result['ok']),(0,True))
        self.assertEqual([c.split()[0] for c in self.calls()],['sudo','paru'])
        self.assertIn('cava',self.calls()[0].split())
        self.assertEqual(self.calls()[1],'paru -S --needed matugen waypaper')

    def test_batch_without_yes_runs_nothing_and_refuses_unknown_packages(self):
        out = self.lw('modules','batch','--pick','cava',json_out=False)[1]
        self.assertEqual(out.splitlines(),['Vai instalar: cava','sudo pacman -S --needed cava'])
        self.assertEqual(self.calls(),[])
        code, result = self.lw('modules','batch','--pick','nada')
        self.assertEqual((code,result['error']['code']),(1,'invalid'))
        self.assertEqual(self.lw('modules','batch',json_out=False)[1].strip(),'nada a instalar')

    def test_batch_stops_at_the_first_failure(self):
        self.fake('paru')
        (self.bin/'exit-sudo').write_text('1\n')
        code, result = self.lw('modules','batch','--pick','cava','--yes')
        self.assertEqual((code,result['ok']),(1,False))
        self.assertIn('saiu com 1',result['error']['message'])
        self.assertFalse([c for c in self.calls() if c.startswith('paru')])

    def test_vscode_brings_clangd_and_gcc_and_prepare_makes_the_example(self):
        self.lw('editor','set','vscode')
        names = self.deps_of(self.lw('modules','batch')[1]['data'],'system')
        self.assertEqual((names['clangd']['key'],names['g++']['key']),('clang','gcc'))
        (self.home/'.config/user-dirs.dirs').write_text('XDG_DOCUMENTS_DIR="$HOME/Documentos"\n')
        # O code falso diz que não tem a extensão e anota a instalação.
        (self.bin/'code').write_text(f'#!/bin/sh\necho "code $*" >> {self.log}\n')
        (self.bin/'code').chmod(0o755)
        code, result = self.lw('modules','batch','--yes')
        self.assertEqual((code,result['ok']),(0,True))
        data = result['data']['editor']
        folder = self.home/'Documentos/vscode'
        self.assertEqual((data['prepared'],data['folder'],data['extension']),(True,str(folder),'instalada'))
        self.assertEqual(self.calls(),['code --list-extensions',
                                       'code --install-extension llvm-vs-code-extensions.vscode-clangd'])
        tasks = json.loads((folder/'.vscode/tasks.json').read_text())
        build = [t for t in tasks['tasks'] if t['group'] == {'kind':'build','isDefault':True}][0]
        self.assertIn('gcc',build['command'])
        self.assertIn('g++',build['command'])
        settings = json.loads((folder/'.vscode/settings.json').read_text())
        self.assertEqual(settings['[cpp]']['editor.defaultFormatter'],'llvm-vs-code-extensions.vscode-clangd')
        self.assertTrue((folder/'hello.c').is_file() and (folder/'hello.cpp').is_file())
        self.assertIn('Pasta de exemplo do VSCode: ~/Documentos/vscode',self.lw('editor','prepare',json_out=False)[1])
        # As gerais do VSCode não são tocadas.
        self.assertFalse((self.home/'.config/Code - OSS').exists() or (self.home/'.config/Code').exists())

    def test_prepare_keeps_what_exists_and_skips_the_installed_extension(self):
        self.lw('editor','set','vscode')
        mine = self.home/'Documents/vscode/hello.c'
        mine.parent.mkdir(parents=True)
        mine.write_text('meu\n')
        (self.bin/'code').write_text(f'#!/bin/sh\necho "code $*" >> {self.log}\n'
                                     '[ "$1" = --list-extensions ] && echo LLVM-VS-Code-Extensions.vscode-clangd\nexit 0\n')
        (self.bin/'code').chmod(0o755)
        data = self.lw('editor','prepare')[1]['data']
        self.assertEqual(mine.read_text(),'meu\n')
        self.assertNotIn('hello.c',data['created'])
        self.assertEqual(data['extension'],'já estava')
        self.assertEqual(self.calls(),['code --list-extensions'])

    def test_prepare_with_neovim_does_nothing(self):
        code, result = self.lw('editor','prepare')
        self.assertEqual((code,result['data']['prepared']),(0,False))
        self.assertFalse((self.home/'Documents').exists())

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
        self.assertEqual(self.refused('game','edit','x','--title','Y'),'jogo não encontrado: x')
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
        with patch.object(cmd_games.games,'edit',return_value=({'game':{}},[])) as edit:
            self.data('game','edit','a','--title=--T','--cover','/c.png')
            self.data('game','edit','a','--find-cover')
        self.assertEqual([c.args for c in edit.call_args_list],[('a','--T','/c.png',False),('a',None,None,True)])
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

    def test_pick_goes_through_the_envelope(self):
        self.assertIn('nenhum jogo',self.refused('game','pick'))
        gid = self.data('game','add','--exe',str(self.exe),'--title','Um')['added']['id']
        self.assertEqual(self.data('game','pick','--time','short'),
                         {'id':gid,'title':'Um','why':['você ainda não começou'],'time':'short','duo':False,'pool':1,'again':False})
        self.assertTrue(self.data('game','pick','--not',gid)['again'])
        self.assertIn('a dois',self.refused('game','pick','--duo'))
        self.data('game','set',gid,'duo=true')
        self.assertEqual(self.data('game','pick','--duo')['why'],['dá para dois no mesmo PC','você ainda não começou'])
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(['game','pick','--time','ontem'])

    def test_the_saves_go_through_the_envelope(self):
        gid = self.data('game','add','--exe',str(self.exe),'--title','Um')['added']['id']
        folder = self.home/'data/um'
        folder.mkdir(parents=True)
        (folder/'a.sav').write_text('1')
        self.assertEqual(self.data('game','saves',gid),{'dir':None,'folder':str(self.home/'Jogos/Saves/Um'),'keep':10,'copies':[]})
        self.assertEqual([c['dir'] for c in self.data('game','saves-find',gid)['candidates']],[])
        self.assertIn('escolha antes',self.refused('game','saves-copy',gid))
        first = self.data('game','saves-set',gid,str(folder))['copied']
        (folder/'a.sav').write_text('2')
        self.assertTrue(self.data('game','saves-copy',gid)['copied'])
        self.assertEqual(self.data('game','saves-restore',gid,first)['restored'],first)
        self.assertEqual((folder/'a.sav').read_text(),'1')
        self.assertIn('não encontrada',self.refused('game','saves-restore',gid,'x'))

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

    def test_pad_nav_streams_without_envelope(self):
        for effect, code, said in ((lambda: print('{"pad": null}'),0,'{"pad": null}\n'),(BrokenPipeError(),0,''),
                                   (OSError('sumiu'),1,'{"error": "sumiu"}\n')):
            out = StringIO()
            with redirect_stdout(out), patch.object(cmd_games.emulators,'nav',side_effect=effect):
                self.assertEqual(cli.main(['emu','pad-nav']),code)
            self.assertEqual(out.getvalue(),said)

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
        # Instalação em português: a pasta de músicas do xdg-user-dirs é ~/Músicas.
        (self.home/'.config/user-dirs.dirs').write_text('XDG_MUSIC_DIR="$HOME/Músicas"\n')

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

    def test_reads_the_lua_config_formats_of_getoption(self):
        # Hyprland 0.57 (config em Lua): gaps vêm como css ("3 3 3 3") e true/false como bool.
        self.fake('hyprctl','case "$*" in *gaps_in*) echo \'{"option": "general:gaps_in", "css": "3 3 3 3", "set": true}\';; '
                            '*dim_inactive*) echo \'{"option": "decoration:dim_inactive", "bool": true, "set": true}\';; '
                            '*) exit 7;; esac\n')
        data = self.call('term','state')['data']
        self.assertEqual((self.control(data,'hypr.gaps_in')['value'],self.control(data,'hypr.dim_inactive')['value']),(3,True))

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

if __name__ == '__main__':
    unittest.main()
