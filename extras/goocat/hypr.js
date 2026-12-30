// SPDX-License-Identifier: GPL-3.0-or-later
// O gato do Goo Shell fora do GNOME: GTK4 + gtk4-layer-shell. Substitui figure.js, cat.js e life.js; o resto é o original.
import Cairo from 'cairo';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Gdk from 'gi://Gdk?version=4.0';
import Gtk from 'gi://Gtk?version=4.0';
import Layer from 'gi://Gtk4LayerShell?version=1.0';
import System from 'system';
import {Act} from './act.js';
import {LOOKS, lift, shapes} from './cat/draw.js';
import {LANDS, MOVES} from './cat/moves.js';
import {paint} from './cat/paint-cairo.js';
import {FLOOR, HIGH, WIDE} from './cat/size.js';
import {BALL, drawBall, drawBowl, drawHearts, drawNotes} from './coisas.js';
import {now} from './day.js';
import {Perch} from './perch.js';
import {does, holds} from './quirks.js';

// ── ajustes ──
const U = 1.35;                 // tamanho: pixels por unidade (o gato sentado tem 45 de altura)
const pause = Number(ARGV.find(a => a.startsWith('pause='))?.slice(6)) || 80;
const PAUSE = [pause / 2, pause * 1.5];        // segundos entre uma ação e outra (cat_pause no config.toml do LW)
const START = 0.85;             // onde aparece: 0 = esquerda, 1 = direita
const ROAM = 220;               // até quantos pixels ele anda para cada lado por passeio
const WALK = 0.35;              // chance de a ação ser um passeio, mesmo nos dias em que ele acorda com preguiça ou de mau humor
const PLAY = 0.35;              // chance de a ação ser uma brincadeira: novelo, vaga-lume, corrida ou chamar você
const DANCE = 0.6;              // com música tocando, a chance de ele dançar
const TOUCHES = 4;              // toques do mouse nele (entrar ou clicar) em 4 segundos para ele sair atrás do cursor
const CHASE = 15;               // segundos que a perseguição dura
const SPEED = 420;              // pixels por segundo, no máximo, correndo atrás do mouse
const BREATH = 5;               // segundos de cada respiração dormindo; o zZ sobe e some nesse ritmo
const DREAM = 100;              // ms por quadro dormindo: menos quadros, porque isso dura a noite toda
const FRAME = 33;               // ms por quadro, só enquanto se mexe

const BODY = [52, 47];          // a parte que recebe clique, como no original
const W = Math.ceil(WIDE * U), H = Math.ceil(HIGH * U);
const awake = ARGV.includes('awake');
let look = ARGV.includes('snow') ? LOOKS.snow : LOOKS.ink;

const later = (ms, fn) => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
    fn();
    return GLib.SOURCE_REMOVE;
});

Gtk.init();
if (!Layer.is_supported()) {
    printerr('goocat: sem layer-shell. Rode pelo comando goocat, dentro do Hyprland.');
    System.exit(1);
}

const css = new Gtk.CssProvider();
css.load_from_string('window.goocat { background: none; box-shadow: none; }');
Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER);

// Uma faixa transparente na borda de baixo; só o corpo do gato recebe o mouse, o resto deixa passar.
const win = new Gtk.Window({decorated: false, css_classes: ['goocat']});
win.set_default_size(1, H);
Layer.init_for_window(win);
Layer.set_namespace(win, 'goocat');
Layer.set_layer(win, Layer.Layer.TOP);
for (const edge of [Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT])
    Layer.set_anchor(win, edge, true);
Layer.set_keyboard_mode(win, Layer.KeyboardMode.NONE);

const fixed = new Gtk.Fixed({overflow: Gtk.Overflow.HIDDEN});
const area = new Gtk.DrawingArea({content_width: W, content_height: H});
fixed.put(area, 0, 0);
const R = Math.ceil((BALL + 2) * U);            // meia largura do quadro do novelo
const yarn = new Gtk.DrawingArea({content_width: 2 * R, content_height: 2 * R, visible: false});
fixed.put(yarn, 0, 0);
win.set_child(fixed);

