"""Subcomandos do módulo SISTEMA: wallpaper, paleta, atalhos, perfil, bloqueio, greeter…"""
# cmd_system.py — os comandos declarados em modules/system/module.toml (contrato em docs/modulos.md).
# Cada função devolve os dados (ou dados e avisos); o envelope JSON e os erros são do cli.py.
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import tempfile
import time
from theme import drawing, theme, profiles, video
import backups
import lockscreen
import notifications
import settings
import shortcuts

THUMBS = Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'rice-minimal/thumbs'
THUMB_SIZE = 400
# Prévia da paleta (lw wallpaper preview): a paleta que o Matugen geraria, uma por impressão digital.
PREVIEWS = Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'rice-minimal/preview'
# Troca rápida por cor (lw wallpaper groups): a análise de cor de cada imagem, pelo nome da miniatura.
GROUPS = Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'rice-minimal/groups'
# Grupos de cor: (id, nome, de, até, cor da bolinha), as faixas do protótipo (lw-wallpaper-desenho.html).
# O vermelho dá a volta em 0°. "neutro" é a imagem com pouca cor (abaixo de NEUTRAL_COLORFUL).
HUE_GROUPS = [('vermelho','vermelho',345,15,'#e8524a'),('laranja','laranja',15,45,'#e8924a'),
              ('amarelo','amarelo',45,70,'#e8cf4a'),('verde','verde',70,160,'#6cc24a'),
              ('ciano','ciano',160,200,'#4ac8d0'),('azul','azul',200,255,'#4a7fe8'),
              ('roxo','roxo',255,290,'#9a5ae8'),('rosa','rosa',290,345,'#e85aa8')]
NEUTRAL = ('neutro','neutro','#9a9a9a')
# Abaixo de 5% de pixels coloridos o destaque já sai no mínimo de saturação (theme.ACCENT_SUAVE):
# a imagem é neutra, salvo quando o auto é o vivo (luzes numa imagem escura) ou o tom foi escolhido.
NEUTRAL_COLORFUL = theme.ACCENT_SUAVE[0]


def status():
    """Resumo geral: perfil, paleta, wallpaper escolhido x ativo, estado do bloqueio e última ação."""
    palette=theme.read_palette()
    selected=theme.selected_wallpaper()
    effective=theme.current_wallpaper()
    try:
        terminal=theme.terminal_colors(palette)
    except (KeyError,ValueError):
        terminal={}  # The GUI falls back to the palette colors.
    try:
        last=json.loads((theme.STATE/'status.json').read_text())
    except (OSError,ValueError):
        last=None
    return {'state_dir':str(theme.STATE),
            'profile':theme.current_profile(),
            'generation':(theme.STATE/'current').resolve().name,
            'generator':palette.get('generator'),
            'terminal':terminal,
            'wallpaper':{'selected':str(selected) if selected else None,
                         'effective':str(effective) if effective else None,
                         'in_sync':bool(selected and effective and selected.resolve()==effective.resolve())},
            'lock':{'enabled':(theme.STATE/'lock-enabled').exists(),'tested':(theme.STATE/'lock-tested').exists()},
            'last_status':last}


def uninterruptible():
    # Closing the GUI must not stop a change halfway, such as a new image with the old palette.
    """Ignora SIGTERM/SIGHUP: fechar a janela não pode interromper uma troca pela metade."""
    for number in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(number,signal.SIG_IGN)


def thumb_path(path):
    """Caminho da miniatura de uma imagem no cache (o nome muda se a imagem mudar).

    Num vídeo a miniatura é o quadro da paleta: o nome muda também quando o quadro escolhido muda."""
    info=path.stat()
    key=f'{path.resolve()}|{info.st_size}|{info.st_mtime_ns}|{THUMB_SIZE}'
    if path.suffix.lower() in video.EXTENSIONS or path.suffix.lower()=='.gif':
        choice=theme.frame_choice(path)
        if choice is not None or video.is_video(path):
            key+=f'|frame:{"auto" if choice is None else choice}'
    return THUMBS/(hashlib.sha256(key.encode()).hexdigest()[:32]+'.jpg')


