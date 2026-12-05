#!/usr/bin/env python3
"""Event-driven palette generation and the shared Waypaper/Noctalia bridge."""
# theme.py — o motor de cores do rice. Quando o wallpaper muda (pelo Waypaper, LW ou TUI):
# 1) gera a paleta com o Matugen a partir da imagem;  2) escreve os arquivos de tema de cada programa
# (Kitty, Waybar, Fish, Neovim, Noctalia, yazi, cliamp, bloqueio...) numa pasta "geração" nova;
# 3) troca o link "current" para ela de uma vez e avisa os programas para recarregar.
# A geração anterior fica em "previous" (lw palette restore). Tudo sob a trava generation.lock.
# Estado em ~/.local/state/rice-minimal/theme/.
import argparse
import colorsys
import configparser
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'extras'))
STATE = Path(os.environ.get('RICE_THEME_STATE', Path.home()/'.local/state/rice-minimal/theme'))
WAYPAPER = Path.home()/'.config/waypaper/config.ini'
FALLBACK = dict(background='#111612', foreground='#d9dfd5', accent='#a6b898',
                muted='#929b8d', red='#d6aaa1', green='#a9bc9c', yellow='#c9bd98',
                blue='#9eafb9', magenta='#b6a4b6', cyan='#9fbcb6',
                bar_foreground='#e8ede4', bar_accent='#c9dcc0')

GREETER_SETTLE = 2  # seconds; comfortably longer than Noctalia's palette animation
GREETER_STAGE = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))/'noctalia-greeter-sync'
LOG_LIMIT = 256*1024
TERMINAL_WORST_BACKGROUND = '#3a3a3a'  # dark terminal at 0.85 opacity over a white wallpaper

class CommandError(subprocess.CalledProcessError):
    """O CalledProcessError com a saída na mensagem: o hyprctl sai com 7 e escreve o erro no stdout."""
    def __str__(self):
        out = ((self.stdout or '')+(self.stderr or '')).strip()
        return super().__str__().rstrip('.')+(': '+out.splitlines()[0] if out else '')

def command(args, **kwargs):
    """Roda um comando e devolve a saída; lança erro (com o que ele disse) se falhar (limite de 30 s)."""
    try:
        return subprocess.run([str(a) for a in args], check=True, capture_output=True,
                              text=True, timeout=30, **kwargs).stdout.strip()
    except subprocess.CalledProcessError as exc:
        raise CommandError(exc.returncode, exc.cmd, exc.stdout, exc.stderr) from None

def waypaper_settings():
    """Seção [Settings] do config.ini do Waypaper."""
    cf = configparser.ConfigParser(interpolation=None)
    cf.read(WAYPAPER)
    return cf['Settings'] if cf.has_section('Settings') else {}

def selected_wallpaper():
    """O wallpaper escolhido no Waypaper (se o arquivo existir)."""
    settings = waypaper_settings()
    value = settings.get('wallpaper', '')
    path = Path(value).expanduser() if value else None
    # A relative name (saved by an old `lw wallpaper apply` run inside the folder) is looked up
    # in the Waypaper folder too, so it is found from any working directory.
    if path and not path.is_absolute() and not path.is_file() and settings.get('folder'):
        path = Path(settings['folder']).expanduser()/path
    return path.absolute() if path and path.is_file() else None

def current_wallpaper():
    """O wallpaper na tela agora: o vídeo tocando, o que o Noctalia mostra, ou o do Waypaper como reserva."""
    playing = video_playing()
    if playing:
        return playing
    try:
        path = shown_by_noctalia()
        if path.is_file():
            return path
    except (subprocess.SubprocessError, OSError):
        pass
    return selected_wallpaper()

def shown_by_noctalia():
    """O wallpaper guardado no Noctalia (com vídeo tocando, é o quadro da paleta)."""
    return Path(command(['noctalia', 'msg', 'wallpaper-get'])).expanduser()

def image_file(path):
    """Caminho absoluto de uma imagem de verdade; recusa o resto (vídeo, texto…) com erro claro.

    Lê só o cabeçalho (Pillow). O Noctalia não mostra vídeo: aceitar um .mp4 deixava a tela preta."""
    from PIL import Image, UnidentifiedImageError
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f'Wallpaper não encontrado: {path}')
    try:
        with Image.open(path):
            pass
    except (UnidentifiedImageError, OSError):
        from theme import video
        raise ValueError(f'Não é imagem nem vídeo: {path.name}. O wallpaper precisa ser {video.KINDS}.') from None
    return path

def wallpaper_file(path):
    """Caminho absoluto de uma imagem ou de um vídeo legível (ffprobe); recusa o resto com erro claro."""
    from theme import video
    path = Path(path).expanduser().resolve()
    if path.is_file() and video.is_video(path):
        video.probe(path)
        return path
    return image_file(path)

def on_screen(path):
    """True se o Noctalia já mostra esta imagem, False se mostra outra, None se não deu para saber.

    O Noctalia demorando mais de 2 s ou não respondendo dá None: quem pergunta decide o que fazer
    na dúvida (a animação não roda; a troca acontece). Com vídeo tocando, compara com o vídeo."""
    playing = video_playing()
    if playing:
        return playing == Path(path).expanduser().resolve()
    try:
        shown = subprocess.run(['noctalia','msg','wallpaper-get'], capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not shown:
        return None
    return Path(shown).expanduser().resolve() == Path(path).expanduser().resolve()

def library():
    """Pasta de wallpapers configurada no Waypaper e se a busca é recursiva."""
    settings = waypaper_settings()
    folder = settings.get('folder', '')
    if not folder:
        raise ValueError('O Waypaper não tem pasta de wallpapers configurada')
    path = Path(folder).expanduser()
    recursive = any(settings.get(k, 'false').lower() == 'true'
                    for k in ('subfolders', 'all_subfolders'))
    return path, recursive

IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tif', '.tiff'}

def images(extensions=IMAGE_EXTENSIONS):
    """Todas as imagens da pasta de wallpapers, em ordem alfabética."""
    folder, recursive = library()
    return sorted((p for p in (folder.rglob('*') if recursive else folder.iterdir())
                   if p.is_file() and p.suffix.lower() in extensions), key=lambda p: p.name.casefold())

def wallpapers():
    """Imagens e vídeos da pasta de wallpapers, em ordem alfabética (a tela WALLPAPERS)."""
    from theme import video
    return images(IMAGE_EXTENSIONS | video.EXTENSIONS)

@contextmanager
def locked(timeout=None):
    # Not reentrant: flock on a second descriptor deadlocks the same process.
    """Trava exclusiva do tema (uma mudança por vez). Não chame dentro de outro "with locked()"."""
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE/'generation.lock').open('a') as stream:
        if timeout is None:
            fcntl.flock(stream, fcntl.LOCK_EX)
        else:
            deadline = time.monotonic()+timeout
            while True:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > deadline:
                        raise TimeoutError('Outra troca de tema ainda está rodando') from None
                    time.sleep(.1)
        yield

def log_action(action, status, detail=''):
    # Shared history for the GUI; losing a line must never fail the change itself.
    """Acrescenta uma linha ao histórico actions.jsonl (o painel LOG do LW lê dali)."""
    path = STATE/'actions.jsonl'
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        with path.open('a') as stream:
            stream.write(json.dumps({'time_ns':time.time_ns(),'action':action,'status':status,'detail':str(detail)},ensure_ascii=False)+'\n')
        if path.stat().st_size > LOG_LIMIT:
            temporary = path.with_name('.actions.tmp')
            temporary.write_text('\n'.join(path.read_text().splitlines()[-500:])+'\n')
            os.replace(temporary, path)
    except OSError:
        pass

def read_palette():
    """A paleta publicada atual, ou cores de emergência se não houver."""
    try:
        return json.loads((STATE/'current/palette.json').read_text())
    except (OSError, ValueError):
        return {'colors': FALLBACK.copy(), 'generator': 'static-emergency'}

def rgb(color):
    """"#rrggbb" → (r, g, b) entre 0 e 1; valida o formato."""
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        raise ValueError(f'Cor inválida: {color!r}')
    return tuple(int(color[i:i+2], 16)/255 for i in (1, 3, 5))

def hexcolor(values):
    """(r, g, b) entre 0 e 1 → "#rrggbb"."""
    return '#'+''.join(f'{max(0, min(255, round(v*255))):02x}' for v in values)

def subdued(color, cap=0.23):
    """Mesma cor com saturação limitada (o visual "pouco saturado" do rice)."""
    h, l, s = colorsys.rgb_to_hls(*rgb(color))
    return hexcolor(colorsys.hls_to_rgb(h, l, min(s, cap)))