const perch = new Perch('gone');
const BREATHS = Math.round(BREATH * 1000 / DREAM);
let breath = 0;                 // o quadro da respiração; o 0 é a mesma pose em que ele se deita
const asleep = () => perch.held === 'sleep' && perch.still;
function draw(cr, p, sunk) {
    cr.translate(WIDE / 2 * U, FLOOR * U);
    cr.scale(U, U * Math.max(0.02, 1 - sunk));
    if (sunk < 1) {
        const list = shapes(p, look);
        cr.translate(0, -lift(list, HIGH - FLOOR));
        paint(cr, list);
    }
}

// desenhar o gato custa caro, e dormindo ele repete a mesma respiração: cada quadro é desenhado uma vez e guardado
let frames = {};
function sleeping(yaw) {
    const zoom = area.get_scale_factor();
    if (frames.look !== look || frames.yaw !== yaw || frames.zoom !== zoom)
        frames = {look, yaw, zoom, list: []};
    if (!frames.list[breath]) {
        const image = new Cairo.ImageSurface(Cairo.Format.ARGB32, W * zoom, H * zoom), cr = new Cairo.Context(image);
        cr.scale(zoom, zoom);
        draw(cr, {...MOVES.doze.at(breath / BREATHS), yaw}, 0);
        cr.$dispose();
        frames.list[breath] = image;
    }
    return frames.list[breath];
}

// o que aparece junto com um movimento
function things(cr) {
    const t = perch._t;
    cr.translate(WIDE / 2 * U, FLOOR * U);
    cr.scale(U, U);
    if (perch.move === 'rub')
        drawHearts(cr, look, t);
    else if (perch.move === 'sway')
        drawNotes(cr, look, GLib.get_monotonic_time() / 1e6);
    if (bowl)
        drawBowl(cr, look, 27, bowl);
}
let bowl = 0;                   // quanto se vê da tigela, de 0 a 1

area.set_draw_func((_, cr) => {
    const p = perch.pose();
    if (asleep()) {
        const image = sleeping(p.yaw), {zoom} = frames;
        cr.scale(1 / zoom, 1 / zoom);
        cr.setSourceSurface(image, 0, 0);
        cr.paint();
    } else {
        cr.save();
        draw(cr, p, perch.sunk);
        cr.restore();
        things(cr);
    }
    cr.$dispose();
});

let width = 0, home = 0, at = null;     // largura da faixa; o meio do gato sem contar o que andou; onde está desenhado
const middle = () => home + perch.x * U;

function place() {
    const x = Math.round(middle() - W / 2);
    if (x !== at)
        fixed.move(area, at = x, 0);
    const region = new Cairo.Region();
    if (perch.held !== 'gone')
        region.unionRectangle({x: Math.round(x + (WIDE - BODY[0]) / 2 * U), y: Math.round((FLOOR - BODY[1]) * U),
            width: Math.round(BODY[0] * U), height: Math.round(BODY[1] * U)});
    if (ball)
        region.unionRectangle({x: Math.round(ball.x - R), y: Math.round(FLOOR * U + ball.y - R), width: 2 * R, height: 2 * R});
    win.get_surface()?.set_input_region(region);
}

// ── o que move o gato: desenha só enquanto algo muda ──
let ticker = 0;
const figure = {
    unit: U,
    go() {
        if (ticker || perch.still && !hunt && !game)
            return;
        let last = GLib.get_monotonic_time();
        ticker = GLib.timeout_add(GLib.PRIORITY_DEFAULT, FRAME, () => {
            const time = GLib.get_monotonic_time();
            const dt = Math.min(0.1, (time - last) / 1e6);
            hunt ? chase(dt) : game?.(dt);
            roll(dt);
            perch.tick(dt);
            bowl = Math.max(0, Math.min(1, bowl + (perch.move === 'eat' ? dt : -dt) * 4));
            last = time;
            place();
            area.queue_draw();
            if (!perch.still || hunt || game || ball || bowl)
                return GLib.SOURCE_CONTINUE;
            ticker = 0;
            act.rested();
            dream();
            return GLib.SOURCE_REMOVE;
        });
    },
};
const act = new Act({figure, perch, get available() {
    return perch.held !== 'gone';
}});

