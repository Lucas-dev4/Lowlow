// SPDX-License-Identifier: GPL-3.0-or-later
// What the cat does about the house: on a ledge, in its box, at its bowl, by itself. Made the way moves.js is.
import {CURL, MOVES, REST, SIT, SPHINX, blink, bump, pose, through, window01} from './moves.js';

const TAU = Math.PI * 2;
const {sin, max} = Math;
const sit = over => pose(over, SIT);

/** Paws tucked in: comfortable, and up in no time. */
export const LOAF = pose({py: 9.4, pz: -6.5, cy: 10.2, cz: 2.5, hy: 23.5, hz: 8.5, flz: 7, frz: 7, flx: 3, frx: -3, open: 0.62, tl: -0.85, ts: 1.2, tsc: 0.42}, SPHINX);
/** Along an edge, with the tail over it. */
export const LEDGE = pose({py: 8.8, pz: -9, cy: 9.4, cz: 4, hy: 21.5, hz: 11.5, hpitch: 0.08, open: 0.7, tl: -0.25, tc: -0.24, ts: 0, tsc: 0, hang: 1}, SPHINX);
/** Down in its box: only the ears show. */
export const LOW = pose({py: 9, cy: 9, hy: 18, hz: 6, flz: 8, frz: 8, looky: 0.4}, SPHINX);

// One paw: it licks it, draws it over the ear and down the cheek, twice, and licks it again.
const licking = sit({frx: -2.6, fry: 22, frz: 14.5, flx: 1, cx: 1, hx: -0.6, hy: 28.6, hz: 10.5, hpitch: 0.34, hyaw: -0.12, open: 0.12});
const over = sit({frx: -9.5, fry: 37, frz: 11, flx: 1, cx: 1.4, hx: 1.2, hy: 28.4, hz: 9, hpitch: 0.26, hroll: 0.38, open: 0, earR: 0.7}), down = pose({frx: -7, fry: 25, frz: 16, hroll: 0.2, earR: 0.25}, over);
const wash = through(5.4, [[0, SIT], [0.1, licking], [0.34, licking], [0.42, over], [0.5, down], [0.58, over], [0.66, down], [0.74, licking], [0.88, licking], [1, SIT]], (p, t) => {
    const lick = window01(t, 0.1, 0.13, 0.32, 0.36) + window01(t, 0.74, 0.77, 0.86, 0.9), s = sin(t * 5.4 * TAU * 2.6);
    p.hpitch += lick * s * 0.07; p.hy += lick * s * 0.5; p.mouth = lick * max(0, s) * 0.35; p.fry += lick * s * 0.5;
});

// The tail over the edge, like a clock's.
function pendulum(t) {
    const s = sin(t * TAU), p = pose({tc: -0.24 + s * 0.055, tl: -0.25 + sin(t * TAU + 0.5) * 0.12}, LEDGE);
    p.hy += sin(t * TAU * 2) * 0.12; p.earR = bump(t, 0.6, 0.72) * 0.25;
    return p;
}

// With the music: from one side to the other, eyes shut, the tip of the tail on the beat.
function sway(t) {
    const a = t * TAU, p = sit({smile: 1});
    p.px = sin(a) * 0.8; p.cx = sin(a - 0.25) * 2.2; p.hx = sin(a - 0.5) * 4; p.hroll = -sin(a - 0.6) * 0.2;
    p.hy += sin(2 * a) * 0.7; p.cy += sin(2 * a + 0.4) * 0.35;
    p.tsc += max(0, sin(2 * a)) * 0.14; p.tl += max(0, sin(2 * a)) * 0.12;
    return p;
}

// What is this? It stretches its neck, the nose going, draws back, and has another go.
const nose = pose({pz: -8, py: 14.5, cy: 12.5, cz: 9.5, hy: 17.5, hz: 21, hpitch: 0.28, flz: 11, frz: 9, tl: 0.5, tc: 0.1, looky: -0.4, earL: -0.1, earR: -0.1});
const sniff = through(3.2, [[0, SIT], [0.16, REST], [0.3, nose], [0.48, nose], [0.56, pose({hy: 23, hz: 17, open: 0.8, hpitch: 0.1}, nose)], [0.66, pose({hyaw: 0.3, hx: 2.5}, nose)], [0.8, pose({hyaw: 0.3, hx: 2.5}, nose)], [0.9, REST], [1, SIT]], (p, t) => {
    const on = window01(t, 0.26, 0.32, 0.46, 0.52) + window01(t, 0.62, 0.68, 0.78, 0.84), s = sin(t * 3.2 * TAU * 4);
    p.hy += on * s * 0.45; p.hz += on * s * 0.5; p.hpitch += on * s * 0.03;
});

// Up against the post, one paw after the other.
function scratch(t) {
    const a = t * TAU, p = pose({py: 13, pz: -5, cy: 25.5, cz: 3.5, hy: 37.5, hz: 6.5, hpitch: -0.16, blz: -3, brz: -3, blx: 6.6, brx: -6.6, tl: -0.1, tc: 0.12, open: 0.55, earL: 0.3, earR: 0.3});
    for (const [leg, s] of [['fl', sin(a)], ['fr', -sin(a)]]) {
        p[leg + 'y'] = 35 + s * 5; p[leg + 'z'] = 17.5 + max(0, s) * 1.5; p[leg + 'x'] *= 0.75;
    }
    p.cx = sin(a) * 0.9; p.px = -sin(a) * 0.7; p.hx = sin(a) * 0.5; p.cy += sin(2 * a) * 0.4; p.tsc = sin(a) * 0.05;
    return p;
}

