// SPDX-License-Identifier: GPL-3.0-or-later
// The goo cat's moves, after how cats move. No GNOME in here: a move is a function from time (0 to 1) to a pose, and a
// pose is a flat list of numbers, so any two poses can be mixed.
// What it does about the house is in house.js.
// Units: the cat stands about 45 high. x is its left, y up, z forward; y = 0 is the floor.
const PI = Math.PI, TAU = PI * 2;
const {sin, cos, max, min, exp} = Math;
export const clamp = (v, a = 0, b = 1) => max(a, min(b, v));
export const smooth = t => t * t * (3 - 2 * t);
export const bump = (t, a, b) => t <= a || t >= b ? 0 : sin((t - a) / (b - a) * PI) ** 2;      // 0, up to 1, back to 0
/** 0, up between a and b, 1, and down again between c and d. */
export const window01 = (t, a, b, c, d) => smooth(clamp((t - a) / (b - a))) * (1 - smooth(clamp((t - c) / (d - c))));

export const REST = Object.freeze({
    yaw: 0, roll: 0, up: 0, squash: 1, melt: 0, dome: 0,
    px: 0, py: 15.5, pz: -9, cx: 0, cy: 16.5, cz: 7, hx: 0, hy: 30, hz: 14, hyaw: 0, hpitch: 0, hroll: 0,
    earL: 0, earR: 0,
    flx: 5.2, fly: 3, flz: 9.5, frx: -5.2, fry: 3, frz: 9.5, blx: 5.8, bly: 3, blz: -11, brx: -5.8, bry: 3, brz: -11,
    tl: 0.55, tc: 0.17, ts: 0, tsc: 0, tw: 0.08, tp: 0,
    open: 1, smile: 0, lookx: 0, looky: 0, mouth: 0,
    motex: 0, motey: 0, mote: 0, hum: 0, puff: 0, hang: 0, daze: 0, zz: 0, fx: 0,
});
export const pose = (over, base = REST) => ({...base, ...over});

// ── the poses it rests in

export const SIT = pose({py: 9.5, pz: -6, cy: 18.2, cz: 2.4, hy: 31.8, hz: 7, flz: 8, frz: 8, flx: 3.7, frx: -3.7,
    blx: 8.6, brx: -8.6, blz: 2, brz: 2, tl: -1.05, tc: 0.18, ts: 1.05, tsc: 0.36, tw: 0});
const sit = over => pose(over, SIT);
/** Down on its chest with the paws out in front, awake. */
export const SPHINX = sit({py: 8.6, pz: -8, cy: 9.6, cz: 4, hy: 22, hz: 10, flz: 16, frz: 16, flx: 4.4, frx: -4.4,
    blx: 8.4, brx: -8.4, blz: -4, brz: -4, tl: -0.9, tc: 0.13, ts: 1.0, tsc: 0.34});
/** Asleep in a ring, the nose on the flank and the tail drawn round. */
export const CURL = sit({px: 9, py: 9.4, pz: -5, cx: -1, cy: 8.2, cz: -3, hx: -8.5, hy: 11.5, hz: 6, hyaw: 0.1, hroll: 0.3, hpitch: 0.2,
    earL: 0.2, earR: 0.25, flx: 1, frx: -5, flz: 7, frz: 8, blx: 13, brx: 5, blz: 4, brz: 5, tl: -0.7, tc: 0.08, ts: 1.2, tsc: 0.46, open: 0});
/** Flat out on its side, legs and tail wherever they fell. */
export const SPRAWL = pose({roll: PI / 2, up: -7, py: 15, cy: 17, cz: 7, hx: 2.6, hy: 28, hz: 12, hroll: -0.6, hpitch: 0.1, flx: 3, flz: 13, fly: 2, frx: -4, frz: 9, fry: -1,
    blx: 3, blz: -14, bly: 2, brx: -4, brz: -10, bry: -1, tl: 0.15, tc: -0.05, ts: 0.2, tsc: 0.1, earL: 0.35, earR: 0.5, tw: 0});