// ── atrás do mouse: longe do corpo a janela não recebe o cursor, então quem diz onde ele está é o Hyprland ──
const socket = `${GLib.getenv('XDG_RUNTIME_DIR')}/hypr/${GLib.getenv('HYPRLAND_INSTANCE_SIGNATURE')}/.socket.sock`;
const client = new Gio.SocketClient({timeout: 1});
let hunt = null;                // {until, x, y}: o cursor, a partir do canto de cima da faixa
let touches = [];

function cursor(then) {
    client.connect_async(Gio.UnixSocketAddress.new(socket), null, (_, res) => {
        try {
            const link = client.connect_finish(res);
            link.get_output_stream().write_all('cursorpos', null);
            link.get_input_stream().read_bytes_async(64, GLib.PRIORITY_DEFAULT, null, (stream, got) => {
                let point = null;
                try {
                    point = new TextDecoder().decode(stream.read_bytes_finish(got).toArray()).match(/(-?\d+), *(-?\d+)/);
                    link.close(null);
                } catch (e) {
                    logError(e, 'goocat: cursorpos');
                }
                then(point && [Number(point[1]), Number(point[2])]);
            });
        } catch (e) {
            printerr(`goocat: não consegui perguntar ao Hyprland onde está o mouse: ${e.message}`);
            then(null);
        }
    });
}

function touched() {
    if (hunt)
        return;
    const time = GLib.get_monotonic_time() / 1e6;
    touches = [...touches.filter(t => time - t < 4), time];
    if (touches.length < TOUCHES)
        return;
    touches = [];
    act.stop();
    game = null;
    drop();
    perch.drop();
    if (perch.held === 'sleep')
        perch.hold('sit');      // acordou, e não gostou
    hunt = {until: time + CHASE};
    follow();
}

function follow() {
    cursor(point => {
        if (!point || GLib.get_monotonic_time() / 1e6 > hunt.until)
            return calm();
        const {x, y, height} = win.get_display().get_monitor_at_surface(win.get_surface()).get_geometry();
        hunt.x = point[0] - x;
        hunt.y = point[1] - (y + height - H);
        figure.go();
        later(50, follow);
    });
}

function calm() {
    hunt = null;
    if (perch.move === 'dash')
        halt();
    perch.look(0, 0);
    perch.turn();
    act.run([{play: 'perk'}, {play: 'wash'}], null, rest);
}

// para de correr e volta à pose
function halt() {
    perch._leave(0.25);
    perch.move = null;
    perch._t = 0;
    perch.turn();
}

function chase(dt) {
    if (hunt?.x === undefined || perch.move && perch.move !== 'dash')
        return;                 // o que começou ele termina: o bote, acordar
    const goal = Math.max(W / 2, Math.min(width - W / 2, hunt.x)), off = goal - middle(), far = Math.abs(off);
    perch.look((hunt.x - middle()) / (24 * U), (hunt.y - (FLOOR - 32) * U) / (20 * U));
    if (far < (perch.move ? 12 : 30) * U) {
        if (perch.move)
            halt();
        else if (hunt.y > -20 && perch._blend >= 1)     // ao alcance: bote; mais alto que isso, ele senta embaixo e encara
            perch.play(Math.random() < 0.5 ? 'pounce' : Math.random() < 0.5 ? 'dabLeft' : 'dabRight');
        return;
    }
    dash(off, dt, SPEED);
}

