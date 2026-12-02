// drawing.js — os traços da transição desenho, desenhados aos poucos (usado pelo reveal/shell.qml).
//
// Os dados (strokes.json, do extras/theme/drawing.py) ficam aqui, num módulo JS, e não em
// propriedades QML: lidos por uma propriedade "var" durante a animação, cada acesso a um array
// grande custava caro (medido: ~14 ms por quadro só para percorrer as canetas, até 600 ms nos
// quadros cheios); aqui o mesmo trabalho leva menos de 1 ms. A janela guarda só um número (o id).
//
// Cada janela (uma por monitor) tem o seu estado: os traços já em px daquela tela e até onde cada
// caneta desenhou no rascunho e na tinta. Os Canvas nunca são limpos: a cada quadro só o pedaço
// novo de cada traço é pintado.
.pragma library

var data = null;      // o strokes.json lido (comum a todas as telas)
var screens = [];     // estado por janela, indexado pelo id devolvido por create()

// O mesmo ruído determinístico do protótipo e do drawing.py (0..1).
function noise(i) {
    var x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
}

// Lê o texto do strokes.json. Devolve true se há traços para desenhar.
function load(text) {
    try {
        var parsed = JSON.parse(text);
        data = parsed.pens && parsed.pens.length ? parsed : null;
    } catch (e) {
        data = null;
    }
    return data !== null;
}

// Monta os traços para uma tela de width x height px e devolve o id do estado dela.
// Coordenadas do JSON (0..10000) viram px; o rascunho ganha um tremor leve (como no protótipo).
function create(width, height) {
    var sx = width / 10000, sy = height / 10000, base = Math.max(1.1, width / 1250);
    var pens = data.pens.map(function (pen) {
        var start = 0;
        var list = pen.strokes.map(function (s) {
            var n = s.points.length, P = new Array(n), J = new Array(n), cum = [0], len = 0, j;
            for (j = 0; j < n; j += 2) { P[j] = s.points[j] * sx; P[j + 1] = s.points[j + 1] * sy; }
            for (j = 2; j < n; j += 2) { len += Math.hypot(P[j] - P[j - 2], P[j + 1] - P[j - 1]); cum.push(len); }
            for (j = 0; j < n; j++) J[j] = P[j] + (noise(j * 3.7 + len) - .5) * base * 3.2;
            var stroke = { P: P, J: J, cum: cum, len: len, start: start, width: s.width, color: s.color };
            start += len;   // onde o traço começa no caminho total da caneta
            return stroke;
        });
        return { list: list, total: start, ink: 0, sketch: 0 };
    });
    var hatch = data.hatch.map(function (h) {
        return { x: h.x * sx, y: h.y * sy, c: Math.cos(h.angle) * h.length / 2,
                 s: Math.sin(h.angle) * h.length / 2, color: h.color, alpha: h.alpha };
    });
    screens.push({ pens: pens, hatch: hatch, hatchDone: 0, lineWidth: Math.max(.8, width / 1900) });
    return screens.length - 1;
}

// Desenha um pedaço de um traço: do comprimento "from" ao "to" (px ao longo do traço).
// Com pressão, cada segmento tem a sua espessura (fino nas pontas, grosso no meio); os segmentos
// seguidos de mesma espessura (arredondada a 0,2 px) saem num caminho só.
function segment(ctx, s, P, from, to, press) {
    var open = false, current = -1;
    for (var i = 1; i < s.cum.length; i++) {
        var a = s.cum[i - 1], b = s.cum[i];
        if (b <= from) continue;
        if (a >= to) break;
        var d = Math.max(.01, b - a), f0 = Math.max(0, (from - a) / d), f1 = Math.min(1, (to - a) / d);
        var k = (i - 1) * 2, dx = P[k + 2] - P[k], dy = P[k + 3] - P[k + 1];
        var w = press ? Math.round(s.width * (.3 + .95 * Math.sin(Math.PI * Math.min(1, (a + b) / 2 / s.len))) * 5) / 5
                      : s.width * .45;
        if (w !== current) {
            if (open) ctx.stroke();
            ctx.lineWidth = current = w;
            ctx.beginPath();
            ctx.moveTo(P[k] + dx * f0, P[k + 1] + dy * f0);
            open = true;
        }
        ctx.lineTo(P[k] + dx * f1, P[k + 1] + dy * f1);
    }
    if (open) ctx.stroke();
}

// O ponto a "at" px do começo de um traço.
function pointAt(s, at) {
    for (var i = 1; i < s.cum.length; i++) {
        if (s.cum[i] < at) continue;
        var f = (at - s.cum[i - 1]) / Math.max(.01, s.cum[i] - s.cum[i - 1]), k = (i - 1) * 2;
        return [s.P[k] + (s.P[k + 2] - s.P[k]) * f, s.P[k + 1] + (s.P[k + 3] - s.P[k + 1]) * f];
    }
    return [s.P[s.P.length - 2], s.P[s.P.length - 1]];
}

// Avança uma caneta até "amount" (0..1) do comprimento dela, pintando só o que é novo.
// "field" diz qual passada é ("sketch" ou "ink"). Devolve a ponta da caneta ([x, y]) ou null.
function advance(ctx, pen, field, amount, jitter, press, color) {
    var from = pen[field], to = amount * pen.total;
    if (to <= from) return null;
    var tip = null;
    for (var i = 0; i < pen.list.length; i++) {
        var s = pen.list[i];
        if (s.start + s.len <= from) continue;
        if (s.start >= to) break;
        ctx.strokeStyle = color || s.color;
        segment(ctx, s, jitter ? s.J : s.P, from - s.start, to - s.start, press);
        tip = pointAt(s, to - s.start);
    }
    pen[field] = to;
    return amount < 1 ? tip : null;
}

// Rascunho: os traços tremidos, finos, todos na mesma cor clara.
function paintSketch(id, ctx, amount, color) {
    var screen = screens[id];
    ctx.lineCap = "round";
    for (var i = 0; i < screen.pens.length; i++) advance(ctx, screen.pens[i], "sketch", amount, true, false, color);
}

// Hachura (até "hatchAmount" do total) e tinta com pressão (até "inkAmount" de cada caneta).
// Devolve as pontas das canetas que ainda estão andando, como [x0, y0, x1, y1, …] (NaN = parada).
function paintInk(id, ctx, inkAmount, hatchAmount) {
    var screen = screens[id], upto = Math.floor(hatchAmount * screen.hatch.length);
    ctx.lineCap = "round";
    ctx.lineWidth = screen.lineWidth;
    for (var i = screen.hatchDone; i < upto; i++) {
        var h = screen.hatch[i];
        ctx.globalAlpha = h.alpha;
        ctx.strokeStyle = h.color;
        ctx.beginPath(); ctx.moveTo(h.x - h.c, h.y - h.s); ctx.lineTo(h.x + h.c, h.y + h.s); ctx.stroke();
    }
    screen.hatchDone = Math.max(screen.hatchDone, upto);
    ctx.globalAlpha = 1;
    var tips = [];
    for (var p = 0; p < screen.pens.length; p++) {
        var tip = advance(ctx, screen.pens[p], "ink", inkAmount, false, true, "");
        tips.push(tip ? tip[0] : NaN, tip ? tip[1] : NaN);
    }
    return tips;
}