def make_thumb(path):
    """Cria a miniatura JPEG (400 px) de um wallpaper (de um vídeo, a partir do quadro da paleta)."""
    from PIL import Image
    target=thumb_path(path)
    source=theme.palette_image(path)
    THUMBS.mkdir(parents=True,exist_ok=True)
    handle,temporary=tempfile.mkstemp(dir=THUMBS,suffix='.tmp')
    os.close(handle)
    try:
        with Image.open(source) as image:
            image.draft('RGB',(THUMB_SIZE*2,THUMB_SIZE*2))
            image.thumbnail((THUMB_SIZE,THUMB_SIZE))
            image.convert('RGB').save(temporary,'JPEG',quality=82)
        os.replace(temporary,target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def image_size(path):
    # Only the header is read; the GUI shows it next to the name.
    """Largura e altura de uma imagem (lê só o cabeçalho)."""
    from PIL import Image  # lazy, like make_thumb
    try:
        with Image.open(path) as image:
            return list(image.size)
    except Exception:
        return None


def video_info(path):
    """Tipo, tamanho, duração e quadro da paleta de um vídeo (None nos campos se ele não abrir)."""
    try:
        info=video.probe(path)
    except (ValueError,RuntimeError):
        return {'type':'video','size':None,'duration':None,'frame':None}
    return {'type':'video','size':[info['width'],info['height']],'duration':info['duration'],
            'frame':video.seconds(theme.frame_choice(path),info['duration'])}


def wallpaper_list():
    """Todos os wallpapers (imagens e vídeos) com miniatura, tamanho e qual está ativo (tela Wallpapers)."""
    current=theme.current_wallpaper()
    resolved=current.resolve() if current else None
    images=[]
    for path in theme.wallpapers():
        thumb=thumb_path(path)
        entry={'path':str(path),'name':path.name,'active':path.resolve()==resolved,
               'thumb':str(thumb) if thumb.exists() else None,'bytes':path.stat().st_size}
        entry.update(video_info(path) if video.is_video(path) else {'type':'image','size':image_size(path)})
        images.append(entry)
    return {'folder':str(theme.library()[0]),'current':str(current) if current else None,'images':images}


def wallpaper_thumbs():
    # One JSON line per finished image, so the grid fills in while this runs.
    """Gera as miniaturas que faltam, 4 por vez, imprimindo uma linha JSON por imagem pronta."""
    def build(path):
        """Gera uma miniatura e devolve o resultado (ou o erro) para essa imagem."""
        try:
            return {'path':str(path),'thumb':str(make_thumb(path))}
        except Exception as exc:
            return {'path':str(path),'error':str(exc)}
    from concurrent.futures import ThreadPoolExecutor  # only this command needs it
    missing=[p for p in theme.wallpapers() if not thumb_path(p).exists()]
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(build,missing):
            print(json.dumps(line,ensure_ascii=False),flush=True)


def hue_group(hue):
    """O id do grupo de cor de um tom em graus (as faixas de HUE_GROUPS)."""
    hue%=360
    for gid,_,start,end,_ in HUE_GROUPS:
        if (hue>=start or hue<end) if start>end else start<=hue<end:
            return gid
    return HUE_GROUPS[0][0]


def image_colors(path):
    """A análise de cor de uma imagem (tom do auto, candidatos, fração colorida), com cache.

    Calcula na imagem original, como a prévia (a miniatura erra o tom em algumas imagens); o cache
    tem o nome da miniatura (caminho, tamanho e mtime), em GROUPS/<nome>.json, escrito de forma atômica.
    Num vídeo a análise é a do quadro da paleta (o nome da miniatura já muda com o quadro)."""
    target=GROUPS/(thumb_path(path).stem+'.json')
    try:
        return json.loads(target.read_text())
    except (OSError,ValueError):
        pass
    source=theme.palette_image(path)
    data={**theme.image_hue(source),'candidates':theme.image_candidates(source)}
    GROUPS.mkdir(parents=True,exist_ok=True)
    handle,temporary=tempfile.mkstemp(dir=GROUPS,suffix='.tmp')
    try:
        with os.fdopen(handle,'w') as out:
            json.dump(data,out)
        os.replace(temporary,target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return data


def wallpaper_groups():
    """Os wallpapers separados pela cor do destaque (a troca rápida, gui/quick).

    O tom é o da prévia: o escolhido para o wallpaper (accents.json) ou o do auto. Cria as miniaturas
    que faltam. Devolve só os grupos não vazios, na ordem do círculo de cor e o neutro por último."""
    current=theme.current_wallpaper()
    resolved=current.resolve() if current else None
    choices=theme.accent_choices()
    images,warnings=[],[]
    for path in theme.images():
        try:
            thumb=thumb_path(path)
            if not thumb.exists():
                make_thumb(path)
            found=image_colors(path)
        except Exception as exc:
            warnings.append(f'{path.name}: {exc}')
            continue
        choice=choices.get(str(path.resolve()))
        if choice is None:
            hue,source=found['hue'],found['source']
            neutral=found['colorful']<NEUTRAL_COLORFUL and source!='vivo'
        else:
            # A origem é a do candidato com esse tom; um tom que não é candidato fica "escolhido".
            hue=choice
            source=next((c['kind'] for c in found['candidates'] if c['hue']==choice),'escolhido')
            neutral=False
        images.append({'path':str(path),'name':path.name,'thumb':str(thumb),'hue':hue,'source':source,
                       'colorful':found['colorful'],'chosen':choice is not None,
                       'group':NEUTRAL[0] if neutral else hue_group(hue),'active':path.resolve()==resolved})
    groups=[{'id':gid,'name':name,'color':color,'count':sum(i['group']==gid for i in images)}
            for gid,name,*_,color in [*HUE_GROUPS,NEUTRAL]]
    try:
        accent=theme.terminal_colors(theme.read_palette())['accent']
    except (KeyError,ValueError):
        accent=None   # a janela usa o primário da paleta
    return {'groups':[g for g in groups if g['count']],'images':images,
            'current':str(current) if current else None,'accent':accent},warnings


def wallpaper_quick():
    # Super+W. Like `lw gui`: a second press closes the open window instead of opening another.
    """Abre a troca rápida por cor (gui/quick, sem o LW); se já está aberta, fecha."""
    import subprocess
    path=str(theme.ROOT/'gui'/'quick')
    try:
        if subprocess.run(['qs','ipc','-p',path,'call','quick','close'],capture_output=True,text=True,timeout=3).returncode == 0:
            return 0
    except (OSError,subprocess.SubprocessError):
        pass
    # A imagem grande e o MultiEffect do reveal precisam da GPU (o LW roda em software).
    os.environ.pop('QT_QUICK_BACKEND',None)
    local=str(Path.home()/'.local'/'bin')
    if local not in os.environ.get('PATH','').split(':'):
        os.environ['PATH']=local+':'+os.environ.get('PATH','')
    os.execvp('qs',['qs','-n','-d','-p',path])


def wallpaper_apply(path):
    """Aplica um wallpaper e gera a paleta nova; avisa se a cor falhou ou se outro wallpaper ficou ativo."""
    # Absoluto: o Waypaper guarda o caminho como recebe, e um nome relativo deixa de ser achado
    # fora da pasta de onde o comando rodou. O que não for imagem nem vídeo para aqui, antes do Waypaper.
    path=theme.wallpaper_file(path)
    uninterruptible()
    result=theme.apply_choice(path)
    effective=theme.current_wallpaper()
    warnings=[]
    if result == 'kept-last-palette':
        warnings.append('A geração de cores falhou; a última paleta ficou')
    if not effective or effective.resolve() != path.resolve():
        warnings.append(f'O wallpaper ativo é {effective}, não a imagem pedida')
    return {'requested':str(path),'effective':str(effective) if effective else None,'result':result,
            'generation':(theme.STATE/'current').resolve().name},warnings


# Wallpaper do mês: {"month": "2026-12", "shown": [caminhos já sorteados nesta volta]}.
MONTHLY = 'monthly.json'


def monthly_state():
    """O mês da última troca mensal e os já sorteados.

    Sem o arquivo (primeira vez), vale o mês da paleta atual: quem trocou neste mês espera o próximo."""
    try:
        data=json.loads((theme.STATE/MONTHLY).read_text())
        if isinstance(data['month'],str) and isinstance(data['shown'],list):
            return data
    except (OSError,ValueError,KeyError,TypeError):
        pass
    created=theme.read_palette().get('created_ns')
    return {'month':time.strftime('%Y-%m',time.localtime(created/1e9)) if created else None,'shown':[]}


def monthly_pick(shown):
    """Sorteia uma imagem legível que ainda não saiu nesta volta; com todas usadas, começa outra.

    Devolve (imagem, usadas na volta). O wallpaper que está na tela nunca é o sorteado e conta como usado."""
    current=theme.current_wallpaper()
    current=current.resolve() if current else None
    library=[p for p in theme.images() if p.resolve()!=current]
    seen=[str(current)] if current else []
    for used in ([*(p for p in shown if p not in seen),*seen],seen):
        fresh=[p for p in library if str(p.resolve()) not in used]
        random.shuffle(fresh)
        for path in fresh:
            try:
                return theme.image_file(path),used
            except ValueError:      # arquivo quebrado: tenta o próximo
                continue
    raise ValueError('Não há outra imagem na pasta de wallpapers para a troca do mês')


def wallpaper_monthly():
    """Na primeira vez de cada mês, aplica um wallpaper sorteado (o scripts/session.py chama no login).

    O mês só é marcado depois que a imagem entrou: se algo falhar, o próximo login tenta de novo."""
    month=time.strftime('%Y-%m')
    if not settings.get('system','monthly_wallpaper'):
        return {'changed':False,'reason':'disabled','month':month}
    state=monthly_state()
    if state['month']==month:
        return {'changed':False,'reason':'already-done','month':month}
    path,used=monthly_pick(state['shown'])
    data,warnings=wallpaper_apply(path)
    if data['effective'] and Path(data['effective']).resolve()==path:
        theme.save_choices(MONTHLY,{'month':month,'shown':[*used,str(path)]})
        theme.log_action('wallpaper','OK',f'wallpaper do mês: {path.name}')
    return {'changed':True,'month':month,**data},warnings


def preview_palette(path):
    """A paleta que o Matugen geraria para a imagem, sem publicar nada (com cache).

    Devolve (paleta, veio_do_cache). O cache é por theme.fingerprint() (imagem + esquema), em
    PREVIEWS/<fingerprint>.json, escrito de forma atômica. Nunca escreve no estado do tema."""
    target=PREVIEWS/(theme.fingerprint(path)+'.json')
    try:
        return json.loads(target.read_text()),True
    except (OSError,ValueError):
        pass
    palette=theme.generate(path)   # Matugen em --dry-run: só lê a imagem e o esquema escolhido
    PREVIEWS.mkdir(parents=True,exist_ok=True)
    handle,temporary=tempfile.mkstemp(dir=PREVIEWS,suffix='.tmp')
    try:
        with os.fdopen(handle,'w') as out:
            json.dump(palette,out)
        os.replace(temporary,target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return palette,False


def accent_candidates(path,palette):
    """Os tons candidatos a destaque, cada um com a cor final que o terminal receberia (a GUI só pinta)."""
    info=palette.get('terminal') or {}
    found=info.get('candidates')
    if found is None:   # paleta de prévia feita antes dos candidatos existirem
        found=theme.image_candidates(path)
    colorful=info.get('colorful',1)
    return [{**c,'color':theme.terminal_accent({'colors':palette['colors'],'terminal':{'hue':c['hue'],'colorful':colorful}})}
            for c in found]


def wallpaper_accent(path,hue):
    """Guarda o destaque de um wallpaper ("auto" ou um tom em graus); vale no próximo apply ou prévia."""
    path=theme.wallpaper_file(path)
    if hue == 'auto':
        value=None
    else:
        try:
            value=int(hue)
        except ValueError:
            raise ValueError('Tom inválido: use "auto" ou graus de 0 a 359') from None
        if not 0 <= value < 360:
            raise ValueError('Tom inválido: use "auto" ou graus de 0 a 359')
    with theme.locked(timeout=10):
        theme.set_accent_choice(path,value)
    theme.log_action('wallpaper','OK',f'destaque {"auto" if value is None else str(value)+"°"}: {path.name}')
    return {'wallpaper':str(path),'choice':value}


def wallpaper_preview(path):
    """O que aplicar a imagem faria com as cores, sem aplicar: a tela WALLPAPERS mostra isto.

    Paleta (7 amostras, as mesmas cores que o LW e o Noctalia recebem), as 7 cores do terminal,
    as cores da Waybar, o destaque de agora e o novo, e se é a paleta que já está na tela.
    Também deixa o desenho da transição em cache; se ele falhar, a prévia sai igual, com aviso."""
    import time
    started=time.monotonic()
    path=theme.wallpaper_file(path)
    palette,cached=preview_palette(path)
    colors=palette['colors']
    terminal=theme.terminal_colors(palette)
    published=theme.read_palette()
    try:
        current_accent=theme.terminal_colors(published)['accent']
    except (KeyError,ValueError):
        current_accent=None
    warnings=[]
    try:
        drawing_data=drawing.prepare(theme.palette_image(path),theme.monitor_size())
    except Exception as exc:
        drawing_data=None
        warnings.append(f'O desenho da transição não pôde ser calculado: {exc}')
    # As mesmas derivações do render(): fundo, superfície e contorno do Noctalia, texto, destaque
    # do Matugen, o primário (o destaque vivo do terminal) e o terciário.
    swatches=[('fundo',colors['background']),('superfície',theme.mix(colors['background'],colors['foreground'],.07)),
              ('contorno',colors['muted']),('texto',colors['foreground']),('destaque',colors['accent']),
              ('primário',terminal['accent']),('terciário',terminal['cyan'])]
    still=theme.palette_image(path)
    # Um vídeo começa aqui a cópia leve (processo solto, prioridade baixa): no ⏎ ela já existe.
    copy=None
    if still!=path:
        try:
            copy=video.background_copy(path,theme.monitor_size())
        except Exception as exc:
            warnings.append(f'A cópia leve do vídeo não começou: {exc}')
    return {'accents':accent_candidates(still,palette),'accent_choice':theme.accent_choice(path),
            'wallpaper':str(path),'type':'video' if still!=path else 'image','still':str(still),'copy':copy,
            'same':published.get('fingerprint')==palette.get('fingerprint'),
            'swatches':[{'name':n,'color':c} for n,c in swatches],
            'terminal':{k:terminal[k] for k in ('red','green','yellow','blue','magenta','cyan','accent')},
            'bar':{k[4:]:v for k,v in colors.items() if k.startswith('bar_')},
            'accent':{'current':current_accent,'new':terminal['accent']},
            'colors':colors,'generator':palette.get('generator'),
            'drawing':drawing_data,'cached':cached,'seconds':round(time.monotonic()-started,3)},warnings


def wallpaper_frame(path,at):
    """Escolhe o quadro da paleta de um vídeo ("auto" = o meio); vale no próximo apply ou prévia."""
    path=theme.wallpaper_file(path)
    if not video.is_video(path):
        raise ValueError(f'Só vídeo tem quadro da paleta: {path.name} é imagem')
    duration=video.probe(path)['duration']
    seconds=video.seconds(at,duration)
    with theme.locked(timeout=10):
        theme.set_frame_choice(path,None if at=='auto' else seconds)
    frame=video.frame(path,seconds,theme.monitor_size())
    theme.log_action('wallpaper','OK',f'quadro {"auto" if at=="auto" else f"{seconds:g} s"}: {path.name}')
    return {'wallpaper':str(path),'at':seconds,'choice':'auto' if at=='auto' else seconds,
            'duration':duration,'frame':str(frame)}


def thumb_of(wallpaper):
    """Miniatura já existente de um wallpaper, ou None."""
    try:
        thumb=thumb_path(Path(wallpaper))
    except (OSError,TypeError):
        return None
    return str(thumb) if thumb.exists() else None


def generated_colors():
    """The colors Waybar and Kitty really use, read from the active generation (for previews)."""
    import re
    current=theme.STATE/'current'
    def read(name):
        """Lê um arquivo da geração ativa do tema (vazio se não existir)."""
        try:
            return (current/name).read_text()
        except OSError:
            return ''
    waybar=dict(re.findall(r'@define-color\s+rice_(\w+)\s+([#\w]+);',read('colors.css')))
    kitty=dict(re.findall(r'^(background|foreground|cursor|color\d+)\s+(#[0-9a-fA-F]{6})\s*$',read('kitty.conf'),re.M))
    return {'waybar':waybar,'kitty':kitty}


def palette_show():
    """A paleta atual e a anterior, para a tela Palette (inclui se dá para restaurar)."""
    palette=theme.read_palette()
    try:
        before=json.loads((theme.STATE/'previous/palette.json').read_text())
    except (OSError,ValueError):
        before=None
    summary=None
    if before:
        summary={'generation':(theme.STATE/'previous').resolve().name,'colors':before.get('colors',{}),
                 'wallpaper':before.get('wallpaper'),'thumb':thumb_of(before.get('wallpaper'))}
    return {'generation':(theme.STATE/'current').resolve().name,'generator':palette.get('generator'),
            'emergency':str(palette.get('generator')).startswith('static'),
            'wallpaper':palette.get('wallpaper'),'thumb':thumb_of(palette.get('wallpaper')),
            'colors':palette['colors'],'previous':summary,
            'scheme':theme.scheme().removeprefix('scheme-'),'schemes':[s.removeprefix('scheme-') for s in theme.SCHEMES],
            'intensity':theme.intensity(),'intensities':list(theme.INTENSITIES),
            # The whole rice (Kitty, Waybar, Noctalia) is built for dark; light is not offered.
            'mode':'dark','modes':['dark'],
            **generated_colors(),
            # Profile and lock changes also move `previous`, often to identical colors.
            'can_restore':bool(before and before.get('colors') != palette['colors'])}


def palette_regenerate(scheme=None,intensity=None):
    """Gera a paleta de novo, opcionalmente com outro esquema ou intensidade; volta os dois se falhar."""
    uninterruptible()
    with theme.locked():
        before=theme.scheme()
        before_intensity=theme.intensity()
        def rollback():
            """Volta o esquema e a intensidade de antes."""
            theme.set_scheme(before)
            theme.set_intensity(before_intensity)
        if scheme:
            theme.set_scheme(scheme if scheme.startswith('scheme-') else 'scheme-'+scheme)
        if intensity:
            theme.set_intensity(intensity)
        try:
            result=theme.regenerate(force=True)
        except Exception:
            rollback()
            raise
        if result == 'kept-last-palette':
            rollback()
    if result == 'kept-last-palette':
        theme.log_action('palette','WARN',result)
        return {'result':result},['A geração de cores falhou; a última paleta ficou']
    theme.log_action('palette','OK','regenerated: '+result)
    theme.sync_greeter()
    return {'result':result,'generation':(theme.STATE/'current').resolve().name},[]


def palette_restore():
    """Volta para a paleta anterior (só se as cores forem diferentes)."""
    shown=palette_show()
    if not shown['can_restore']:
        raise ValueError('A paleta anterior tem as mesmas cores da atual')
    uninterruptible()
    generation=theme.restore_previous()
    # Later wallpaper changes keep the scheme of the palette that is now active.
    parts=[part.strip() for part in str(theme.read_palette().get('generator','')).split('/')]
    used=next((part for part in parts if part in theme.SCHEMES),None)
    if used:
        theme.set_scheme(used)
        # Paletas de antes da intensidade existir foram feitas com o limite da discreta.
        theme.set_intensity(next((part for part in parts if part in theme.INTENSITIES),'discreta'))
    theme.log_action('palette','OK','restored '+generation)
    theme.sync_greeter()
    warnings=[]
    if shown['previous']['wallpaper'] != shown['wallpaper']:
        warnings.append('Esta paleta foi feita para outro wallpaper; o wallpaper não mudou')
    return {'result':'restored','generation':generation},warnings


def previous_profile():
    """Nome do perfil usado antes do atual, ou None."""
    try:
        return (theme.STATE/'previous-profile').read_text().strip() or None
    except OSError:
        return None


def profile_differences():
    """Only what really changes between the profiles, read from the files that apply them."""
    import re
    def word(value):
        """Valor → texto curto para a tabela (sim/não para booleanos)."""
        return ('sim' if value else 'não') if isinstance(value,bool) else str(value)
    rows=[]
    lua=(theme.ROOT/'config/hypr/rice-appearance.lua').read_text()
    if re.search(r'animations\s*=\s*\{\s*enabled\s*=\s*refined',lua):
        rows.append({'setting':'animações do hyprland','minimal':'não','refined':'sim'})
    for leaf,label in (('workspaces','troca de workspace'),('windows','abrir janela')):
        found=re.search(r'leaf\s*=\s*"'+leaf+r'".*?speed\s*=\s*([\d.]+)(?:.*?style\s*=\s*"(\w+))?',lua)
        if found:
            # Hyprland animation speed is in tenths of a second.
            ms=round(float(found.group(1))*100)
            rows.append({'setting':label,'minimal':'instantâneo','refined':f"{found.group(2)+' ' if found.group(2) else ''}{ms} ms"})
    minimal,refined=profiles.settings('minimal'),profiles.settings('refined')
    for key in minimal:
        if minimal[key]!=refined[key]:
            rows.append({'setting':'noctalia '+key,'minimal':word(minimal[key]),'refined':word(refined[key])})
    rows.append({'setting':'login espera as cores','minimal':'0 s','refined':f'{theme.GREETER_SETTLE} s'})
    return rows


def profile_get():
    """Perfil atual, anterior e as diferenças entre os dois (tela Profiles)."""
    return {'profile':theme.current_profile(),'previous':previous_profile(),'choices':['minimal','refined'],
            'differences':profile_differences()}


def profile_set(name):
    """Troca o perfil (não faz nada se já for o atual)."""
    if name == theme.current_profile():
        return {**profile_get(),'changed':False},[]
    uninterruptible()
    profiles.switch(name)
    theme.log_action('profile','OK',name)
    return {**profile_get(),'changed':True},[]


# Editores do lw setup: id gravado em [system] editor → nome na tela.
EDITORS={'neovim':'Neovim','vscode':'VSCode'}


def editor_get():
    """O editor escolhido (lw setup) e as opções; um valor desconhecido na config vira aviso."""
    chosen=settings.get('system','editor')
    data={'editor':chosen,'name':EDITORS.get(chosen,chosen),
          'choices':[{'id':key,'name':name} for key,name in EDITORS.items()]}
    return data,([] if chosen in EDITORS else [f'editor desconhecido na config: {chosen} (opções: {", ".join(EDITORS)})'])


def editor_set(name):
    """Grava o editor em [system] editor do config.toml (backup, temp + rename). Não instala nada."""
    result=settings.set_value('system','editor',name)
    data,_=editor_get()
    return {**data,'changed':result['changed'],'backup':result['backup']}


def profile_restore():
    """Volta para o perfil anterior."""
    name=previous_profile()
    if not name:
        raise ValueError('Não há perfil anterior')
    return profile_set(name)


def greeter_sync():
    """Envia agora o tema atual para a tela de login."""
    uninterruptible()
    result=theme.sync_greeter(force=True)
    if result != 'sent':
        raise RuntimeError('O Noctalia não aceitou o pedido de sincronizar')
    return {'result':result},[]


def greeter_auto(value):
    """Liga/desliga o envio automático do tema para a tela de login."""
    flag=theme.STATE/'greeter-sync'
    if value == 'on':
        flag.touch()
    else:
        flag.unlink(missing_ok=True)
    theme.log_action('greeter','OK','automatic sync '+value)
    return {'auto_sync':value == 'on'}


def sync():
    """Reaplica tudo em ordem (wallpaper, paleta, bloqueio, greeter) — o botão SYNC ALL."""
    uninterruptible()
    steps=theme.sync_all()
    return {'steps':steps},[f"{s['step']}: {s['detail']}" for s in steps if s['status'] != 'OK']


def lock_status():
    """Estado do bloqueio com a miniatura do wallpaper."""
    data=lockscreen.status()
    return {**data,'thumb':thumb_of(data['wallpaper'])}


def lock_trial(confirm):
    """Teste real de bloqueio (exige --confirm); o visual anterior volta no fim."""
    if not confirm:
        raise ValueError('Bloquear de verdade pede --confirm')
    # The session stays locked for as long as this waits, and the visuals restore at the end.
    uninterruptible()
    theme.log_action('lock','OK','trial started')
    try:
        message=lockscreen.run_trial()
    except Exception as exc:
        theme.log_action('lock','FAIL',exc)
        raise
    theme.log_action('lock','OK','trial finished; previous visuals restored')
    return {'result':message}


def lock_activate(confirm):
    """Ativa o visual de bloqueio testado (exige --confirm)."""
    if not confirm:
        raise ValueError('Ativar pede --confirm')
    uninterruptible()
    backup=lockscreen.activate()
    theme.log_action('lock','OK','LW lock activated')
    return {'backup':str(backup)}


def lock_update():
    """Refaz o candidato do visual de bloqueio com o tema atual."""
    data={'result':lockscreen.update()}
    theme.log_action('lock','OK','candidate updated')
    return data


def lock_dim(level):
    """Muda o escurecimento do fundo do bloqueio (em %)."""
    data={'dim':lockscreen.set_dim(level/100)}
    theme.log_action('lock','OK',f'background dim {level}%')
    return data


def lock_restore():
    """Volta o visual de bloqueio anterior, com cópia de resgate."""
    data={'rescue':lockscreen.restore()}
    theme.log_action('lock','OK','previous visuals restored')
    return data


def shortcut_set(args):
    """Muda a tecla e/ou o comando de um atalho."""
    data=shortcuts.edit(args.line,args.revision,args.key,args.command,args.file,args.replace)
    theme.log_action('shortcut','OK',data['line'])
    return data


def shortcut_delete(args):
    """Remove um atalho."""
    data=shortcuts.delete(args.line,args.revision,args.file)
    theme.log_action('shortcut','OK','removed '+data['line'])
    return data


def shortcut_restore(args):
    """Volta o arquivo de atalhos para um backup."""
    data=shortcuts.restore(args.backup,args.file)
    theme.log_action('shortcut','OK','restored '+Path(args.backup).name)
    return data


def register(actions,common):
    """Cria os parsers deste módulo; cada um diz que função o executa."""
    def add(group,operation,run,parent=common):
        """Um subcomando com saída JSON."""
        parser=group.add_parser(operation,parents=[parent])
        parser.set_defaults(run=run)
        return parser
    def group(name):
        """Um comando que tem operações (wallpaper list, wallpaper apply…)."""
        return actions.add_parser(name).add_subparsers(dest='operation',required=True)
    add(actions,'status',lambda args: status())
    wallpaper=group('wallpaper')
    add(wallpaper,'list',lambda args: wallpaper_list())
    wallpaper.add_parser('thumbs').set_defaults(run=lambda args: wallpaper_thumbs(),stream=True)
    add(wallpaper,'apply',lambda args: wallpaper_apply(args.path)).add_argument('path')
    # Wallpaper do mês: só troca na primeira vez de cada mês.
    add(wallpaper,'monthly',lambda args: wallpaper_monthly())
    # Troca rápida (Super+W): os wallpapers por cor do destaque e a janela que anda neles.
    add(wallpaper,'groups',lambda args: wallpaper_groups())
    wallpaper.add_parser('quick').set_defaults(run=lambda args: wallpaper_quick(),stream=True)
    # O que aplicar a imagem faria com as cores, sem aplicar (prepara também o desenho).
    add(wallpaper,'preview',lambda args: wallpaper_preview(args.path)).add_argument('path')
    # Destaque escolhido para um wallpaper ("auto" ou um tom em graus da lista da prévia).
    accent=add(wallpaper,'accent',lambda args: wallpaper_accent(args.path,args.hue))
    accent.add_argument('path')
    accent.add_argument('--hue',required=True)
    # Quadro da paleta de um vídeo (segundo, ou "auto" = o meio): paleta, prévia, destaque e desenho saem dele.
    frame=add(wallpaper,'frame',lambda args: wallpaper_frame(args.path,args.at))
    frame.add_argument('path')
    frame.add_argument('--at',default='auto')
    # Traços, cor em etapas e máscara da transição desenho (calcula uma vez; depois vem do cache).
    add(wallpaper,'drawing',lambda args: drawing.prepare(theme.palette_image(theme.wallpaper_file(args.path)),
                                                         theme.monitor_size())).add_argument('path')
    palette=group('palette')
    add(palette,'show',lambda args: palette_show())
    # O esquema escolhido aqui vale também para as próximas trocas de wallpaper.
    regenerate=add(palette,'regenerate',lambda args: palette_regenerate(args.scheme,args.intensity))
    regenerate.add_argument('--scheme',choices=[s.removeprefix('scheme-') for s in theme.SCHEMES])
    regenerate.add_argument('--intensity',choices=list(theme.INTENSITIES))
    add(palette,'restore',lambda args: palette_restore())
    profile=group('profile')
    add(profile,'get',lambda args: profile_get())
    add(profile,'set',lambda args: profile_set(args.name)).add_argument('name',choices=['minimal','refined'])
    add(profile,'restore',lambda args: profile_restore())
    editor=group('editor')
    add(editor,'get',lambda args: editor_get())
    add(editor,'set',lambda args: editor_set(args.name)).add_argument('name',choices=list(EDITORS))
    # Com o VSCode: a extensão clangd e a pasta de exemplo de C/C++ (o lw modules batch --yes já chama).
    add(editor,'prepare',lambda args: __import__('editor').prepare()).set_defaults(
        show=lambda data: '\n'.join(data['lines']) or f'editor {data["editor"]}: nada a preparar')
    # Notificações: quem mostra (lw setup), não perturbe e o que o gui/notifications.qml chama a cada uma.
    notes=group('notifications')
    add(notes,'get',lambda args: notifications.get())
    add(notes,'set',lambda args: notifications.set_daemon(args.name)).add_argument('name',choices=list(notifications.CHOICES))
    add(notes,'apply',lambda args: notifications.apply())
    dnd=add(notes,'dnd',lambda args: notifications.dnd(args.operation,args.notify))
    dnd.add_argument('operation',nargs='?',default='status',choices=['status','on','off','toggle'])
    dnd.add_argument('--notify',action='store_true',help='avisa o novo estado (o atalho usa)')
    receive=add(notes,'receive',lambda args: notifications.receive(args.note,args.replaced))
    receive.add_argument('note')
    receive.add_argument('--replaced',action='store_true')
    greeter=group('greeter')
    add(greeter,'status',lambda args: theme.greeter_status())
    add(greeter,'sync',lambda args: greeter_sync())
    add(greeter,'auto',lambda args: greeter_auto(args.value)).add_argument('value',choices=['on','off'])
    add(actions,'sync',lambda args: sync())
    # --file troca o arquivo de atalhos (testes).
    files=argparse.ArgumentParser(add_help=False,parents=[common])
    files.add_argument('--file',help=argparse.SUPPRESS)
    keys=group('shortcuts')
    add(keys,'list',lambda args: shortcuts.read(args.file),files)
    add(keys,'check',lambda args: shortcuts.check(args.file),files)
    add(keys,'backups',lambda args: shortcuts.backups(args.file),files)
    change=add(keys,'set',shortcut_set,files)
    change.add_argument('--line',type=int,required=True)
    change.add_argument('--revision',required=True)
    change.add_argument('--key',default='')
    change.add_argument('--command',default='')
    change.add_argument('--replace',action='store_true',help='let --command replace a dispatcher or function action')
    drop=add(keys,'delete',shortcut_delete,files)
    drop.add_argument('--line',type=int,required=True)
    drop.add_argument('--revision',required=True)
    add(keys,'restore',shortcut_restore,files).add_argument('backup')
    add(group('backups'),'list',lambda args: backups.listing())
    lock=group('lock')
    add(lock,'status',lambda args: lock_status())
    add(lock,'check',lambda args: {'result':lockscreen.validate()})
    add(lock,'update',lambda args: lock_update())
    add(lock,'restore',lambda args: lock_restore())
    # 35 é o nível claro da TUI; o controle da GUI vai de 55 a 85, de 5 em 5.
    add(lock,'dim',lambda args: lock_dim(args.level)).add_argument('level',type=int,choices=[35,*range(55,90,5)])
    add(lock,'trial',lambda args: lock_trial(args.confirm)).add_argument('--confirm',action='store_true')
    add(lock,'activate',lambda args: lock_activate(args.confirm)).add_argument('--confirm',action='store_true')