const WRAPS = new Set(['yaw', 'roll', 'hroll', 'hyaw']);
/** Between two poses; `turns` takes angles the short way round (for joining two moves, not inside one). */
export function mix(a, b, t, turns = false) {
    const out = {};
    for (const key in REST) {
        let d = b[key] - a[key];
        if (turns && WRAPS.has(key))
            d = Math.atan2(sin(d), cos(d));
        out[key] = a[key] + d * t;
    }
    return out;
}

// ── how a body moves

// seconds each part comes after the hips and paws, which lead
const LATE = {cx: 0.03, cy: 0.03, cz: 0.02, hx: 0.05, hy: 0.05, hz: 0.04, hroll: 0.06, hpitch: 0.05, earL: 0.1, earR: 0.1,
    tl: 0.09, tc: 0.17, ts: 0.12, tsc: 0.2};
const END = 0.9;            // the last pose is reached here, so that what comes late is there in time as well

/** A move through [time, pose] stops, in one flow: it slows down only where it turns back or waits, and never
 *  shoots past a pose. `more(pose, t)` adds what is no pose. */
export function through(seconds, stops, more = null) {
    const at = stops.map(([t]) => t * END), n = stops.length, lines = [];
    for (const key in REST) {
        const v = stops.map(([, p]) => p[key]);
        if (v.every(k => k === v[0]))
            continue;
        const rate = at.slice(1).map((t, i) => (v[i + 1] - v[i]) / (t - at[i])), slope = v.map(() => 0);
        for (let i = 1; i < n - 1; i++) {
            const a = rate[i - 1], b = rate[i];
            if (a * b > 0) {
                const h = at[i] - at[i - 1], k = at[i + 1] - at[i], w = 2 * k + h, u = k + 2 * h;
                slope[i] = (w + u) / (w / a + u / b);
            }
        }
        lines.push([key, v, slope, (LATE[key] ?? 0) / seconds]);
    }
    return t => {
        const p = {...stops[0][1]};
        for (const [key, v, slope, late] of lines) {
            const u = clamp(t - late, 0, at[n - 1]);
            let i = 0;
            while (i < n - 2 && u >= at[i + 1])
                i++;
            const h = at[i + 1] - at[i], s = (u - at[i]) / h, s2 = s * s, s3 = s2 * s;
            p[key] = v[i] * (2 * s3 - 3 * s2 + 1) + slope[i] * h * (s3 - 2 * s2 + s) + v[i + 1] * (3 * s2 - 2 * s3) + slope[i + 1] * h * (s3 - s2);
        }
        return more?.(p, t / END, t) ?? p;
    };
}
// what a landing leaves in the body: a dip that dies away
const give = (t, from, seconds, size, beat = 0.24) => t < from ? 0 : -size * sin((t - from) * seconds / beat * TAU) * exp(-(t - from) * seconds * 7);
export const blink = (t, at, wide = 0.03) => 1 - 0.95 * bump(t, at - wide, at + wide);

// ── on its feet

// One paw: over the floor at an even speed, so that it does not slide; then up quickly, folded, and reaching to land.
function step(phase, reach, floor, lift) {
    phase -= Math.floor(phase);
    if (phase < floor)
        return [reach * (1 - 2 * phase / floor), 0];
    const u = (phase - floor) / (1 - floor);
    return [reach * (2 * smooth(u) - 1), sin(u ** 0.72 * PI) * lift];
}
const pace = ({reach, floor}, seconds) => 2 * reach / (floor * seconds);
const STROLL = {reach: 6, floor: 0.64, lift: 4.6}, DASH = {reach: 11, floor: 0.32, lift: 6}, HAUL = {reach: 4.6, floor: 0.66, lift: 3};

// Hind paw, then the fore paw of that side almost into its place: the shoulders rise in turn, the hips sway, the head stays level.
function stroll(t) {
    const p = pose({tl: 0.95, tc: 0.07, tw: 0.13, tp: t * TAU, hy: 28.6, hz: 16.5});
    for (const [leg, at] of [['bl', 0], ['fl', 0.22], ['br', 0.5], ['fr', 0.72]]) {
        const [z, y] = step(t + at, STROLL.reach, STROLL.floor, leg[0] === 'f' ? STROLL.lift : STROLL.lift * 0.8);
        p[leg + 'z'] += z; p[leg + 'y'] += y;
        p[leg + 'x'] *= 0.72;           // nearly on one line
    }
    const a = t * TAU;
    p.px = sin(a + 0.4) * 1.5; p.cx = sin(a - 1.1) * 1.1; p.hx = sin(a - 1.5) * 0.35;
    p.py += cos(2 * a + 0.5) * 0.55; p.cy += cos(2 * a - 0.9) * 0.8; p.hy += cos(2 * a - 1.4) * 0.3;
    p.hpitch = 0.03 + cos(2 * a - 1.6) * 0.03; p.hroll = -sin(a - 1.1) * 0.03;
    p.ts = sin(a - 0.6) * 0.18;
    return p;
}

