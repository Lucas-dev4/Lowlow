"""Traços do desenho de um wallpaper: calculados uma vez e guardados em cache."""
# drawing.py — o que a transição "desenho" (gui/reveal) precisa de cada imagem.
#
# A referência do algoritmo é a função trace() de docs/prototipos/lw-wallpaper-desenho.html;
# este arquivo dá o mesmo resultado (conferido pixel a pixel contra um port literal dela).
#
# O caminho, numa imagem cortada como o Noctalia corta (cobrindo a tela) em 640 px de largura:
#   1. edges()    luminância normalizada → blur leve → Sobel → afinamento → limiares forte/fraco
#   2. trace()    a partir de cada borda forte, anda vizinho a vizinho nos dois sentidos
#   3. compute()  alisa cada traço, descarta rabiscos, tira cor e espessura
#   4. pens()     reparte em 8 canetas, cada uma seguindo para o traço mais perto
#   5. hatching() riscos curtos nas áreas escuras
#   6. flat.png (a imagem em 6 cores) e mask.png (ruído no alfa, para o MultiEffect)
#
# Por que ImageChops.offset + ImageMath: o gradiente precisa de ponto flutuante. O Kernel do Pillow
# só trabalha em 8 bits e perde as bordas fracas (~250 traços onde o certo é ~500). Com imagens "F"
# deslocadas de 1 px e somadas pelo ImageMath, todo o trabalho por pixel fica em C; o Python só
# percorre os pixels de borda (poucos) no rastreio. Tempo medido: 0,08 a 0,54 s por imagem.
#
# Cache: ~/.cache/rice-minimal/drawing/<hash>/, com hash de caminho real + tamanho + data da imagem
# + tamanho do monitor + VERSION. A pasta é montada em outra temporária e renomeada de uma vez:
# quem lê nunca vê uma pasta pela metade.
#
# Formato do strokes.json (coordenadas inteiras 0..10000 nos dois eixos, relativas à tela):
#   {"version": 1, "size": [W, H],              tamanho lógico do monitor usado no cálculo
#    "pens": [                                  8 canetas, desenhadas ao mesmo tempo
#      {"length": px,                           soma dos comprimentos (para dividir o tempo)
#       "strokes": [                            na ordem em que a caneta passa
#         {"points": [x, y, x, y, …],
#          "color": "#rrggbb",                  tom do pixel do meio do traço, clareado
#          "width": px}]}],                     espessura base em px do monitor
#    "hatch": [                                 na ordem de desenho (diagonal, de cima à esquerda)
#      {"x", "y", "angle": rad, "length": px, "color": "#rrggbb", "alpha": 0..1}]}
import array
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import time

# Mudar qualquer número que altere a saída exige subir VERSION (senão o cache antigo é reaproveitado).
VERSION = 1
CACHE = Path(os.environ.get('XDG_CACHE_HOME', Path.home()/'.cache'))/'rice-minimal/drawing'
WORK = 640          # largura de trabalho das bordas (a altura segue o formato do monitor)
FLAT = 240          # largura da imagem em 6 cores (a GUI amplia suave)
MASK = 96           # largura da máscara de ruído
PENS = 8            # canetas desenhando ao mesmo tempo
LIMIT = 2600        # traços no máximo (os mais longos ficam)
# Percentis da magnitude do gradiente: acima de STRONG um traço pode começar; acima de WEAK ele
# continua. Medido em 7 wallpapers: 84/62 dá ~40% mais traços e 80/55 quase o dobro, no mesmo
# tempo, mas em imagens cheias de detalhe vira emaranhado de rabiscos. Ficou o do protótipo.
STRONG = .88
WEAK = .68
MIN_POINTS = 12     # traço com menos pontos (px de trabalho) é descartado já no rastreio
FILES = ('strokes.json', 'flat.png', 'mask.png')


def key(path, size):
    """Hash da imagem (caminho real, tamanho, data) + tamanho do monitor + versão do algoritmo."""
    info = path.stat()
    text = f'{path.resolve()}:{info.st_size}:{info.st_mtime_ns}:{size[0]}x{size[1]}:v{VERSION}'
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def noise(i):
    """O mesmo ruído determinístico do protótipo (R): 0..1, sempre igual para o mesmo i."""
    x = math.sin(i*127.1+311.7)*43758.5453
    return x-math.floor(x)


def ink(r, g, b):
    """Cor da tinta: o tom do pixel, clareado até o canal mais forte chegar perto de 215.

    Assim a tinta aparece no papel escuro mesmo onde a imagem é escura, sem perder o tom."""
    k = max(1, 215/max(r, g, b, 1))
    return min(255, int(r*k)), min(255, int(g*k)), min(255, int(b*k))