def vivid(color, saturation=.7, lightness=.72):
    # Keeps the wallpaper's hue but makes it readable as a color in terminal text.
    """Mesma tonalidade, mas viva e clara o bastante para texto colorido no terminal."""
    h, _, s = colorsys.rgb_to_hls(*rgb(color))
    if s < .02:
        return color
    # Blues are darker at equal lightness, so each hue rises only as far as it needs.
    while True:
        candidate = hexcolor(colorsys.hls_to_rgb(h, lightness, saturation))
        if ratio(candidate, TERMINAL_WORST_BACKGROUND) >= 4.5 or lightness >= .9:
            return candidate
        lightness += .01

# Candidatos a destaque (image_candidates), em 0–255 do HSV:
# - "grupo": os maiores grupos de cor por área (saturação > 64, como o image_hue);
# - "vivo": pixels vivos e claros ao mesmo tempo (as luzes, o quimono verde num fundo marrom),
#   com o tom médio pesado pelo brilho²;
# - "suave": uma segunda passada só com a saturação baixa (12% a 25%), que pega o jeans azul
#   de uma foto quase cinza.
# O vivo só precisa de 12° do grupo maior; os outros ficam a 40° de todos os já escolhidos.
# O auto é o vivo quando ele tem força (1% ou mais de pixels vivos); senão, o grupo maior.
VIVO_CROMA = 90
VIVO_BRILHO = 140
VIVO_MINIMO = .005        # o vivo precisa de 0,5% dos pixels para ser candidato
VIVO_DISTANCIA = 12       # e de 12° de distância do grupo maior
# Medido em 52 wallpapers: qzv6rd (quimono) tem 1,85% de vivos e vmjegm (luzes) 8,6%;
# vm63pp e xek3ll, 0,03% e 0,02%. 1% separa com folga dos dois lados.
VIVO_AUTO = .01
SUAVE_SATURACAO = (31, 64)
CANDIDATE_GAP = 4         # faixas de 10°: grupos e suaves ficam a pelo menos 40° dos outros
CANDIDATE_SHARE = .10     # um grupo (ou suave) precisa de 10% do peso da sua passada para entrar
CANDIDATE_LIMIT = 4