// A gallop: hind paws together under it, a long reach, the fore paws one after the other, and gathered in the air again.
function dash(t) {
    const p = pose({tl: 0.2, tc: 0.02, tw: 0.08, tp: t * TAU, earL: 0.5, earR: 0.5, hy: 24.5, hz: 19});
    for (const [leg, at] of [['bl', 0], ['br', 0.93], ['fl', 0.56], ['fr', 0.46]]) {
        const [z, y] = step(t + at, DASH.reach, DASH.floor, DASH.lift);
        p[leg + 'z'] += z; p[leg + 'y'] += y;
    }
    const a = t * TAU, s = cos(a - 0.35);           // 1: the back is round and the paws are under it; -1: stretched out
    p.pz += s * 3.6; p.cz -= s * 2.6; p.hz -= s * 2;
    p.py += s * 2.4; p.cy += -s * 1.2 + cos(a - 1.4) * 0.8;
    p.hy += cos(a - 1.8) * 1.1; p.hpitch = cos(a - 2) * 0.06;
    p.up = (0.5 - 0.5 * cos(2 * a - 1.1)) * 2.6;
    p.tl += cos(a - 1.3) * 0.28;
    return p;
}

// Backwards with something in its mouth: seat high, neck low, and a tug with every step.
function haul(t) {
    const p = pose({tl: 0.8, tc: 0.12, tw: 0.2, tp: t * TAU, py: 16.5, pz: -10, cy: 13, cz: 4, hy: 18, hz: 15, hpitch: 0.32, mouth: 0.3, looky: -0.4, earL: 0.35, earR: 0.35});
    for (const [leg, at] of [['bl', 0], ['fr', 0.08], ['br', 0.5], ['fl', 0.58]]) {
        const [z, y] = step(-(t + at), HAUL.reach, HAUL.floor, HAUL.lift);
        p[leg + 'z'] += z; p[leg + 'y'] += y;
    }
    const a = t * TAU, tug = cos(2 * a);
    p.pz -= tug * 1.1; p.cz -= tug * 0.7; p.hz -= tug * 1.1; p.hy += tug * 0.9;
    p.hyaw = sin(a) * 0.16; p.hroll = sin(a) * 0.1; p.px = -sin(a) * 1;
    return p;
}

// Standing about: the weight goes from one side to the other, an ear hears something, it looks there.
function linger(t) {
    const a = t * TAU, p = pose({tp: a, tw: 0.16, tl: 0.7});
    p.px = sin(a) * 1.1; p.cx = sin(a - 0.5) * 0.7; p.hx = sin(a - 0.8) * 0.4;
    p.cy += sin(2 * a) * 0.4; p.hy += sin(2 * a - 0.5) * 0.5;
    p.earR = bump(t, 0.34, 0.42) * 0.5 + bump(t, 0.43, 0.49) * 0.3;
    p.hyaw = -window01(t, 0.4, 0.5, 0.68, 0.8) * 0.45; p.lookx = -window01(t, 0.38, 0.43, 0.66, 0.74) * 0.7;
    p.open = blink(t, 0.45, 0.018) * blink(t, 0.86, 0.018);
    return p;
}

// ── sitting

// Breathing, the tip of the tail lifts and drops, and it looks round once.
function settle(t) {
    const a = t * TAU, p = sit({});
    p.cy += (sin(2 * a)) * 0.4; p.hy += sin(2 * a - 0.5) * 0.55;
    p.tsc += bump(t, 0.08, 0.2) * 0.12 + bump(t, 0.62, 0.72) * 0.16; p.tl += bump(t, 0.62, 0.72) * 0.12;
    p.hyaw = window01(t, 0.3, 0.38, 0.52, 0.62) * 0.4; p.hroll = window01(t, 0.32, 0.42, 0.52, 0.62) * 0.1;
    p.lookx = window01(t, 0.28, 0.32, 0.5, 0.57) * 0.7;
    p.earL = bump(t, 0.24, 0.31) * 0.45;
    p.open = blink(t, 0.34, 0.016) * blink(t, 0.8, 0.02) * blink(t, 0.85, 0.02);
    return p;
}