// One paw and then the other, into something soft, half asleep already.
function knead(t) {
    const a = t * TAU, p = pose({hy: 20, hpitch: 0.14, open: 0.2, smile: 0.5, hum: 0.6, fx: t, cy: 11.5, py: 10.5}, SPHINX);
    p.fly += max(0, sin(a)) * 4; p.fry += max(0, -sin(a)) * 4; p.flz -= max(0, sin(a)) * 2; p.frz -= max(0, -sin(a)) * 2;
    p.cx = -sin(a) * 1.1; p.hx = -sin(a - 0.3) * 0.7; p.cy += Math.cos(2 * a) * 0.3; p.hroll = sin(a - 0.4) * 0.05;
    return p;
}

// Head in the bowl.
function eat(t) {
    const a = t * TAU, p = pose({py: 15.5, pz: -9, cy: 12, cz: 6, hy: 14.5, hz: 18.5, hpitch: 0.5, open: 0.35, flz: 9, frz: 10.5, tl: -0.5, tc: 0.14, tsc: 0.1, earL: 0.15, earR: 0.15});
    p.hy += sin(a) * 0.8; p.hpitch += sin(a) * 0.05; p.mouth = 0.12 + max(0, sin(a + 1)) * 0.3; p.tsc += sin(a) * 0.02;
    return p;
}

// Out of the window: something flies by, the tail thinks about it.
function gaze(t) {
    const a = t * TAU, p = sit({hpitch: -0.12, tl: -0.7, ts: 0.5, tsc: 0.16});
    p.hyaw = sin(a) * 0.34; p.hroll = -sin(a - 0.5) * 0.08; p.hx = sin(a - 0.3) * 0.8;
    p.ts += sin(a - 0.4) * 0.35; p.tsc += sin(a - 1.1) * 0.09;
    p.earL = bump(t, 0.2, 0.27) * 0.4; p.earR = bump(t, 0.66, 0.73) * 0.4;
    p.cy += sin(2 * a) * 0.35; p.hy += sin(2 * a - 0.5) * 0.45;
    return p;
}

// Ears, then two eyes, one way, the other, and down again.
const out = sit({hy: 34, cy: 19});
const peek = through(4, [[0, LOW], [0.12, pose({hy: 24}, LOW)], [0.24, out], [0.34, pose({hyaw: 0.4, lookx: 0.7}, out)], [0.46, pose({hyaw: 0.4, lookx: 0.7}, out)], [0.58, pose({hyaw: -0.4, lookx: -0.7}, out)],
    [0.7, pose({hyaw: -0.4, lookx: -0.7}, out)], [0.8, out], [0.92, LOW], [1, LOW]], (p, t) => {
    p.open *= blink(t, 0.29, 0.02) * blink(t, 0.76, 0.02);
});

// Thunder.
const small = pose({py: 8, cy: 7.5, cz: 2, hy: 15.5, hz: 6.5, hpitch: 0.12, flz: 9, frz: 9, earL: 0.95, earR: 0.95, tsc: 0.46, tl: -0.8}, SPHINX);
const cower = through(3.4, [[0, SIT], [0.1, small], [0.6, small], [0.72, pose({hy: 20, earL: 0.4, earR: 0.4}, small)], [0.86, sit({earL: 0.2, earR: 0.2})], [1, SIT]], (p, t) => {
    const shake = window01(t, 0.08, 0.14, 0.5, 0.64) * sin(t * 3.4 * TAU * 11);
    p.px += shake * 0.35; p.cx += shake * 0.35; p.hx += shake * 0.4;
});

// Spoken to in its sleep: it lifts its head, finds that it is only you, and goes on.
const awake = pose({hx: -6.5, hy: 17.5, hyaw: 0.15, hroll: 0.06, hpitch: 0, open: 0.4}, CURL);
const stir = through(2.6, [[0, CURL], [0.24, awake], [0.44, awake], [0.54, pose({open: 0}, awake)], [0.64, pose({open: 0.3, smile: 0.2}, awake)], [1, CURL]], (p, t) => {
    p.tsc -= bump(t, 0.3, 0.44) * 0.08;
});

export const HOUSE = {
    wash: {seconds: 5.4, at: wash},
    pendulum: {seconds: 2, loop: true, at: pendulum},
    sway: {seconds: 2.4, loop: true, at: sway},
    sniff: {seconds: 3.2, at: sniff},
    scratch: {seconds: 0.72, loop: true, at: scratch},
    knead: {seconds: 1.1, loop: true, at: knead},
    eat: {seconds: 0.8, loop: true, at: eat},
    gaze: {seconds: 7, loop: true, at: gaze},
    peek: {seconds: 4, ends: 'boxed', at: peek},
    cower: {seconds: 3.4, at: cower},
    stir: {seconds: 2.6, ends: 'doze', at: stir},
};
export const ALL = {...MOVES, ...HOUSE};