def hue_bins(path):
    """Histogramas de tons em 36 faixas de 10° (área colorida, vivos, suaves), mais as somas dos
    tons dos vivos e dos suaves (para o tom médio) e as frações de pixels coloridos e vivos."""
    from PIL import Image
    with Image.open(path) as image:
        image = image.convert('RGB')
        image.thumbnail((160, 160))
        data = image.convert('HSV').tobytes()
    bins, vivo, vivo_hues, suave, suave_hues = [0]*36, [0]*36, [0]*36, [0]*36, [0]*36
    colorful = vivos = 0
    low, high = SUAVE_SATURACAO
    for hue, saturation, value in zip(data[0::3], data[1::3], data[2::3]):
        if saturation > 64 and value > 51:
            colorful += 1
            bins[hue*36//256] += saturation*value
        elif low <= saturation <= high and value > 51:
            suave[hue*36//256] += saturation*value
            suave_hues[hue*36//256] += saturation*value*hue*360/256
        if saturation*value//255 > VIVO_CROMA and value > VIVO_BRILHO:
            vivos += 1
            vivo[hue*36//256] += value*value
            vivo_hues[hue*36//256] += value*value*hue*360/256
    total = max(1, len(data)//3)
    return dict(bins=bins, vivo=vivo, vivo_hues=vivo_hues, suave=suave, suave_hues=suave_hues,
                colorful=colorful/total, vivos=vivos/total)

def smooth(bins, i):
    """Peso de uma faixa somado às duas vizinhas (uma janela de 30°)."""
    return bins[i-1]+bins[i]+bins[(i+1)%36]

def mean_hue(weights, hue_sums, i):
    """Tom médio dos pixels na janela de 30° da faixa i (o centro da faixa erra até 15°)."""
    # Uma vizinha do outro lado de 0°/360° entra com a volta somada (355° vira -5°).
    if not smooth(weights, i):
        return i*10+5
    hues = sum(hue_sums[j%36]+weights[j%36]*(360 if j >= 36 else -360 if j < 0 else 0) for j in (i-1, i, i+1))
    return round(hues/smooth(weights, i))%360

def hue_distance(a, b):
    """Distância entre dois tons em graus, dando a volta no círculo."""
    return min(abs(a-b)%360, 360-abs(a-b)%360)

def image_hue(path):
    # Matugen picks its most suitable color, not the most present one, which can be
    # the opposite of what the image looks like. Weight each pixel by how colorful it is.
    """O tom do auto: o vivo quando ele tem força (o que chama atenção), senão o grupo com mais área."""
    found = hue_bins(path)
    auto = auto_candidate(found, candidates_of(found))
    if auto is None:   # imagem sem cor nenhuma: o mesmo tom de sempre
        top = max(range(36), key=lambda i: smooth(found['bins'], i))
        return {'hue':top*10+5, 'colorful':round(found['colorful'], 3), 'source':'grupo'}
    return {'hue':auto['hue'], 'colorful':round(found['colorful'], 3), 'source':auto['kind']}

def auto_candidate(found, candidates):
    """O candidato que o auto usa: o vivo com 1% ou mais de pixels vivos, senão o grupo maior."""
    if found['vivos'] >= VIVO_AUTO:
        vivid = next((c for c in candidates if c['kind'] == 'vivo'), None)
        if vivid:
            return vivid
    return next((c for c in candidates if c['kind'] == 'grupo'), None)

def image_candidates(path):
    """Até 4 tons para o destaque: primeiro o do auto (image_hue), depois os outros na ordem do candidates_of."""
    found = hue_bins(path)
    candidates = candidates_of(found)
    auto = auto_candidate(found, candidates)
    if auto is not None:
        candidates.remove(auto)
        candidates.insert(0, auto)
    return candidates[:CANDIDATE_LIMIT]

def candidates_of(found):
    """Os tons candidatos do hue_bins, nesta ordem: o grupo maior, o vivo, os outros grupos e os suaves."""
    bins, vivo, suave = found['bins'], found['vivo'], found['suave']
    total, total_suave = sum(bins), sum(suave)
    if not (total or total_suave):
        return []
    picked = []   # (tom, tipo, fatia)
    def far(hue, kinds, gap):
        """True se o tom está a pelo menos gap graus dos já escolhidos destes tipos."""
        return all(hue_distance(hue, h) >= gap for h, kind, _ in picked if kind in kinds)
    order = sorted(range(36), key=lambda i: -smooth(bins, i))   # estável: o primeiro é o grupo maior
    if total:
        picked.append((order[0]*10+5, 'grupo', smooth(bins, order[0])/total))
    if found['vivos'] >= VIVO_MINIMO:
        top = max(range(36), key=lambda i: smooth(vivo, i))
        hue = mean_hue(vivo, found['vivo_hues'], top)
        if far(hue, ('grupo',), VIVO_DISTANCIA):
            picked.append((hue, 'vivo', smooth(bins, top)/total if total else 0))
    for i in order[1:] if total else []:
        if smooth(bins, i)/total >= CANDIDATE_SHARE and far(i*10+5, ('grupo', 'vivo'), CANDIDATE_GAP*10):
            picked.append((i*10+5, 'grupo', smooth(bins, i)/total))
    for i in sorted(range(36), key=lambda i: -smooth(suave, i)) if total_suave else []:
        if smooth(suave, i)/total_suave < CANDIDATE_SHARE:
            break   # em ordem decrescente: daqui para frente nenhuma tem peso
        hue = mean_hue(suave, found['suave_hues'], i)
        if far(hue, ('grupo', 'vivo', 'suave'), CANDIDATE_GAP*10):
            picked.append((hue, 'suave', smooth(suave, i)/total_suave))
    return [{'hue':hue, 'kind':kind, 'share':round(share, 2)} for hue, kind, share in picked]

# Saturação do destaque conforme a fração de pixels coloridos: suave numa imagem quase cinza,
# vivo numa colorida, numa curva contínua entre os dois (sem degrau).
ACCENT_SUAVE = (.05, .30)   # até 5% de pixels coloridos: saturação 0,30
ACCENT_VIVO = (.20, .70)    # a partir de 20%: saturação 0,70

def accent_saturation(colorful):
    """Saturação do destaque para uma imagem com essa fração de pixels coloridos."""
    (x0, y0), (x1, y1) = ACCENT_SUAVE, ACCENT_VIVO
    t = min(1, max(0, (colorful-x0)/(x1-x0)))
    return y0+(y1-y0)*t*t*(3-2*t)

def terminal_accent(palette):
    """A cor de destaque viva (terminal, LW, Waybar, Noctalia) a partir da tonalidade do wallpaper."""
    info = palette.get('terminal') or {}
    hue = info.get('hue')
    if hue is None:
        hue = colorsys.rgb_to_hls(*rgb(palette['colors']['accent']))[0]*360
    hue = float(hue)%360
    # Commands must not read as errors, so hues next to red move to the closest side.
    if hue >= 345 or hue < 3:
        hue = 340
    elif hue < 25:
        hue = 25
    # A nearly gray image has no real hue to amplify.
    saturation = accent_saturation(info.get('colorful', 1))
    return vivid(hexcolor(colorsys.hls_to_rgb(hue/360, .6, .6)), saturation)

def terminal_colors(palette):
    # The vivid set: terminal text, LW, Waybar tints and Noctalia's accents.
    """O conjunto de cores vivas usadas no texto do terminal e nos destaques."""
    c = palette['colors']
    return {**{k:vivid(c[k]) for k in ('green','yellow','blue','magenta','cyan')},
            'accent':terminal_accent(palette), 'red':vivid('#ff4040', .95, .68)}

def sgr(color):
    """Cor → código de escape ANSI de 24 bits (para o fish/fzf)."""
    return '38;2;'+';'.join(str(round(x*255)) for x in rgb(color))

def luminance(color):
    """Luminância relativa (fórmula do WCAG) — base do cálculo de contraste."""
    values = [v/12.92 if v <= 0.04045 else ((v+0.055)/1.055)**2.4 for v in rgb(color)]
    return sum(v*w for v, w in zip(values, (.2126, .7152, .0722)))

def ratio(a, b):
    """Contraste entre duas cores (1 a 21; 4.5 é o mínimo bom para texto)."""
    x, y = sorted((luminance(a), luminance(b)))
    return (y+.05)/(x+.05)

def mix(a, b, amount):
    """Mistura duas cores (amount 0 = só a primeira, 1 = só a segunda)."""
    return hexcolor(x*(1-amount)+y*amount for x, y in zip(rgb(a), rgb(b)))

def bar_contrast(path, colors, size=(1920, 1080), tints=None):
    """Sample the visible top strip after cover scaling; never poll the screen."""
    from PIL import Image, ImageOps
    with Image.open(path) as image:
        # Small target preserves the same crop and avoids a full desktop-sized allocation.
        width = 384
        height = max(1, round(width*size[1]/size[0]))
        cover = ImageOps.fit(image.convert('RGB'), (width, height))
        strip = cover.crop((0, 0, width, max(1, round(height*28/size[1]))))
        samples = [hexcolor(v/255 for v in pixel) for pixel in strip.get_flattened_data()]
    values = [luminance(sample) for sample in samples]
    def scorer(region):
        """Cria a função que mede o contraste de uma cor contra a faixa amostrada."""
        def score(color):
            lum = luminance(color)
            contrasts = sorted((max(lum,v)+.05)/(min(lum,v)+.05) for v in region)
            return contrasts[len(contrasts)//10]
        return score
    score = scorer(values)
    light = subdued(colors['foreground'])
    dark = colors['background']
    # Intermediate neutral tones also help images containing both bright and dark areas.
    h, _, _ = colorsys.rgb_to_hls(*rgb(colors['accent']))
    candidates = [light,dark,'#f2f4ee','#101510'] + [
        hexcolor(colorsys.hls_to_rgb(h,l/100,.08)) for l in range(0,101,4)]
    tints = tints or {}
    def choose(scoring, tint=None):
        """Escolhe a cor de texto da barra mais legível, mantendo a tonalidade do wallpaper se der."""
        foreground = max(candidates, key=scoring)
        accent = tint or subdued(colors['accent'])
        # Retain the wallpaper hue as far as the sampled background allows.
        for amount in (0,.2,.4,.6,.8,1):
            candidate = mix(accent,foreground,amount)
            if scoring(candidate) >= min(4.5, scoring(foreground)):
                return foreground,candidate
        return foreground,foreground
    foreground,accent = choose(score)
    colors.update(bar_foreground=foreground, bar_accent=accent)
    # Estimate module positions from the preserved layout and 13px monospace font.
    # This avoids choosing dark text for the bright left side and losing it on a dark right side.
    screen_width = size[0]
    edge = screen_width
    regions = {}
    metrics = {}
    for name,module_width in (('clock',50),('volume',80),('memory',80),('cpu',72)):
        regions[name] = (max(0,edge-module_width),edge)
        edge -= module_width+8
    workspace_width = 100
    try:
        workspaces = json.loads(command(['hyprctl','-j','workspaces']))
        workspace_width = max(37,min(400,len(workspaces)*37))
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    regions['workspace'] = (0,workspace_width)
    regions['window'] = (workspace_width+8,min(workspace_width+400,screen_width))
    for name,(left,right) in regions.items():
        x0 = max(0,min(width-1,round(left*width/screen_width)))
        x1 = max(x0+1,min(width,round(right*width/screen_width)))
        pixels = [luminance(hexcolor(v/255 for v in p)) for p in strip.crop((x0,0,x1,strip.height)).get_flattened_data()]
        regional = scorer(pixels)
        fg,ac = choose(regional, tints.get(name))
        # Each module keeps its own hue, darkened or lightened only as far as legibility needs.
        colors['bar_'+name] = ac if name == 'clock' or (name in tints and name != 'workspace') else fg
        if name == 'workspace':
            colors['bar_accent'] = ac
        metrics[name] = round(regional(colors['bar_'+name]),2)
    return {'text_contrast_p10': round(score(foreground), 2),
            'accent_contrast_p10': round(score(accent), 2), 'modules_p10':metrics,
            'sample': 'top 28px, cover, estimated module bounds, focused monitor'}

def monitor_size():
    """Tamanho lógico do monitor em foco (para recortar a faixa da barra igual à tela)."""
    try:
        monitors = json.loads(command(['hyprctl', '-j', 'monitors']))
        monitor = next((m for m in monitors if m.get('focused')), monitors[0])
        scale = monitor.get('scale', 1)
        return round(monitor['width']/scale), round(monitor['height']/scale)
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        return 1920, 1080

# Matugen schemes offered by the GUI; the choice is kept in STATE/scheme.
SCHEMES = ('scheme-neutral', 'scheme-tonal-spot', 'scheme-vibrant', 'scheme-expressive')

def scheme():
    """Esquema do Matugen escolhido (neutral, tonal-spot, vibrant, expressive)."""
    try:
        value = (STATE/'scheme').read_text().strip()
        return value if value in SCHEMES else SCHEMES[0]
    except OSError:
        return SCHEMES[0]

def set_scheme(value):
    """Grava o esquema do Matugen escolhido."""
    if value not in SCHEMES:
        raise ValueError('Esquema desconhecido: '+value)
    temporary = STATE/'.scheme.tmp'
    temporary.write_text(value+'\n')
    temporary.replace(STATE/'scheme')

# Intensidade das cores: o limite de saturação das cores do Matugen. Guardada em STATE/intensity,
# como o esquema; o terminal e a Waybar continuam com contraste de 4,5:1 em qualquer uma.
INTENSITIES = {'discreta': .23, 'media': .45, 'viva': .70}
DEFAULT_INTENSITY = 'media'

def intensity():
    """Intensidade escolhida (discreta, media, viva)."""
    try:
        value = (STATE/'intensity').read_text().strip()
        return value if value in INTENSITIES else DEFAULT_INTENSITY
    except OSError:
        return DEFAULT_INTENSITY

def set_intensity(value):
    """Grava a intensidade escolhida."""
    if value not in INTENSITIES:
        raise ValueError('Intensidade desconhecida: '+value)
    STATE.mkdir(parents=True, exist_ok=True)
    temporary = STATE/'.intensity.tmp'
    temporary.write_text(value+'\n')
    temporary.replace(STATE/'intensity')

# Destaque escolhido por wallpaper: {caminho real: tom em graus}; sem entrada é "auto" (image_hue).
ACCENTS = 'accents.json'

def accent_choices():
    """Todas as escolhas de destaque guardadas (vazio se o arquivo faltar ou estiver corrompido)."""
    try:
        data = json.loads((STATE/ACCENTS).read_text())
    except (OSError, ValueError):
        return {}
    return {k:int(v)%360 for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}

def accent_choice(path):
    """Tom de destaque escolhido para o wallpaper, ou None (auto)."""
    return accent_choices().get(str(Path(path).resolve()))

def set_accent_choice(path, hue):
    """Guarda (ou, com None, apaga) o tom de destaque de um wallpaper; escrita atômica."""
    choices = accent_choices()
    key = str(Path(path).resolve())
    if hue is None:
        choices.pop(key, None)
    else:
        choices[key] = int(hue)%360
    save_choices(ACCENTS, choices)

def save_choices(name, choices):
    """Grava um arquivo de escolhas por wallpaper (accents.json, frames.json) de forma atômica."""
    STATE.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=STATE, prefix='.'+Path(name).stem+'-', suffix='.tmp')
    try:
        with os.fdopen(handle, 'w') as out:
            json.dump(choices, out, indent=2, ensure_ascii=False)
        os.replace(temporary, STATE/name)
    finally:
        Path(temporary).unlink(missing_ok=True)

# Quadro da paleta de cada vídeo: {caminho real: segundo}; sem entrada é "auto" (o meio do vídeo).
FRAMES = 'frames.json'

def frame_choices():
    """Todos os quadros escolhidos (vazio se o arquivo faltar ou estiver corrompido)."""
    try:
        data = json.loads((STATE/FRAMES).read_text())
    except (OSError, ValueError):
        return {}
    return {k:float(v) for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}

def frame_choice(path):
    """Segundo escolhido para o quadro da paleta do vídeo, ou None (auto)."""
    return frame_choices().get(str(Path(path).resolve()))

def set_frame_choice(path, at):
    """Guarda (ou, com None, apaga) o segundo do quadro da paleta de um vídeo; escrita atômica."""
    choices = frame_choices()
    key = str(Path(path).resolve())
    if at is None:
        choices.pop(key, None)
    else:
        choices[key] = float(at)
    save_choices(FRAMES, choices)

def frame_seconds(path):
    """O segundo do quadro da paleta: o escolhido, ou o meio do vídeo."""
    from theme import video
    return video.seconds(frame_choice(path), video.probe(path)['duration'])

def palette_image(path):
    """A imagem de onde saem paleta, destaque e desenho: a própria imagem, ou o quadro PNG do vídeo."""
    from theme import video
    path = Path(path)
    if not video.is_video(path):
        return path
    return video.frame(path, frame_seconds(path), monitor_size())

def still_image(path):
    """A imagem estável de um wallpaper: a própria imagem, ou uma cópia do quadro do vídeo fora do cache.

    O bloqueio, o greeter e o Noctalia guardam o caminho; limpar ~/.cache não pode deixá-los sem
    imagem. A cópia fica em STATE/stills/, uma por vídeo e quadro (o nome é o do PNG do cache)."""
    from theme import video
    path = Path(path)
    if not video.is_video(path):
        return path
    frame = palette_image(path)
    target = STATE/'stills'/frame.name
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f'.{target.name}-{time.time_ns()}')
        shutil.copyfile(frame, temporary)
        os.replace(temporary, target)
    return target

def with_still(palette):
    """A paleta com "still" (a imagem estável do bloqueio) quando o wallpaper é vídeo; imagem fica igual."""
    from theme import video
    wallpaper = palette.get('wallpaper')
    if not wallpaper or not Path(wallpaper).is_file() or not video.is_video(wallpaper):
        return palette
    still = palette.get('still')
    if still and Path(still).is_file():
        return palette
    return dict(palette, still=str(still_image(wallpaper)))

def lock_image(palette):
    """O que o bloqueio mostra: o quadro estável de um vídeo, ou o próprio wallpaper."""
    return palette.get('still') or palette.get('wallpaper', '')

def fingerprint(path):
    """Identidade de wallpaper+esquema+intensidade+destaque: se não mudou, a paleta em cache é reaproveitada."""
    stat = path.stat()
    # Discreta + auto keeps the shortest tag (neutral-v6), like before intensity and choices existed.
    parts = [scheme()]
    if intensity() != 'discreta':
        parts.append(intensity())
    choice = accent_choice(path)
    if choice is not None:
        parts.append(f'hue{choice}')
    from theme import video
    if video.is_video(path):   # o quadro da paleta faz parte da identidade de um vídeo
        parts.append(f'f{round(frame_seconds(path)*1000)}')
    # v6: o auto usa o tom vivo quando ele tem força (gera de novo uma vez).
    tag = '-'.join(parts)+'-v6'
    if tag == SCHEMES[0]+'-v6':
        tag = 'neutral-v6'
    return hashlib.sha256(f'{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}:{tag}'.encode()).hexdigest()

def generate(path):
    """Roda o Matugen na imagem (ou no quadro da paleta do vídeo) e monta a paleta escura do rice."""
    source = palette_image(path)
    raw = command(['matugen', 'image', source, '--config', ROOT/'extras/theme/matugen.toml',
                   '--dry-run', '--json', 'hex', '--mode', 'dark',
                   '--type', scheme(), '--source-color-index', '0', '--quiet'])
    data = json.loads(raw)['colors']
    cap = INTENSITIES[intensity()]
    def color(name):
        """Uma cor do Matugen, já com a saturação limitada."""
        return subdued(data[name]['dark']['color'], cap)
    colors = dict(background=color('background'), foreground=color('on_surface'),
                  accent=color('primary'), muted=color('outline'), red=color('error'),
                  green=color('secondary'), yellow=color('tertiary'),
                  blue=color('primary'), magenta=color('tertiary'), cyan=color('secondary'))
    # ANSI hues stay distinguishable, with a subtle bias toward the wallpaper accent.
    for key in ('red', 'green', 'yellow', 'blue', 'magenta', 'cyan'):
        colors[key] = subdued(mix(FALLBACK[key], colors['accent'], .18), cap+.02)
    if ratio(colors['foreground'], colors['background']) < 7:
        colors['foreground'] = '#e5e9df'
    terminal = image_hue(source)
    # O destaque: o tom escolhido para este wallpaper, ou o do auto (o mais presente).
    choice = accent_choice(path)
    terminal.update(auto=terminal['hue'], choice=choice, candidates=image_candidates(source))
    if choice is not None:
        terminal['hue'] = choice
    accent = terminal_accent({'colors':colors,'terminal':terminal})
    tints = {'workspace':accent, 'clock':accent, 'cpu':vivid(colors['green']),
             'memory':vivid(colors['yellow']), 'volume':vivid(colors['cyan'])}
    contrast = bar_contrast(source, colors, monitor_size(), tints)
    return dict(colors=colors, terminal=terminal, wallpaper=str(path.resolve()), fingerprint=fingerprint(path),
                generator=f'matugen 4.2 / {scheme()} / {intensity()} / dark', contrast=contrast,
                created_ns=time.time_ns())

def current_profile():
    """Perfil atual: minimal ou refined."""
    try:
        profile = (STATE/'profile').read_text().strip()
        return profile if profile in ('minimal', 'refined') else 'minimal'
    except OSError:
        return 'minimal'

def render(palette):
    """Escreve o conteúdo de todos os arquivos de tema (Kitty, Waybar, Hyprland, fish, nvim, Noctalia...)."""
    c = palette['colors']
    for value in c.values():
        rgb(value)
    ansi = [c['background'], c['red'], c['green'], c['yellow'], c['blue'], c['magenta'], c['cyan'], c['foreground'],
            c['muted']] + [mix(c[k], c['foreground'], .2) for k in ('red','green','yellow','blue','magenta','cyan')] + [c['foreground']]
    v = terminal_colors(palette)
    terminal = [c['background'], v['red'], v['green'], v['yellow'], v['blue'], v['magenta'], v['cyan'], c['foreground'],
                c['muted']] + [mix(v[k], '#ffffff', .2) for k in ('red','green','yellow','blue','magenta','cyan')] + [c['foreground']]
    # Same colors as Kitty, in the format pywal.nvim sources from ~/.cache/wal.
    wal = '" LW: terminal colors for pywal.nvim.\n' + ''.join(
        f"let g:{key} = '{value}'\n" for key,value in
        [('background',c['background']),('foreground',c['foreground']),('cursor',v['accent'])]
        + [(f'color{i}',value) for i,value in enumerate(terminal)])
    # cliamp theme: same vivid terminal colors; no bg keeps Kitty's transparency.
    cliamp = '# LW: generated on every palette change.\n' + ''.join(
        f'{key} = "{value}"\n' for key,value in (('accent',v['accent']),('bright_fg',c['foreground']),
        ('fg',c['muted']),('green',v['green']),('yellow',v['yellow']),('red',v['red'])))
    # yazi: its default theme already uses ANSI colors; only the fixed blues change.
    a, bg, muted = v['accent'], c['background'], c['muted']
    yazi = f'''# LW: generated on every palette change; edits are overwritten.
[mgr]
cwd = {{ fg = "{a}" }}
border_style = {{ fg = "{muted}" }}

[tabs]
active = {{ fg = "{a}", bold = true }}
inactive = {{ fg = "{muted}" }}

[mode]
normal_main = {{ fg = "{bg}", bg = "{a}", bold = true }}
normal_alt = {{ fg = "{a}" }}

[indicator]
current = {{ fg = "{bg}", bg = "{a}" }}
parent = {{ fg = "{a}", bold = true }}

# filetype has no prepend: the full preset list (yazi 26.9.1), only the folder color changes.
[filetype]
rules = [
\t{{ mime = "**/image/*", fg = "yellow" }},
\t{{ mime = "**/{{audio,video}}/*", fg = "magenta" }},
\t{{ mime = "**/application/{{zip,rar,7z*,tar,gzip,xz,zstd,bzip*,lzma,compress,archive,cpio,arj,xar,ms-cab*}}", fg = "red" }},
\t{{ mime = "**/application/{{pdf,doc,rtf}}", fg = "cyan" }},
\t{{ mime = "vfs/{{absent,stale}}", fg = "gray" }},
\t{{ url = "*", is = "orphan", bg = "red" }},
\t{{ url = "*", is = "exec", fg = "green" }},
\t{{ url = "*", is = "dummy", bg = "red" }},
\t{{ url = "*/", is = "dummy", bg = "red" }},
\t{{ url = "*/", fg = "{a}" }},
]

[icon]
prepend_conds = [
\t{{ if = "dir & hovered", text = "\ue5fe", fg = "{bg}" }},
\t{{ if = "dir", text = "\ue5ff", fg = "{a}" }},
]
'''
    kitty = '\n'.join(f'{k} {v}' for k,v in {
        'background':c['background'], 'foreground':c['foreground'], 'cursor':c['accent'],
        'cursor_text_color':c['background'], 'selection_background':c['accent'],
        'selection_foreground':c['background'], **{f'color{i}':value for i,value in enumerate(terminal)}}.items())+'\n'
    css = f"@define-color rice_text {c['bar_foreground']};\n@define-color rice_accent {c['bar_accent']};\n"
    # No single color can stay readable on a mixed strip, so a halo steps in only then.
    measured = (palette.get('contrast') or {}).get('modules_p10',{})
    for name in ('workspace','cpu','memory','volume','clock'):
        halo = '#000000' if luminance(c.get('bar_'+name,c['foreground'])) > .4 else '#ffffff'
        css += f"@define-color rice_{name}_halo {'transparent' if measured.get(name,99) >= 4.5 else halo};\n"
    for name in ('workspace','window','cpu','memory','volume','clock'):
        css += f"@define-color rice_{name} {c.get('bar_'+name,c['bar_foreground'])};\n"
    css += f"@define-color rice_urgent {c['red']};\n"
    refined = current_profile() == 'refined'
    accent = c['accent']
    ink = max((c['background'], c['foreground']), key=lambda v: ratio(v, accent))
    css += '@define-color rice_active_bg transparent;\n'
    css += f"@define-color rice_active_fg {c['bar_accent']};\n"
    css += '@define-color rice_active_border transparent;\n'
    duration = '150ms' if refined else '0ms'
    profile_css = '#workspaces button { transition: background-color '+duration+' ease, color '+duration+' ease, border-color '+duration+' ease; }\n'
    hypr = ('hl.config({ general = { border_size = 1, col = { active_border = "rgba('+c['accent'][1:]+'ff)", '
            'inactive_border = "rgba('+c['muted'][1:]+'ff)" } } })\n')
    types = {'di':'1;'+sgr(v['accent']), 'ln':sgr(v['cyan']), 'ex':'1;'+sgr(v['green']), 'or':sgr(v['red']),
              'so':sgr(v['magenta']), 'pi':sgr(v['yellow']), 'bd':sgr(v['yellow']), 'cd':sgr(v['yellow'])}
    kinds = {'im':sgr(v['magenta']), 'vi':sgr(v['magenta']), 'mu':sgr(v['cyan']), 'lo':sgr(v['cyan']),
             'do':sgr(v['yellow']), 'co':sgr(v['red']), 'sc':sgr(v['blue'])}
    listing = lambda values: ':'.join(f'{key}={value}' for key,value in values.items())
    fish = '\n'.join(f"set -g {key} {value.lstrip('#')}" for key,value in {
        'rice_prompt_color':v['accent'], 'rice_error_color':v['red'],
        'fish_color_normal':c['foreground'], 'fish_color_command':v['accent'], 'fish_color_keyword':v['magenta'],
        'fish_color_param':c['foreground'], 'fish_color_option':v['cyan'], 'fish_color_quote':v['green'],
        'fish_color_error':v['red']+' --bold --underline', 'fish_color_comment':c['muted'],
        'fish_color_operator':v['cyan'], 'fish_color_redirection':v['magenta'], 'fish_color_end':v['magenta'],
        'fish_color_escape':v['yellow'], 'fish_color_autosuggestion':c['muted'],
        'fish_color_search_match':v['yellow']}.items())+'\n'
    fish += f"set -gx LS_COLORS '{listing(types)}'\nset -gx EZA_COLORS '{listing({**types,**kinds})}'\n"
    # bat (and man, through MANPAGER) uses the terminal ANSI colors; fzf gets the same
    # palette, a transparent background and plain ASCII marks.
    fzf = (f"--color=bg:-1,bg+:-1,gutter:-1,fg:{c['foreground']},fg+:{c['foreground']},hl:{v['accent']},hl+:{v['accent']},"
           f"info:{c['muted']},prompt:{v['accent']},pointer:{v['accent']},marker:{v['green']},spinner:{v['accent']},"
           f"header:{c['muted']},border:{c['muted']},separator:{c['muted']},scrollbar:{c['muted']} "
           # Quoted: an unquoted > breaks how fzf reads the options after it.
           "--pointer='>' --marker='*' --prompt='> ' --gutter=' ' --separator=- --no-scrollbar")
    fish += f'set -gx BAT_THEME ansi\nset -gx FZF_DEFAULT_OPTS "{fzf}"\nset -g rice_accent_sgr \'{sgr(v["accent"])}\'\n'
    # Noctalia's panels, launcher and widgets use the same vivid accent as LW, Kitty and the
    # Waybar (the subdued Matugen colors made them look grey next to everything else).
    noctalia = {'dark': {
        'mPrimary':v['accent'], 'mOnPrimary':c['background'],
        'mSecondary':v['accent'], 'mOnSecondary':c['background'],
        'mTertiary':v['cyan'], 'mOnTertiary':c['background'],
        'mError':v['red'], 'mOnError':c['background'],
        'mSurface':c['background'], 'mOnSurface':c['foreground'],
        'mSurfaceVariant':mix(c['background'], c['foreground'], .07),
        'mOnSurfaceVariant':c['muted'], 'mOutline':c['muted'],
        'mShadow':c['background'], 'mHover':v['accent'], 'mOnHover':c['background'],
    }}
    names = ('black','red','green','yellow','blue','magenta','cyan','white')
    noctalia['dark']['terminal'] = {
        'normal':dict(zip(names,ansi[:8])), 'bright':dict(zip(names,ansi[8:])),
        'background':c['background'], 'foreground':c['foreground'],
        'cursor':c['accent'], 'cursorText':c['background'],
        'selectionBg':c['accent'], 'selectionFg':c['background'],
    }
    import lockscreen
    lock_theme = lockscreen.render(palette, current_profile())
    return {'lockscreen.toml':lock_theme, 'noctalia.json':json.dumps(noctalia,indent=2)+'\n', 'kitty.conf':kitty, 'colors.css':css, 'profile.css':profile_css, 'hyprland.lua':hypr, 'colors.fish':fish,
            'colors-wal.vim':wal, 'cliamp.toml':cliamp, 'yazi-theme.toml':yazi, 'palette.json':json.dumps(palette,indent=2)+'\n'}

def link(name, target):
    """Troca um link simbólico (current/previous) de forma atômica."""
    temporary = STATE/f'.{name}-{time.time_ns()}'
    temporary.symlink_to(target)
    os.replace(temporary, STATE/name)

def prune(keep, limit=20):
    # Generations are cheap to rebuild; keep the newest ones and whatever is in use.
    """Apaga gerações antigas (mantém as 20 mais novas e as que estão em uso)."""
    keep = {path for path in keep if path} | {(STATE/'previous').resolve()}
    folders = [p for p in STATE.glob('palette-*') if p.is_dir()]
    # Empty folders are failed publishes; they must not take one of the kept places.
    empty = [p for p in folders if not any(p.iterdir())]
    generations = sorted((p for p in folders if p not in empty), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in generations[limit:] + empty:
        if path.resolve() not in keep:
            shutil.rmtree(path, ignore_errors=True)

def publish(palette):
    """Cria uma geração nova com os arquivos, valida e aponta "current" para ela."""
    # Um vídeo vira, para o bloqueio, o quadro estável (inclusive numa paleta antiga, sem "still").
    palette = with_still(palette)
    folder = Path(tempfile.mkdtemp(prefix='palette-', dir=STATE))
    for name, content in render(palette).items():
        (folder/name).write_text(content)
    command(['luac', '-p', folder/'hyprland.lua'])
    command(['fish', '-n', folder/'colors.fish'])
    # GTK's real CSS parser validates before any running bar can read the file.
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    Gtk.CssProvider().load_from_data((folder/'colors.css').read_bytes())
    previous = (STATE/'current').resolve() if (STATE/'current').exists() else None
    prune(keep={folder.resolve(), previous})
    if previous:
        # Profile and lock changes republish the same colors; keep the real previous palette.
        try:
            same = json.loads((previous/'palette.json').read_text()).get('colors') == palette.get('colors')
        except (OSError, ValueError):
            same = False
        if not same:
            link('previous', previous.name)
    link('current', folder.name)
    return previous

def reload_components():
    """Avisa os programas para recarregar as cores (kitty, waybar, Noctalia, hyprland...)."""
    warnings = []
    if (STATE/'lock-enabled').exists():
        import lockscreen
        lockscreen.validate()
        lockscreen.atomic(Path.home()/'.config/noctalia/rice-lock.toml', (STATE/'current/lockscreen.toml').read_text())
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        command(['hyprctl', 'eval', (STATE/'current/hyprland.lua').read_text()])
    if (Path.home()/'.config/noctalia/palettes/RiceMinimal.json').exists():
        target = Path.home()/'.config/noctalia/palettes/RiceMinimal.json'
        temporary = target.with_name('.RiceMinimal.json.tmp')
        temporary.write_text((STATE/'current/noctalia.json').read_text())
        os.replace(temporary, target)
        command(['noctalia', 'msg', 'config-reload'])
    # Terminal apps that read a theme file: Neovim (pywal.nvim), cliamp and yazi.
    for name, target in (('colors-wal.vim', Path.home()/'.cache/wal/colors-wal.vim'),
                         ('cliamp.toml', Path.home()/'.config/cliamp/themes/rice.toml'),
                         ('yazi-theme.toml', Path.home()/'.config/yazi/theme.toml')):
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name('.'+target.name+'.tmp')
        temporary.write_text((STATE/'current'/name).read_text())
        os.replace(temporary, target)
    for app, sig in (('kitty', signal.SIGUSR1), ('waybar', signal.SIGUSR2)):
        try:
            pids = command(['pgrep', '-u', str(os.getuid()), '-x', app]).split()
        except subprocess.CalledProcessError:
            continue
        for pid in pids:
            try:
                os.kill(int(pid), sig)
            except ProcessLookupError:
                pass
            except OSError as exc:
                warnings.append(f'{app}: {exc}')
    return warnings

def activate(palette, reload=True):
    """Publica a paleta e recarrega; se a recarga falhar, volta para a geração anterior."""
    previous = publish(palette)
    if reload:
        try:
            warnings = reload_components()
        except Exception:
            if previous:
                link('current', previous.name)
                reload_components()
            raise
        return warnings
    return []

def sync_lock(chosen):
    """O bloqueio mostra o wallpaper aplicado, mesmo quando a paleta não foi gerada de novo.

    Com a paleta em cache ou mantida (o gerador falhou), a geração atual pode apontar outro
    wallpaper: republica as mesmas cores com o novo. A impressão digital fica a antiga, então o
    próximo apply desse wallpaper tenta gerar a paleta outra vez. True se republicou."""
    if not (STATE/'current/palette.json').is_file():
        return False
    expected = Path(still_image(chosen)).resolve()
    try:
        shown = tomllib.loads((STATE/'current/lockscreen.toml').read_text())['lockscreen']['wallpaper']
        if Path(shown).resolve() == expected:
            return False
    except (OSError, ValueError, KeyError):
        pass
    palette = dict(read_palette(), wallpaper=str(Path(chosen).resolve()))
    palette.pop('still', None)
    activate(palette)
    log_action('lock', 'OK', f'bloqueio com {expected.name}')
    return True

def save_status(**values):
    """Grava o status.json (resultado da última mudança)."""
    temporary = STATE/f'.status-{time.time_ns()}'
    temporary.write_text(json.dumps(values, indent=2)+'\n')
    os.replace(temporary, STATE/'status.json')

def regenerate(path=None, force=False, reload=True):
    """Gera a paleta para o wallpaper (usa o cache se nada mudou, a não ser com force)."""
    path = path or current_wallpaper()
    if path is None:
        raise ValueError('Nenhum wallpaper legível encontrado')
    if not force and read_palette().get('fingerprint') == fingerprint(path):
        save_status(result='cached', wallpaper=str(path), time_ns=time.time_ns())
        return 'cached'
    try:
        palette = generate(path)
    except Exception as exc:
        error = getattr(exc, 'stderr', None) or str(exc)
        if (STATE/'current/palette.json').is_file():
            save_status(result='kept-last-palette', error=error, wallpaper=str(path), time_ns=time.time_ns())
            return 'kept-last-palette'
        palette = {'colors':FALLBACK.copy(), 'generator':'static-emergency', 'error':error}
        try:
            palette['contrast'] = bar_contrast(palette_image(path), palette['colors'], monitor_size())
        except Exception:
            pass
    warnings = activate(palette, reload=reload)
    save_status(result=palette['generator'], wallpaper=str(path), warnings=warnings, time_ns=time.time_ns())
    return palette['generator']

def set_wallpaper(path):
    """Pede ao Noctalia para mostrar um wallpaper."""
    path = Path(path).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError('O wallpaper não é um arquivo')
    command(['noctalia','msg','wallpaper-set',path])
    # IPC acknowledgement is asynchronous. Confirm the effective selection.
    for _ in range(40):
        try:
            if shown_by_noctalia().resolve() == path:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        time.sleep(.1)
    raise RuntimeError('O Noctalia não confirmou o wallpaper escolhido')

def sync_greeter(force=False):
    # scripts/restore_greeter.sh removes this flag to stop automatic syncing.
    """Envia wallpaper e cores para a tela de login (se o envio automático estiver ligado)."""
    if not force and not (STATE/'greeter-sync').exists():
        log_action('greeter','SKIP','automatic sync is off')
        return 'disabled'
    # With animations on (Refined), Noctalia fades between palettes and greeter-sync
    # would snapshot a blend; Minimal switches instantly, so it can sync right away.
    # The login screen is cosmetic here: a failure must not fail the wallpaper change.
    time.sleep(GREETER_SETTLE if current_profile() == 'refined' else 0)
    try:
        command(['noctalia','msg','greeter-sync'])
    except (OSError, subprocess.SubprocessError) as exc:
        log_action('greeter','FAIL',getattr(exc,'stderr',None) or exc)
        return 'failed'
    log_action('greeter','OK','sent to the login screen')
    return 'sent'

def greeter_status():
    # greeter-sync only acknowledges the request; the staged copy shows what was really sent.
    """O que foi enviado para a tela de login e se ainda bate com o tema atual."""
    status = {'auto_sync':(STATE/'greeter-sync').exists(),'staged':False,'last_sync_ns':None,
              'image':None,'colors_match':None,'image_match':None}
    staged = GREETER_STAGE/'sync.toml'
    if not staged.is_file():
        return status
    sent = tomllib.loads(staged.read_text())['appearance']['palette']
    colors = json.loads((STATE/'current/noctalia.json').read_text())['dark']
    pairs = {'primary':'mPrimary','surface':'mSurface','on_surface':'mOnSurface','outline':'mOutline'}
    image = next(GREETER_STAGE.glob('wallpaper.*'), None)
    wallpaper = current_wallpaper()
    status.update(staged=True, last_sync_ns=staged.stat().st_mtime_ns, image=str(image) if image else None,
                  colors_match=all(sent.get(a,'').lower() == colors[b].lower() for a,b in pairs.items()),
                  image_match=bool(image and wallpaper and image.read_bytes() == wallpaper.read_bytes()))
    return status

REVEAL = ROOT/'gui/reveal'

def reveal(path, image=None):
    # Draws the new wallpaper on screen (gui/reveal: sketch, ink, hatching, color) and waits,
    # briefly, until the screen is covered so the swap underneath is unseen. The strokes come
    # from drawing.py (cached per image and monitor size); if that fails the layer still opens,
    # with color only. Cosmetic: never fails the change. Touch STATE/reveal-off to disable it.
    # Para um vídeo, `image` é o quadro da paleta: é ele que se desenha e onde a camada termina.
    """Transição desenho ao trocar de wallpaper (só enfeite; nunca impede a troca).

    Devolve o pid da camada aberta (o vídeo espera ela sumir para tocar) ou None."""
    try:
        if (STATE/'reveal-off').exists() or not os.environ.get('WAYLAND_DISPLAY'):
            return None
        target = Path(path).expanduser().resolve()
        # Only animate when Noctalia confirms another image is shown: the same image again
        # (or a duplicate Waypaper event) and an unknown answer (slow or absent) skip it.
        if on_screen(target) is not False:
            return None
        drawn_image = Path(image).resolve() if image else target
        ready = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))/'rice-reveal.ready'
        ready.unlink(missing_ok=True)
        env = dict(os.environ, RICE_REVEAL_IMAGE=str(drawn_image), RICE_REVEAL_READY=str(ready))
        try:
            from theme import drawing
            drawn = drawing.prepare(drawn_image, monitor_size())
            env.update(RICE_REVEAL_STROKES=drawn['strokes'], RICE_REVEAL_FLAT=drawn['flat'], RICE_REVEAL_MASK=drawn['mask'])
        except Exception:
            pass  # no strokes: the layer shows the color stages only
        # The GUI runs on the software renderer and its children inherit it; the reveal needs the
        # GPU (MultiEffect) and would only fade the picture in there.
        env.pop('QT_QUICK_BACKEND', None)
        layer = subprocess.Popen(['qs','-n','-p',str(REVEAL)], env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(15):
            if ready.exists():
                break
            time.sleep(.1)
        return layer.pid
    except Exception:
        return None

# ── Wallpaper em vídeo ──────────────────────────────────────────────────────────────────────────
# O mpvpaper toca o vídeo numa superfície de fundo própria; o Noctalia guarda o quadro da paleta
# como wallpaper (a reserva, se o mpvpaper cair) e para de desenhar o dele (wallpaper.enabled).
# O que está tocando fica em XDG_RUNTIME_DIR/rice-video.json (some no logout, como o processo).
VIDEO_RECORD = 'rice-video.json'
VIDEO_CONTROL = 'rice-video.sock'
VIDEO_NEXT = 'rice-video-next.json'   # o vídeo que o ajudante abre quando a camada do desenho some
VIDEO_PLAY_WAIT = 10   # segundos: a camada do desenho tem limite de 9 s

def runtime_dir():
    """XDG_RUNTIME_DIR (onde ficam o registro e o socket do vídeo)."""
    return Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))

def video_record():
    """O registro do vídeo aberto pelo LW (mesmo se o mpvpaper já caiu), ou None."""
    try:
        data = json.loads((runtime_dir()/VIDEO_RECORD).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None

def video_playing():
    """O caminho do vídeo tocando agora (mpvpaper vivo), ou None."""
    from theme import video
    record = video_record()
    if record and video.running(record.get('pid')) and Path(record.get('video', '')).is_file():
        return Path(record['video']).resolve()
    return None

def video_auto_pause():
    """A pausa automática escolhida em [system] video_auto_pause do config.toml (padrão full)."""
    from theme import video
    try:
        import settings
        mode = settings.get('system', 'video_auto_pause')
    except Exception:
        mode = 'full'
    return mode if mode in video.AUTO_PAUSE else 'full'

def noctalia_draws(on):
    """Liga ou desliga o wallpaper do próprio Noctalia (desligado, o mpvpaper aparece)."""
    command(['noctalia', 'msg', 'config-set', 'wallpaper.enabled', 'true' if on else 'false'])

def stop_video():
    """Para o vídeo aberto pelo LW (se houver) e devolve o wallpaper ao Noctalia. True se havia vídeo."""
    from theme import video
    record = video_record()
    if record is None:
        return False
    noctalia_draws(True)
    video.stop(record.get('pid'))
    (runtime_dir()/VIDEO_RECORD).unlink(missing_ok=True)
    Path(record.get('control') or runtime_dir()/VIDEO_CONTROL).unlink(missing_ok=True)
    log_action('video', 'OK', 'parado; o wallpaper voltou ao Noctalia')
    return True

def start_video(path, paused=True):
    """Abre o vídeo por baixo: o Noctalia recebe o quadro da paleta e o mpvpaper abre nele.

    Pausado (no apply, até a camada do desenho sumir) ou tocando (no login). Ainda não tira o
    wallpaper do Noctalia: quem chama faz isso com noctalia_draws(False), depois do greeter."""
    from theme import video
    size = monitor_size()
    at = frame_seconds(path)
    video.frame(path, at, size)
    frame = still_image(path)   # a cópia estável do quadro: o Noctalia e o greeter guardam o caminho
    # Nunca espera a cópia leve: toca o original (decodificado pela placa) e deixa a cópia para a
    # próxima vez, feita num processo solto.
    file = video.best(path, size)
    video.background_copy(path, size)
    try:
        shown = shown_by_noctalia().resolve()
    except (OSError, subprocess.SubprocessError):
        shown = None
    if shown != frame.resolve():
        set_wallpaper(frame)
    # Um vídeo anterior sai antes: o Noctalia volta a desenhar (o quadro novo) por um instante.
    stop_video()
    control = runtime_dir()/VIDEO_CONTROL
    pid = video.start(file, at, paused, video_auto_pause(), control)
    record = {'video':str(Path(path).resolve()), 'frame':str(frame), 'file':str(file), 'at':at,
              'pid':pid, 'control':str(control), 'paused':paused}
    temporary = runtime_dir()/f'.{VIDEO_RECORD}-{time.time_ns()}'
    temporary.write_text(json.dumps(record)+'\n')
    os.replace(temporary, runtime_dir()/VIDEO_RECORD)
    if not video.ready(control, pid):
        stop_video()
        raise RuntimeError('O mpvpaper não abriu o vídeo; o quadro ficou como wallpaper')
    return record

def open_video(path):
    """Abre o vídeo pausado no quadro, tira o wallpaper do Noctalia e toca. Sem trava: quem chama segura."""
    start_video(path, paused=True)
    noctalia_draws(False)
    return play_video()

def play_after(layer, path):
    """Abre e toca o vídeo quando a camada do desenho (pid `layer`) some; sem camada, na hora.

    Chamado com a trava do gancho. Até lá o Noctalia mostra o quadro da paleta e a cópia leve
    vai sendo feita; o mpvpaper só abre no fim, com a cópia se ela ficou pronta."""
    if layer is None:
        return open_video(path)
    next_file = runtime_dir()/VIDEO_NEXT
    temporary = runtime_dir()/f'.{VIDEO_NEXT}-{time.time_ns()}'
    temporary.write_text(json.dumps({'video':str(Path(path).resolve()), 'layer':layer})+'\n')
    os.replace(temporary, next_file)
    # Um ajudante solto espera a camada: o apply responde à GUI sem esperar os ~5 s do desenho.
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'video-play', '--after', str(layer)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return 'later'

def forget_next_video():
    """Desiste do vídeo que o ajudante ia abrir (outro wallpaper foi escolhido antes)."""
    (runtime_dir()/VIDEO_NEXT).unlink(missing_ok=True)

def wait_exit(pid, limit=VIDEO_PLAY_WAIT):
    """Espera o processo `pid` sair (um zumbi já saiu), no máximo `limit` segundos."""
    deadline = time.monotonic()+limit
    while pid and Path(f'/proc/{int(pid)}').exists() and time.monotonic() < deadline:
        try:
            if Path(f'/proc/{int(pid)}/stat').read_text().rsplit(')', 1)[1].split()[0] == 'Z':
                break
        except OSError:
            break
        time.sleep(.1)

def video_after_layer(layer):
    """O ajudante solto: espera a camada `layer` sair e abre o vídeo marcado em VIDEO_NEXT.

    Se outro wallpaper foi aplicado nesse meio tempo, a marca mudou (ou sumiu) e nada abre."""
    wait_exit(layer)
    with locked():
        try:
            pending = json.loads((runtime_dir()/VIDEO_NEXT).read_text())
        except (OSError, ValueError):
            return 'superseded'
        if not isinstance(pending, dict) or pending.get('layer') != layer:
            return 'superseded'
        forget_next_video()
        try:
            return open_video(pending['video'])
        except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
            log_action('video', 'FAIL', f'não abriu: {exc}')
            return 'failed'

def play_video():
    """Tira a pausa do vídeo aberto."""
    from theme import video
    record = video_record()
    if not record:
        return 'no-video'
    try:
        video.play(record['control'])
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        log_action('video', 'FAIL', f'não voltou a tocar: {exc}')
        return 'failed'
    return 'playing'

def show(path):
    """Mostra um wallpaper sem animação (SYNC ALL, login): imagem pelo Noctalia, vídeo tocando."""
    from theme import video
    if video.is_video(path):
        forget_next_video()
        start_video(path, paused=False)
        noctalia_draws(False)
    else:
        set_wallpaper(path)
        forget_next_video()
        stop_video()

def wallpaper_hook(path=None, wait=True):
    # Waypaper starts its hook before finishing its own config save.
    """O gancho do Waypaper: aplica o wallpaper, gera a paleta e sincroniza o resto."""
    if wait:
        time.sleep(.3)
    with locked():
        latest = selected_wallpaper()
        chosen = latest or (Path(path).expanduser() if path else None)
        if chosen is None:
            raise ValueError('O Waypaper não tem seleção legível')
        # What is neither an image nor a video (picked in the Waypaper window too) stops here,
        # before the screen changes.
        chosen = wallpaper_file(chosen)
        from theme import video
        if video.is_video(chosen):
            return video_hook(chosen)
        reveal(chosen)
        # Asking Noctalia for the image it already shows replays its own transition: skip it.
        if on_screen(chosen) is not True:
            set_wallpaper(chosen)
        # Saindo de um vídeo: o Noctalia volta a desenhar (já com a imagem nova) e o mpvpaper fecha.
        # Um vídeo que ainda esperava a camada anterior para abrir não abre mais.
        forget_next_video()
        stop_video()
        result = regenerate(chosen)
        sync_lock(chosen)
        # Duplicate Waypaper events land here as 'cached'; nothing new to send.
        if result != 'cached':
            log_action('wallpaper','OK',Path(chosen).name)
            log_action('palette','WARN' if result == 'kept-last-palette' else 'OK',result)
            sync_greeter()
        return result

def video_hook(chosen):
    # Chamado pelo wallpaper_hook, já com a trava. Só o quadro da paleta (menos de 1 s) vem antes
    # da camada; a cópia leve de um vídeo 4K é feita num processo solto durante o desenho. O
    # Noctalia mostra o quadro por baixo da camada; quando ela some, o ajudante abre o mpvpaper
    # nesse mesmo quadro (com a cópia, se ficou pronta; senão o original) e toca.
    """O gancho para um vídeo: quadro, desenho em cima, cópia em segundo plano, paleta, e play depois."""
    from theme import video
    if on_screen(chosen) is True:   # o mesmo vídeo de novo: só a paleta (se o quadro mudou) e o bloqueio
        result = regenerate(chosen)
        sync_lock(chosen)
        return result
    video.tool('mpvpaper')   # sem ele, recusa antes de a tela mudar
    size = monitor_size()
    frame = still_image(chosen)   # o quadro da paleta, numa cópia estável fora do cache
    video.background_copy(chosen, size)
    layer = reveal(chosen, image=frame)
    if on_screen(frame) is not True:
        set_wallpaper(frame)
    # Saindo de outro vídeo: ele fecha e o Noctalia volta a desenhar, já com o quadro novo.
    forget_next_video()
    stop_video()
    result = regenerate(chosen)
    sync_lock(chosen)
    if result != 'cached':
        log_action('wallpaper','OK',Path(chosen).name)
        log_action('palette','WARN' if result == 'kept-last-palette' else 'OK',result)
    # O greeter-sync não manda wallpaper com o do Noctalia desligado: vai antes.
    sync_greeter()
    play_after(layer, chosen)
    return result

def sync_all():
    # One lock for the whole flow; every step below must stay unlocked.
    """SYNC ALL: wallpaper, paleta, bloqueio e greeter em ordem, sob uma única trava."""
    steps = []
    def step(name, status, detail=''):
        """Registra o resultado de um passo (e no LOG)."""
        steps.append({'step':name,'status':status,'detail':str(detail)})
        log_action(name,status,detail)
    try:
        with locked(timeout=30):
            chosen = selected_wallpaper() or current_wallpaper()
            if chosen is None:
                raise ValueError('Nenhum wallpaper legível encontrado')
            active = current_wallpaper()
            if not active or active.resolve() != chosen.resolve():
                show(chosen)
            step('wallpaper','OK',chosen.name)
            result = regenerate(chosen)
            # Nothing was published, so the running components still need refreshing.
            if result in ('cached','kept-last-palette'):
                reload_components()
            step('palette','WARN' if result == 'kept-last-palette' else 'OK',result)
            import lockscreen
            try:
                lockscreen.validate()
                step('lock','OK','active' if (STATE/'lock-enabled').exists() else 'candidate updated')
            except Exception as exc:
                step('lock','WARN',exc)
            result = sync_greeter(force=True)
            steps.append({'step':'greeter','status':'OK' if result == 'sent' else 'WARN','detail':result})
    except Exception as exc:
        log_action('sync','FAIL',exc)
        raise
    return steps

def apply_choice(path):
    # Persist through Waypaper, then execute the very same hook synchronously.
    """Aplica um wallpaper pelo Waypaper e roda o gancho na hora."""
    command(['waypaper','--wallpaper',path,'--no-post-command'])
    # Waypaper has already exited and saved, so there is nothing to wait for.
    return wallpaper_hook(path, wait=False)

def restore_previous(reload=True):
    """Volta para a geração de cores anterior."""
    with locked():
        previous = (STATE/'previous').resolve()
        current = (STATE/'current').resolve()
        palette = json.loads((previous/'palette.json').read_text())
        expected = render(palette)  # Reject corrupt or untrusted color values.
        # Palette history may belong to a different appearance profile.
        if any(not (previous/name).is_file() or (previous/name).read_text() != value
               for name,value in expected.items()):
            publish(palette)
        else:
            link('current', previous.name)
        try:
            if reload:
                reload_components()
        except Exception:
            link('current', current.name)
            link('previous', previous.name)
            raise
        link('previous', current.name)
        save_status(result='restored', palette=previous.name, time_ns=time.time_ns())
        return previous.name

def cached(restore_wallpaper=False):
    """Republica a paleta atual sem rodar o Matugen (usado no login e na instalação)."""
    with locked():
        # Never execute Matugen during startup.
        try:
            palette = json.loads((STATE/'current/palette.json').read_text())
            expected = render(palette)
            if any(not (STATE/'current'/name).is_file() or (STATE/'current'/name).read_text() != value for name,value in expected.items()):
                activate(palette, reload=False)
        except (OSError, ValueError, KeyError):
            activate({'colors':FALLBACK.copy(), 'generator':'static-emergency'}, reload=False)
        if restore_wallpaper:
            selected = selected_wallpaper()
            from theme import video
            if selected and video.is_video(selected):
                show(selected)
            else:
                # Uma sessão que terminou com vídeo deixa o wallpaper do Noctalia desligado.
                try:
                    if command(['noctalia', 'msg', 'config-get', 'wallpaper.enabled']) == 'false':
                        noctalia_draws(True)
                except (OSError, subprocess.SubprocessError):
                    pass
                if selected:
                    set_wallpaper(selected)
        return read_palette()['generator']

def main():
    """Linha de comando: wallpaper | regenerate | cached | restore | show | apply | video-play."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['wallpaper','regenerate','cached','restore','show','apply','video-play'])
    parser.add_argument('path', nargs='?')
    parser.add_argument('--restore-wallpaper', action='store_true')
    parser.add_argument('--no-reload', action='store_true')
    parser.add_argument('--after', type=int, help=argparse.SUPPRESS)   # video-play: o pid da camada
    args = parser.parse_args()
    if args.action == 'video-play':
        result = video_after_layer(args.after) if args.after else play_video()
    elif args.action == 'wallpaper':
        result = wallpaper_hook(args.path)
    elif args.action == 'apply':
        if not args.path:
            parser.error('apply requires a path')
        result = apply_choice(Path(args.path).expanduser())
    elif args.action == 'regenerate':
        with locked():
            result = regenerate(Path(args.path).expanduser() if args.path else None, force=True, reload=not args.no_reload)
    elif args.action == 'restore':
        result = restore_previous(reload=not args.no_reload)
    elif args.action == 'cached':
        result = cached(args.restore_wallpaper)
    else:
        result = json.dumps(read_palette(), indent=2)
    print(result)

if __name__ == '__main__':
    try:
        directory = Path(__file__).resolve().parent
        sys.path[:] = [p for p in sys.path if Path(p or '.').resolve() != directory]
        sys.path.insert(0,str(directory.parent))
        from theme import theme as api
        api.main()
    except Exception as exc:
        print(f'rice-theme: {exc}', file=sys.stderr)
        sys.exit(1)