// Waiting for something to be done: it follows a firefly, eyes first, then the head, and shifts from paw to paw.
function watch(t) {
    const a = t * TAU, p = sit({mote: 1, cz: 3.4, hz: 8.5, hy: 32.6});
    const x = d => sin(a - d), y = d => sin(2 * a - d);
    p.motex = x(0) * 20; p.motey = 13 + y(0) * 5 + sin(5 * a) * 0.8;
    p.lookx = x(0.12) * 0.9; p.looky = 0.55 + y(0.12) * 0.3;
    p.hyaw = x(0.45) * 0.42; p.hpitch = -0.2 - y(0.45) * 0.09; p.hroll = -x(0.6) * 0.12;
    p.hx = x(0.5) * 1.6; p.cx = x(0.7) * 0.8;
    p.fly += bump(t, 0.16, 0.26) * 3; p.fry += bump(t, 0.66, 0.76) * 3;
    p.tsc += sin(2 * a) * 0.1; p.tl += bump(t, 0.4, 0.5) * 0.15;
    p.open = blink(t, 0.5, 0.02); p.fx = t;
    return p;
}

// ── lying down and getting up

// It kneads the place first, lowers itself fore paws first, looks once more, and winds itself up.
const nestle = through(3, [[0, SIT], [0.1, sit({fly: 6.5, hpitch: 0.25, hy: 30, cx: -1})], [0.2, sit({fry: 6.5, hpitch: 0.28, hy: 29.5, cx: 1})],
    [0.42, SPHINX], [0.55, pose({hyaw: -0.3, open: 0.6}, SPHINX)], [0.74, pose({px: 4, hx: -4, hy: 17, hyaw: 0, hpitch: 0.1, hroll: 0.12, open: 0.25, cy: 8.4}, SPHINX)], [1, CURL]]);

// One deep breath, and an ear that dreams.
function doze(t) {
    const p = pose({zz: 1, fx: t}, CURL), breath = sin(t * PI) ** 2;
    p.cy += breath * 1.3; p.py += breath * 1; p.hy += breath * 0.45; p.squash = 1 + breath * 0.012;
    p.earL += bump(t, 0.5, 0.57) * 0.45 + bump(t, 0.58, 0.64) * 0.3;
    p.tsc -= bump(t, 0.62, 0.78) * 0.06;
    return p;
}

// The head first, a yawn, then up on the fore paws, and a shake to be awake.
const yawning = pose({hy: 23.5, hz: 9.5, hpitch: -0.42, open: 0.05, mouth: 1, earL: 0.7, earR: 0.7}, SPHINX);
const rouse = through(2.9, [[0, CURL], [0.16, pose({hx: -6, hy: 18, hyaw: 0.1, hroll: 0.08, hpitch: 0, open: 0.35}, CURL)], [0.32, pose({open: 0.5}, SPHINX)],
    [0.42, yawning], [0.52, yawning], [0.62, pose({open: 0.7}, SPHINX)], [0.78, sit({hy: 30.5})], [1, SIT]], (p, t) => {
    const shake = window01(t, 0.76, 0.8, 0.88, 0.98) * sin(t * 2.9 * TAU * 5.5);
    p.hroll += shake * 0.2; p.earL += shake * 0.35; p.earR -= shake * 0.35;
});

// ── paws