// um quadro de corrida para o lado de `off`, que é quanto falta em pixels
function dash(off, dt, most) {
    if (perch.move !== 'dash') {
        perch._leave(0.2);
        Object.assign(perch, {move: 'dash', _rounds: Infinity, _next: null, _t: 0, _left: 0});
    }
    perch.turn(Math.sign(off) * 1.35);
    const far = Math.abs(off), speed = Math.min(most, Math.max(120, far * 2.5)), {speed: pace, seconds} = MOVES.dash;
    const step = Math.min(far, speed * dt * Math.max(0, Math.cos(perch._side - perch._yaw)));
    perch.x += Math.sign(off) * step / U;
    // as patas acompanham o chão; perch.tick() já soma dt / seconds
    perch._t = Math.max(0, perch._t + step / U / (pace * seconds) - dt / seconds) % 1;
}

// ── o novelo: cai, quica, rola e para; o gato e o mouse empurram ──
let ball = null;                // {x, y, vx, vy, angle, fade}: y para baixo a partir do chão, sempre <= -BALL * U
const LOWEST = -BALL * U;
yarn.set_draw_func((_, cr) => {
    if (ball) {
        cr.translate(R, R);
        cr.scale(U, U);
        drawBall(cr, look, ball.angle, ball.fade);
    }
    cr.$dispose();
});

function push(vx, vy) {
    Object.assign(ball, {vx, vy});
}

function drop() {
    ball = null;
    yarn.visible = false;
}

function roll(dt) {
    if (!ball)
        return;
    const x = ball.x;
    ball.vy += 1500 * dt;
    ball.x += ball.vx * dt;
    ball.y += ball.vy * dt;
    if (ball.y >= LOWEST) {
        ball.y = LOWEST;
        ball.vy = ball.vy > 90 ? -ball.vy * 0.5 : 0;
        ball.vx *= Math.max(0, 1 - dt * 1.1);
        if (Math.abs(ball.vx) < 8)
            ball.vx = 0;
    }
    if (ball.x < R || ball.x > width - R) {
        ball.x = Math.max(R, Math.min(width - R, ball.x));
        ball.vx *= -0.7;
    }
    ball.angle += (ball.x - x) / (BALL * U);
    if (ball.leaving && (ball.fade -= dt) <= 0)
        return drop();
    fixed.move(yarn, Math.round(ball.x - R), Math.round(FLOOR * U + ball.y - R));
    yarn.queue_draw();
}

// ── brincadeiras: `game` anda um quadro por vez, no lugar da rotina, até se dar por terminada ──
let game = null;
function over(steps) {
    game = null;
    if (ball)
        ball.leaving = true;
    if (perch.move === 'dash')
        halt();
    perch.look(0, 0);
    act.run(steps, null, rest);
}

const HITS = ['dabLeft', 'dabRight', 'dabLeft', 'pounce'];
let hits = 0;
function yarnGame() {
    const x = middle(), side = x > width / 2 ? -1 : 1;
    ball = {x: x + side * (170 + Math.random() * 120), y: -FLOOR * U + R, vx: side * 60, vy: 0, angle: 0, fade: 1};
    yarn.visible = true;
    hits = 0;
    let hit = true, clock = 0;
    perch.play('perk');
    game = dt => {
        clock += dt;
        const off = ball.x - middle(), way = Math.sign(off) || 1;
        if (perch.move && perch.move !== 'dash') {
            if (!hit && HITS.includes(perch.move) && perch._t >= LANDS) {
                hit = true;
                if (Math.abs(off) < 45 * U)
                    push(way * (330 + Math.random() * 280), -120 - Math.random() * 200);
            }
            return;
        }
        perch.look(off / (24 * U), 0.8);
        if (Math.abs(off) > (perch.move ? 27 : 36) * U) {
            if (clock > 40)
                over([{play: 'wash'}]);
            else
                dash(off - way * 24 * U, dt, SPEED);
        } else if (perch.move) {
            halt();
            perch.turn(way * 0.9);
        } else if (Math.abs(ball.vx) < 120 && ball.y > LOWEST - 12 && perch._blend >= 1) {
            if (hits >= HITS.length || clock > 40)
                return over([{play: 'perk'}, {play: 'wash'}]);
            hit = false;
            perch.play(HITS[hits++]);
        }
    };
}