def hexcolor(rgb):
    """(r, g, b) → "#rrggbb"."""
    return '#%02x%02x%02x' % rgb


def floats(image):
    """Os pixels de uma imagem "F" numa array de floats (rápido, sem getdata)."""
    values = array.array('f')
    values.frombytes(image.tobytes('raw', 'F'))
    return values


def edges(fitted):
    """Bordas afinadas da imagem de trabalho.

    Devolve (luminância normalizada, magnitude do gradiente, mapa de bordas, limiar forte):
    as três primeiras são listas planas (índice = y*largura + x); no mapa, 1 = borda."""
    from PIL import Image, ImageChops, ImageMath
    ew, eh = fitted.size
    # Luminância em float (0..1), com os mesmos pesos do protótipo.
    r, g, b = (c.convert('F') for c in fitted.split())
    lum = ImageMath.lambda_eval(lambda d: (d['r']*.3+d['g']*.59+d['b']*.11)/255, r=r, g=g, b=b)
    # Autocontraste (o mais escuro vira 0, o mais claro 1) e gama 0,55, que abre os escuros.
    # O piso de 0,05 no intervalo evita inflar o ruído de uma imagem quase lisa.
    lo, hi = lum.getextrema()
    span = max(.05, hi-lo)
    norm = ImageMath.lambda_eval(lambda d: ((d['l']-lo)/span)**.55, l=lum)

    def at(image, dx, dy):
        """A imagem deslocada: o pixel (x, y) passa a ter o valor de (x+dx, y+dy).

        O offset dá a volta nas beiradas; por isso a faixa de 2 px da borda é zerada depois."""
        return ImageChops.offset(image, -dx, -dy)
    # Blur leve em cruz: centro com peso 4, os 4 vizinhos com peso 1.
    blur = ImageMath.lambda_eval(lambda d: (d['c']*4+d['w']+d['e']+d['n']+d['s'])/8,
                                 c=norm, w=at(norm, -1, 0), e=at(norm, 1, 0), n=at(norm, 0, -1), s=at(norm, 0, 1))
    # Sobel: os 8 vizinhos de cada pixel, combinados em gradiente horizontal (gx) e vertical (gy).
    n = {(dx, dy): at(blur, dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy}
    gx = ImageMath.lambda_eval(lambda d: d['a']+2*d['b']+d['c']-d['e']-2*d['f']-d['h'],
                               a=n[1, -1], b=n[1, 0], c=n[1, 1], e=n[-1, -1], f=n[-1, 0], h=n[-1, 1])
    gy = ImageMath.lambda_eval(lambda d: d['a']+2*d['b']+d['c']-d['e']-2*d['f']-d['h'],
                               a=n[-1, 1], b=n[0, 1], c=n[1, 1], e=n[-1, -1], f=n[0, -1], h=n[1, -1])
    mag = ImageMath.lambda_eval(lambda d: (d['x']*d['x']+d['y']*d['y'])**.5, x=gx, y=gy)
    values = floats(mag)
    # A faixa de 2 px na beirada fica de fora, como no protótipo (e o deslocamento dá a volta nela).
    for y in range(eh):
        if y < 2 or y >= eh-2:
            values[y*ew:(y+1)*ew] = array.array('f', bytes(4*ew))
        else:
            values[y*ew:y*ew+2] = values[(y+1)*ew-2:(y+1)*ew] = array.array('f', (0, 0))
    mag = Image.frombytes('F', (ew, eh), values.tobytes())
    # Limiares pelos percentis de uma amostra (1 pixel a cada 7), com pisos para imagens lisas.
    sample = sorted(values[k] for k in range(0, len(values), 7))
    strong = max(.08, sample[int(len(sample)*STRONG)])
    weak = max(.04, sample[int(len(sample)*WEAK)])
    # Afinamento: a borda fica só no pixel que é o máximo na direção do gradiente, para cada
    # traço ter 1 px de largura. A direção cai em 4 setores de 45° (fronteiras em 22,5°), e
    # cada setor compara o pixel com os dois vizinhos daquela direção. Abaixo de "fraco" não entra.
    t = math.tan(math.pi/8)
    thin = Image.new('F', (ew, eh), 0)
    sectors = (
        ((1, 0), lambda d: abs(d['y']) <= abs(d['x'])*t),            # gradiente ~horizontal
        ((0, 1), lambda d: abs(d['x']) < abs(d['y'])*t),             # ~vertical
        ((1, 1), lambda d: (abs(d['y']) > abs(d['x'])*t)*(abs(d['x']) >= abs(d['y'])*t)*(d['x']*d['y'] > 0)),
        ((-1, 1), lambda d: (abs(d['y']) > abs(d['x'])*t)*(abs(d['x']) >= abs(d['y'])*t)*(d['x']*d['y'] <= 0)),
    )
    for (a, b), inside in sectors:
        sector = ImageMath.lambda_eval(inside, x=gx, y=gy)
        peak = ImageMath.lambda_eval(lambda d: d['s']*(d['m'] >= d['p'])*(d['m'] >= d['q'])*(d['m'] >= weak),
                                     s=sector, m=mag, p=at(mag, a, b), q=at(mag, -a, -b))
        thin = ImageMath.lambda_eval(lambda d: d['t']+d['p'], t=thin, p=peak)
    edge = bytearray(int(v > .5) for v in floats(thin))
    # Zera de novo a beirada: o rastreio pode olhar 1 vizinho além sem sair da imagem.
    for y in range(eh):
        if y < 2 or y >= eh-2:
            edge[y*ew:(y+1)*ew] = bytes(ew)
        else:
            edge[y*ew:y*ew+2] = b'\0\0'
            edge[(y+1)*ew-2:(y+1)*ew] = b'\0\0'
    return floats(norm), values, edge, strong


def trace(edge, mag, strong, ew):
    """Rastreia os traços, cada um como lista plana x, y, x, y… em px de trabalho.

    Só começa em borda forte; dali segue qualquer borda (forte ou fraca) vizinho a vizinho, primeiro
    para um lado e depois para o outro (histerese). Cada pixel visitado vira 2 e não é reusado.
    Devolve os LIMIT traços mais longos."""
    dirs = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
    steps = [a+b*ew for a, b in dirs]
    # Ordem de busca relativa à última direção: reto, 45° para cada lado, 90°, 135° e por fim voltar.
    order = (0, 1, 7, 2, 6, 3, 5, 4)

    def walk(k, pts):
        """Anda a partir de k enquanto houver vizinho de borda ainda não visitado."""
        last = 0
        while True:
            for s in order:
                di = (last+s) % 8
                nk = k+steps[di]
                if edge[nk] == 1:
                    edge[nk] = 2
                    k = nk
                    pts.append(k)
                    last = di
                    break
            else:
                return
    paths = []
    # Em ordem de varredura, como no protótipo (o resultado depende da ordem das sementes).
    for k in [k for k, v in enumerate(edge) if v]:
        if edge[k] != 1 or mag[k] < strong:
            continue
        edge[k] = 2
        ahead, back = [k], []
        walk(k, ahead)
        walk(k, back)
        line = back[::-1]+ahead      # de uma ponta à outra, passando pela semente
        if len(line) >= MIN_POINTS:
            paths.append([c for p in line for c in (p % ew, p//ew)])
    paths.sort(key=len, reverse=True)
    return paths[:LIMIT]


def smooth(p):
    """Tira o serrilhado do pixel: 3 passes de média 1-2-1 e um ponto a cada dois.

    As pontas não se movem; o último ponto sempre fica, para o traço não encurtar."""
    q = [float(v) for v in p]
    for _ in range(3):
        t = q[:]
        for j in range(2, len(q)-2):          # lista plana: j-2/j+2 é a mesma coordenada do vizinho
            t[j] = (q[j-2]+2*q[j]+q[j+2])/4
        q = t
    out = [v for j in range(0, len(q), 4) for v in (q[j], q[j+1])]
    if (len(q)-2) % 4:
        out += q[-2:]
    return out


def pens(strokes, big):
    """Reparte os traços em PENS canetas e ordena cada uma pelo vizinho mais próximo.

    Os traços chegam do mais longo ao mais curto; o rodízio dá a cada caneta uma mistura parecida.
    Cada caneta começa no seu traço mais longo e sempre segue para o traço cuja ponta (qualquer uma;
    se for a de trás, o traço é invertido) está mais perto de onde ela parou: a mão não pula pela
    tela. A distância de um traço curto pesa até 3x, para os longos virem primeiro."""
    pool = [strokes[i::PENS] for i in range(PENS)]
    result = []
    for rest in pool:
        if not rest:
            result.append([])
            continue
        current = rest.pop(0)
        chosen = [current]
        weight = [1+(1-min(1, s['len']/big))*2 for s in rest]
        while rest:
            ex, ey = current['sp'][-2], current['sp'][-1]
            best, bi, flip = 1e30, 0, False
            for i, s in enumerate(rest):
                sp, w = s['sp'], weight[i]
                a = ((sp[0]-ex)**2+(sp[1]-ey)**2)*w
                if a < best:
                    best, bi, flip = a, i, False
                b = ((sp[-2]-ex)**2+(sp[-1]-ey)**2)*w
                if b < best:
                    best, bi, flip = b, i, True
            current = rest.pop(bi)
            weight.pop(bi)
            if flip:
                sp = current['sp']
                current['sp'] = [c for j in range(len(sp)-2, -1, -2) for c in (sp[j], sp[j+1])]
            chosen.append(current)
        result.append(chosen)
    return result


def hatching(norm, rgb, ew, eh, sx, sy):
    """Hachura nas áreas escuras: riscos curtos a -45°, cruzados onde é mais escuro.

    Uma grade de 9 px de trabalho, com um tremor em cada ponto. Entra onde a luminância
    normalizada fica entre 0,07 e 0,4 (o preto chapado fica liso), em ~65% dos pontos; abaixo de
    0,16, metade ganha um segundo risco cruzado. Quanto mais escuro, mais opaco. Devolve tuplas
    (ordem, x, y, ângulo, comprimento, cor, alfa) em px do monitor, já na ordem de desenho."""
    out, st = [], 9
    for y in range(st, eh-st, st):
        for x0 in range(st, ew-st, st):
            jx = round((noise(x0*3+y)-.5)*st)
            jy = round((noise(x0+y*5)-.5)*st)
            k = (y+jy)*ew+x0+jx
            v = norm[k]
            if v > .4 or v < .07 or noise(k+9) < .35:
                continue
            color = hexcolor(ink(*rgb[k*3:k*3+3]))
            alpha = round(.1+(.4-v)*.45, 3)
            length = st*(.7+noise(k+2)*.6)*sx
            angle = -math.pi/4+(noise(k+5)-.5)*.35
            px, py = (x0+jx)*sx, (y+jy)*sy
            # Ordem x+y: a hachura avança em diagonal, do canto de cima à esquerda.
            out.append((x0+y+noise(k+3)*40, px, py, angle, length, color, alpha))
            if v < .16 and noise(k+11) < .5:
                out.append((x0+y+50+noise(k+4)*40, px, py, angle+math.pi/2, length*.7, color, alpha))
    out.sort(key=lambda h: h[0])
    return out


def compute(path, size):
    """Calcula tudo para uma imagem e um monitor: (dados do strokes.json, flat, máscara, nº de traços).

    Erro de imagem ilegível vira ValueError (o envelope do lw mostra como "invalid")."""
    from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
    W, H = size
    ew, eh = WORK, max(8, round(WORK*H/W))
    try:
        with Image.open(path) as image:
            image.draft('RGB', (ew*2, eh*2))   # JPEG grande decodifica já reduzido (bem mais rápido)
            source = image.convert('RGB')
    except UnidentifiedImageError as exc:
        raise ValueError(f'Não é uma imagem: {path.name}. O desenho precisa de PNG, JPG, WebP, BMP, GIF ou TIFF; vídeo não é aceito.') from exc
    # O mesmo corte do Noctalia: cobre a tela inteira, centralizado, sem distorcer.
    fitted = ImageOps.fit(source, (ew, eh), Image.Resampling.BILINEAR)
    rgb = fitted.tobytes()
    norm, mag, edge, strong = edges(fitted)
    sx, sy = W/ew, H/eh                     # px de trabalho → px do monitor
    lw, big = max(1.1, W/1250), W*.22       # espessura base; "traço grande" = 22% da largura
    strokes = []
    for raw in trace(edge, mag, strong, ew):
        p = smooth(raw)
        sp = [v*(sx if j % 2 == 0 else sy) for j, v in enumerate(p)]
        length = sum(math.hypot(sp[j]-sp[j-2], sp[j+1]-sp[j-1]) for j in range(2, len(sp), 2))
        chord = math.hypot(sp[-2]-sp[0], sp[-1]-sp[1])
        # Rabisco: curto e enrolado (percorre mais que o dobro da distância entre as pontas).
        if length < big*.35 and length/max(1, chord) > 2.1:
            continue
        # A cor vem do pixel do meio do traço.
        m = (len(p) >> 2) << 1
        o = (round(p[m+1])*ew+round(p[m]))*3
        # Espessura pelo comprimento: de 0,7x (curto) a 1,9x (22% da tela ou mais) da base.
        strokes.append({'sp': sp, 'len': length, 'w': round(lw*(.7+min(1, length/big)*1.2), 2),
                        'color': hexcolor(ink(*rgb[o:o+3]))})
    # Saída em coordenadas 0..10000, independentes da resolução da janela que desenha.
    nx, ny = 10000/W, 10000/H
    data = {'version': VERSION, 'size': [W, H], 'pens': [], 'hatch': []}
    for chosen in pens(strokes, big):
        data['pens'].append({'length': round(sum(s['len'] for s in chosen)),
                             'strokes': [{'points': [round(v*(nx if j % 2 == 0 else ny)) for j, v in enumerate(s['sp'])],
                                          'color': s['color'], 'width': s['w']} for s in chosen]})
    data['hatch'] = [{'x': round(px*nx), 'y': round(py*ny), 'angle': round(a, 3), 'length': round(l, 1), 'color': c, 'alpha': al}
                     for _, px, py, a, l, c, al in hatching(norm, rgb, ew, eh, sx, sy)]
    # "Cor em etapas": a imagem em 6 cores (median cut refinado por k-means) e um blur leve,
    # para as manchas não terem serrilhado quando a GUI amplia.
    fh = max(4, round(FLAT*H/W))
    flat = ImageOps.fit(source, (FLAT, fh), Image.Resampling.BILINEAR)
    flat = flat.quantize(6, method=Image.Quantize.MEDIANCUT, kmeans=4).convert('RGB').filter(ImageFilter.GaussianBlur(1))
    return data, flat, mask(max(4, round(MASK*H/W))), len(strokes)


def mask(mh):
    """A máscara do MultiEffect: branco, com o ruído no canal alfa (MASK x mh px).

    Mesma fórmula do protótipo: ondas senoidais + ruído (55%) somados à distância do centro (45%).
    O alfa é o inverso, esticado para 0..255: o centro e as cristas do ruído têm alfa alto e
    aparecem primeiro quando o maskThresholdMin desce; as beiradas por último, como mancha d'água."""
    from PIL import Image
    v = [0.0]*(MASK*mh)
    for j in range(mh):
        for i in range(MASK):
            nz = (.5+.22*math.sin(i*.21+j*.13)+.15*math.sin(i*.07-j*.19+1.3)+.08*noise(i*7+j*3))
            dc = math.hypot(i/MASK-.5, (j/mh-.5)*.56)*1.3
            v[j*MASK+i] = nz*.55+dc*.45
    lo, hi = min(v), max(v)
    alpha = Image.frombytes('L', (MASK, mh), bytes(round(255*(hi-x)/(hi-lo)) for x in v))
    image = Image.new('RGBA', (MASK, mh), (255, 255, 255, 255))
    image.putalpha(alpha)
    return image


def prepare(path, size=None):
    """Garante o desenho da imagem em cache e devolve os caminhos, a contagem e o tempo gasto.

    É a entrada pública: `lw wallpaper drawing`, a prévia (W2) e theme.reveal() (W3) chamam esta.
    size é o tamanho lógico do monitor (padrão: o monitor em foco, por theme.monitor_size()).
    Imagem que não existe → FileNotFoundError; que não é imagem → ValueError."""
    started = time.monotonic()
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f'imagem não encontrada: {path}')
    if size is None:
        from theme import theme   # aqui dentro: theme.py também importa este arquivo
        size = theme.monitor_size()
    folder = CACHE/key(path, size)
    cached = all((folder/name).is_file() for name in FILES)
    if not cached:
        data, flat, mask_image, _ = compute(path, size)
        CACHE.mkdir(parents=True, exist_ok=True)
        # Escrita atômica: tudo numa pasta temporária ao lado, depois um rename só.
        temporary = Path(tempfile.mkdtemp(dir=CACHE, prefix='.tmp-'))
        try:
            (temporary/'strokes.json').write_text(json.dumps(data, separators=(',', ':')))
            flat.save(temporary/'flat.png')
            mask_image.save(temporary/'mask.png')
            if folder.exists():
                shutil.rmtree(folder)   # incompleta (de uma versão anterior que caiu no meio)
            os.rename(temporary, folder)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    data = json.loads((folder/'strokes.json').read_text())
    count = sum(len(p['strokes']) for p in data['pens'])
    hatch = len(data['hatch'])
    return {'dir': str(folder), **{name.split('.')[0]: str(folder/name) for name in FILES},
            'count': count, 'hatch': hatch, 'cached': cached, 'size': list(size),
            'seconds': round(time.monotonic()-started, 3)}