/** When, in a dab or a pounce, the paw lands. */
export const LANDS = 0.42;
// It leans off one paw, lifts it with the wrist loose, looks at the thing, and is quicker than you can see.
function dab(side) {
    const x = side === 'fl' ? 1 : -1, other = side === 'fl' ? 'fr' : 'fl';
    const up = sit({[side + 'x']: 14 * x, [side + 'y']: 19, [side + 'z']: 11, [other + 'x']: -2 * x, cx: -2.2 * x, px: -0.8 * x, hx: -2 * x, hyaw: 0.2 * x, hroll: -0.16 * x, looky: -0.4, hz: 8.5});
    const high = pose({[side + 'x']: 16 * x, [side + 'y']: 26, [side + 'z']: 10}, up);
    const down = pose({[side + 'x']: 5 * x, [side + 'y']: 4, [side + 'z']: 25, cz: 6, cy: 16, hz: 13, hy: 27.5, hpitch: 0.24, hroll: -0.05 * x, hyaw: 0.1 * x, earL: 0.4, earR: 0.4}, up);
    const back = pose({[side + 'y']: 9, [side + 'z']: 14}, up);
    return through(0.95, [[0, SIT], [0.2, up], [0.34, high], [LANDS / END, down], [0.56, down], [0.74, back], [1, SIT]], (p, _, t) => {
        p.puff = window01(t, LANDS - 0.02, LANDS, 0.5, 0.72); p.fx = clamp((t - LANDS) / 0.3);
        p.lookx = 0;
    });
}

// Low, the seat sways, a spring, and both paws on it.
const crouch = pose({py: 11.5, pz: -9, cy: 8.8, cz: 5, hy: 16.5, hz: 14, flz: 12, frz: 12, blz: -8, brz: -8, tl: -0.15, tc: 0.02, looky: 0.2, earL: 0.12, earR: 0.12});
const spring = pose({up: 9, py: 16, pz: -9, cy: 21, cz: 7, hy: 31, hz: 16, hpitch: 0.22, fly: 19, fry: 19, flz: 18, frz: 18, blz: -17, brz: -17, bly: 1, bry: 1, tl: 0.7, tc: -0.06, earL: 0.4, earR: 0.4});
const caught = pose({py: 16, pz: -7, cy: 10.5, cz: 10, hy: 19, hz: 19.5, hpitch: 0.42, flz: 21, frz: 21, flx: 4.4, frx: -4.4, blz: -7, brz: -7, tl: 0.95, tc: 0.08, earL: 0.3, earR: 0.3, looky: -0.6});
const pounce = through(1.9, [[0, SIT], [0.13, crouch], [0.32, crouch], [0.4, spring], [0.49, caught], [0.66, caught], [0.82, pose({hy: 26}, REST)], [1, SIT]], (p, t, raw) => {
    const sway = window01(t, 0.12, 0.17, 0.28, 0.33) * sin(t * 1.9 * TAU * 4.2);
    p.px += sway * 2; p.ts += sway * 0.4;
    p.squash += give(t, 0.49, 1.9, 0.13);
    p.puff = window01(raw, 0.42, 0.45, 0.5, 0.64); p.fx = clamp((raw - 0.42) / 0.22);
});

// ── moods

// Round after its own tail, once too often: the feet stay behind, it keels over, lies there, and gets up as if nothing was.
const chase = pose({py: 13.5, cy: 13, hy: 23, hx: 5, hz: 11, hyaw: 0.75, flz: 7, frz: 11, blz: -9, brz: -6, tl: 0.1, tc: 0.05, ts: 0.6, tsc: 0.2, earL: 0.25, earR: 0.25});
const SPIN = TAU * 2;
const lying = pose({yaw: SPIN}, SPRAWL), puzzled = pose({hx: 6, hroll: -1, open: 0.8}, lying);
const topple = through(3.3, [[0, SIT], [0.09, chase], [0.36, pose({yaw: SPIN * 0.93, roll: 0.22, hroll: 0.25}, chase)], [0.46, lying], [0.6, lying],
    [0.68, puzzled], [0.77, puzzled], [0.88, pose({yaw: SPIN, open: 0.7}, SPHINX)], [1, sit({yaw: SPIN})]], (p, t) => {
    const run = window01(t, 0.05, 0.1, 0.32, 0.4);
    for (const [leg, at] of [['bl', 0], ['fl', 1.6], ['br', 3.1], ['fr', 4.7]])
        p[leg + 'y'] += run * max(0, sin(t * 3.3 * TAU * 3.2 + at)) * 4;
    p.squash += give(t, 0.45, 3.3, 0.1);
    const thump = bump(t, 0.52, 0.58) + bump(t, 0.6, 0.65) * 0.7;       // the tail beats the floor
    p.tl += thump * 0.45;
    p.open *= 1 - 0.6 * window01(t, 0.44, 0.48, 0.56, 0.66);
    p.puff = window01(t, 0.44, 0.46, 0.5, 0.6); p.fx = max(0, (t - 0.44) / 0.16);
    p.daze = window01(t, 0.46, 0.52, 0.76, 0.84);
    p.yaw %= TAU;
});