// de um lado para o outro da tela sem motivo nenhum, como todo gato; no fim fica tonto
function raceGame() {
    const edge = W / 2 + 10, start = middle(), near = start > width / 2 ? width - edge : edge, goals = [width - near, near, start];
    game = dt => {
        if (perch.move && perch.move !== 'dash')
            return;
        const off = goals[0] - middle();
        if (Math.abs(off) > 12 * U)
            return dash(off, dt, SPEED * 1.6);
        goals.shift();
        if (!goals.length)
            over([{play: 'topple'}]);
    };
}

const steps = list => () => act.run(list, null, rest);
const GAMES = {
    novelo: yarnGame,
    vagalume: steps([{play: 'watch', times: 2}, {play: 'pounce'}, {play: 'gaze'}]),
    corrida: raceGame,
    chama: steps([{turn: 0, wait: 0.4}, {play: 'call'}, {play: 'beckon'}, {look: [0, 0], turn: 0, wait: 2}]),
};
const SHOWS = {
    ...GAMES,
    danca: steps([{turn: 0}, {play: 'sway', times: 6}]),
    comida: steps([{turn: 1.2, wait: 0.5}, {play: 'eat', times: 12}, {play: 'wash'}]),
    paozinho: steps([{play: 'knead', times: 6}]),
};
function start(name) {
    SHOWS[name]();
    figure.go();
}

// ── a música: qualquer player que fale MPRIS (cliamp, Spotify, navegador) ──
function playing(then) {
    const ask = (name, path, iface, method, args, done) => Gio.DBus.session.call(name, path, iface, method, args, null, Gio.DBusCallFlags.NO_AUTO_START, 500, null,
        (bus, res) => {
            try {
                done(bus.call_finish(res).recursiveUnpack());
            } catch {
                done(null);     // sem D-Bus ou player que não responde: é como não ter música
            }
        });
    try {
        ask('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ListNames', null, found => {
            const players = (found?.[0] ?? []).filter(name => name.startsWith('org.mpris.MediaPlayer2.'));
            let left = players.length, any = false;
            if (!left)
                then(false);
            for (const name of players) {
                ask(name, '/org/mpris/MediaPlayer2', 'org.freedesktop.DBus.Properties', 'Get',
                    new GLib.Variant('(ss)', ['org.mpris.MediaPlayer2.Player', 'PlaybackStatus']), status => {
                        any ||= status?.[0] === 'Playing';
                        if (!--left)
                            then(any);
                    });
            }
        });
    } catch {
        then(false);
    }
}

// ── dormindo ele respira e o zZ aparece e some; não conta como movimento, então nada mais precisa esperar por isso ──
let dreaming = 0;
function dream() {
    if (dreaming || !asleep())
        return;
    breath = 0;
    dreaming = GLib.timeout_add(GLib.PRIORITY_DEFAULT, DREAM, () => {
        if (!asleep()) {
            dreaming = 0;
            return GLib.SOURCE_REMOVE;
        }
        breath = (breath + 1) % BREATHS;
        area.queue_draw();
        return GLib.SOURCE_CONTINUE;
    });
}

// ── a rotina: day.js diz o que ele faz a esta hora, quirks.js como ──
const FLOOR_SEAT = {type: 'floor', on: 'floor'};
let showing = false;            // no goocat show ele não dorme entre uma e outra
const day = () => {
    const is = now(new Date());
    return (awake || showing) && ['sleep', 'nap'].includes(is.what) ? {...is, what: 'explore'} : is;
};
function rest() {
    perch.hold(holds(day(), FLOOR_SEAT));
    figure.go();
}

// por onde pode andar neste passeio, sem sair da tela
function seat() {
    const x = middle(), edge = W / 2;
    return {...FLOOR_SEAT, x: home, from: Math.max(edge, x - ROAM), to: Math.min(width - edge, x + ROAM)};
}

let count = 0, last = null, meal = null;
const busy = () => act.on || ticker || hunt || game;