// Up against your hand: one cheek, a turn, the other cheek, with the back high and the tail trembling.
const rubbing = side => pose({yaw: side * 0.62, cx: side * 2.4, px: -side * 1, hx: side * 6.5, hy: 29, hz: 13, hroll: -side * 0.5, hyaw: side * 0.15, hpitch: -0.14,
    py: 17.5, cy: 17, tl: 1.25, tc: 0.03, smile: 1, [side > 0 ? 'earL' : 'earR']: 0.75});
const rub = through(3, [[0, SIT], [0.17, pose({py: 17, tl: 1.1, tc: 0.05, smile: 0.4})], [0.3, rubbing(1)], [0.42, pose({hy: 31.5, hx: 7.5, hroll: -0.66}, rubbing(1))],
    [0.58, rubbing(-1)], [0.72, pose({hy: 31.5, hx: -7.5, hroll: 0.66}, rubbing(-1))], [0.87, sit({smile: 0.9, hy: 32.4})], [1, SIT]], (p, t) => {
    const on = window01(t, 0.18, 0.3, 0.78, 0.94);
    p.cx += sin(t * 3 * TAU * 11) * 0.22 * on; p.ts += sin(t * 3 * TAU * 9) * 0.07 * on;
    p.hum = on; p.fx = t * 3;
});

// Fore half first, claws out and a yawn; then it walks forward out of it and stretches each hind leg behind.
const bow = pose({py: 19, pz: -11, cy: 8.2, cz: 6, hy: 16, hz: 14, hpitch: -0.3, flz: 23, frz: 23, flx: 6, frx: -6, tl: 1.15, tc: 0.08, open: 0.05, earL: 0.45, earR: 0.45});
const lean = side => pose({pz: -5, py: 14.5, cz: 11, cy: 18.5, hy: 33, hz: 19, hpitch: -0.16, flz: 11, frz: 11, [side + 'z']: -23, [side + 'y']: 6, open: 0.3, tl: 0.35, tc: 0.03});
const limber = through(3.6, [[0, SIT], [0.09, REST], [0.26, bow], [0.46, pose({pz: -13, hy: 15, hpitch: -0.5, mouth: 1, flz: 25, frz: 25}, bow)], [0.6, lean('bl')], [0.68, lean('bl')],
    [0.78, lean('br')], [0.85, lean('br')], [1, SIT]], (p, t) => {
    p.mouth *= window01(t, 0.3, 0.42, 0.48, 0.55);
    const shiver = window01(t, 0.36, 0.42, 0.48, 0.53) * sin(t * 3.6 * TAU * 10);
    p.cy += shiver * 0.18; p.tl += shiver * 0.04;
});

// It fills its chest, and the call comes out from the belly up.
const calling = sit({hy: 35, hz: 9.5, hpitch: -0.42, cy: 19.6, cz: 3.6, mouth: 1, open: 0.18, earL: 0.35, earR: 0.35, tl: -0.85});
const call = through(1.7, [[0, SIT], [0.17, sit({cy: 19.4, hy: 31, hpitch: 0.1})], [0.32, calling], [0.56, pose({mouth: 0.8}, calling)], [0.72, sit({hy: 32, open: 0.8})], [0.84, sit({hyaw: 0.12, hroll: 0.16})], [1, SIT]], (p, t) => {
    const on = window01(t, 0.24, 0.32, 0.54, 0.68);
    p.cy += sin(t * 1.7 * TAU * 7) * 0.2 * on; p.mouth *= 1 - 0.12 * on * sin(t * 1.7 * TAU * 7);
    p.hum = on; p.fx = t * 3;
});

// Down on a shoulder, over onto its back, a good wriggle with the paws in the air, and out on the other side.
const side = pose({roll: PI / 2}, SPRAWL), other = pose({...SPRAWL, roll: PI * 1.5, hx: -2.6, hroll: 0.6, flx: 4, frx: -3, blx: 4, brx: -3});
const onBack = pose({roll: PI, up: -4.5, py: 16, cy: 17, hy: 17, hz: 18, hroll: PI, hpitch: -0.1, fly: 1, fry: 4, flz: 9, frz: 12, flx: 8, frx: -8, bly: 3, bry: 1, blz: -14, brz: -17, blx: 10, brx: -9,
    tl: 0.3, tc: -0.03, ts: 0.3, earL: 0.4, earR: 0.4, smile: 1});
const tumble = through(2.8, [[0, SIT], [0.13, pose({cx: -2, hx: -4, hroll: 0.2}, SPHINX)], [0.26, pose({hroll: 0.4}, side)], [0.38, onBack], [0.64, onBack], [0.77, pose({hroll: TAU - 0.4}, other)],
    [0.89, pose({roll: TAU, hroll: TAU}, SPHINX)], [1, sit({roll: TAU, hroll: TAU})]], (p, t) => {
    const on = window01(t, 0.36, 0.42, 0.6, 0.68), s = sin(t * 2.8 * TAU * 1.7), q = sin(t * 2.8 * TAU * 1.7 + 1.6);
    p.px += s * 3 * on; p.cx -= s * 3 * on; p.hx -= q * 3 * on; p.hroll += q * 0.25 * on;
    p.fly += s * 3 * on; p.fry -= s * 3 * on; p.bly -= q * 3 * on; p.bry += q * 3 * on;
    p.roll %= TAU; p.hroll %= TAU;
});

// ── two more of our own

// The ears first, then the rest of it: something good.
const perk = through(1.5, [[0, SIT], [0.12, sit({earL: -0.15, earR: -0.15, hy: 31})], [0.3, sit({hy: 36.5, cy: 20.5, hz: 6, earL: -0.18, earR: -0.18, tl: -0.6})], [0.55, sit({hy: 35, cy: 19.8, hroll: 0.16, earL: -0.15, earR: -0.15, smile: 0.3})],
    [0.74, sit({hy: 33, hroll: 0.1, smile: 1})], [1, SIT]]);

// A paw against you, held there, and a look: please.
const asking = sit({flx: 17, fly: 27, flz: 10, cx: -1.6, hx: -1.5, hyaw: 0.14, hroll: -0.2, hy: 32.6, looky: 0.3});
const beckon = through(2, [[0, SIT], [0.2, asking], [0.32, pose({flx: 19, fly: 20, flz: 13}, asking)], [0.44, pose({fly: 26}, asking)], [0.56, pose({flx: 19, fly: 20, flz: 13}, asking)], [0.76, pose({fly: 23, open: 0.9}, asking)], [1, SIT]]);

/** seconds: how long one round takes. loop: ends where it starts; every other move ends in `ends`, or sitting.
 *  speed: how far (units a second) it must travel for its paws to stay planted. */
export const MOVES = {
    linger: {seconds: 5, loop: true, at: linger},
    stroll: {seconds: 0.84, loop: true, at: stroll, speed: pace(STROLL, 0.84)},
    dash: {seconds: 0.46, loop: true, at: dash, speed: pace(DASH, 0.46)},
    settle: {seconds: 6, loop: true, at: settle},
    watch: {seconds: 4.2, loop: true, at: watch},
    nestle: {seconds: 3, ends: 'doze', at: nestle},
    doze: {seconds: 3.4, loop: true, at: doze},
    rouse: {seconds: 2.9, at: rouse},
    dabLeft: {seconds: 0.95, at: dab('fl')},
    dabRight: {seconds: 0.95, at: dab('fr')},
    pounce: {seconds: 1.9, at: pounce},
    topple: {seconds: 3.3, at: topple},
    rub: {seconds: 3, at: rub},
    limber: {seconds: 3.6, at: limber},
    call: {seconds: 1.7, at: call},
    tumble: {seconds: 2.8, at: tumble},
    haul: {seconds: 0.9, loop: true, at: haul, speed: -pace(HAUL, 0.9)},
    perk: {seconds: 1.5, at: perk},
    beckon: {seconds: 2, at: beckon},
};