// o que fazer agora, acordado: comer na hora de comer, dançar se há música, brincar, passear ou o que o original faria
function choose(music) {
    const is = day();
    if (is.what === 'eat' && meal !== is.key) {
        meal = is.key;
        return start('comida');
    }
    if (music && Math.random() < DANCE)
        return start('danca');
    const by = Math.random();
    if (is.what !== 'rest' && by < PLAY) {
        const names = Object.keys(GAMES).filter(name => name !== last);
        return start(last = names[Math.floor(Math.random() * names.length)]);
    }
    act.run(by < PLAY + WALK ? [{walk: Math.random()}, {play: 'sniff'}] : does(is, FLOOR_SEAT, Math.random(), `${count++}.${Math.random()}`), seat(), rest);
}

function beat() {
    later((PAUSE[0] + Math.random() * (PAUSE[1] - PAUSE[0])) * 1000, () => {
        beat();
        if (busy())
            return;
        const is = day(), sleeps = ['sleep', 'nap'].includes(is.what);
        if (sleeps && perch.held !== 'sleep')
            return start('paozinho');           // amassa o lugar antes de deitar; rest() vem depois
        rest();
        if (ticker)             // mudou de pose agora: a ação fica para a próxima
            return;
        if (sleeps)
            act.run(does(is, FLOOR_SEAT, Math.random(), count++), seat(), rest);
        else
            playing(music => busy() || choose(music));
    });
}

// goocat show, ou os nomes: uma atrás da outra, sem esperar a hora de cada uma
function show(names) {
    if (busy() || ball)
        return later(300, () => show(names));
    const [name, ...others] = names;
    showing = !!name;
    if (!name) {
        rest();
        return beat();
    }
    start(name);
    later(600, () => show(others));
}

// ── o mouse ──
const motion = new Gtk.EventControllerMotion();
motion.connect('enter', touched);
motion.connect('motion', (_, x, y) => {
    if (hunt)
        return;
    perch.look((x - W / 2) / (24 * U), (y - (FLOOR - 32) * U) / (20 * U));
    figure.go();
});
motion.connect('leave', () => {
    if (hunt)
        return;
    perch.look(0, 0);
    perch.drop();
    figure.go();
});
area.add_controller(motion);

const button = new Gtk.GestureClick({button: 0});
button.connect('pressed', () => {
    if (button.get_current_button() === Gdk.BUTTON_SECONDARY) {
        look = look === LOOKS.ink ? LOOKS.snow : LOOKS.ink;
        area.queue_draw();
        return;
    }
    touched();
    if (hunt)
        return;
    act.stop();
    perch.press();
    figure.go();
});
button.connect('released', () => {
    perch.release();
    figure.go();
});
area.add_controller(button);

// clicou no novelo: ele foge do mouse e a brincadeira recomeça
const kick = new Gtk.GestureClick();
kick.connect('pressed', (_, n, x) => {
    if (!ball || ball.leaving)
        return;
    push((x < R ? 1 : -1) * 620, -320);
    hits = 0;
});
yarn.add_controller(kick);

const scroll = new Gtk.EventControllerScroll({flags: Gtk.EventControllerScrollFlags.BOTH_AXES});
scroll.connect('scroll', () => {
    if (hunt)
        return true;
    act.stop();
    perch.scroll();
    figure.go();
    return true;
});
area.add_controller(scroll);

// ── começa quando a faixa tem tamanho; se a tela mudar, ele continua dentro dela ──
const loop = new GLib.MainLoop(null, false);
win.connect('realize', () => win.get_surface().connect('layout', (_, w) => {
    if (w < W || w === width)
        return;
    const first = !width;
    width = w;
    if (first)
        home = W / 2 + (w - W) * START;
    else
        home += Math.max(W / 2, Math.min(w - W / 2, middle())) - middle();
    GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
        place();
        if (first) {
            const names = ARGV.includes('show') ? Object.keys(SHOWS) : ARGV.filter(a => Object.hasOwn(SHOWS, a));
            showing = names.length > 0;
            rest();
            names.length ? show(names) : beat();
        }
        return GLib.SOURCE_REMOVE;
    });
}));
win.connect('close-request', () => loop.quit());
win.present();
loop.run();
