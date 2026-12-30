// SPDX-License-Identifier: GPL-3.0-or-later
// What the cat does where it is: every card has a thing of its own to it. Words and numbers only, no GNOME in here.
// A step is {play, times} | {walk: 0 to 1, along the edge} | {look: [right, down], -1 to 1} | {turn: 0 at you, Math.PI away},
// any of them with `wait`, seconds before the next.
import {pick} from './day.js';

const DOWN = 0.95, AWAY = Math.PI;
const down = (x, wait = 1.2) => ({look: [x, DOWN], wait});
const you = wait => ({look: [0, 0], turn: 0, wait});

/** By card, then by how things are there (`feel`), else `any`. */
const HERE = {
    clock: {any: [{play: 'pendulum', times: 14}]},
    weather: {
        rain: [{look: [0.5, -0.9], wait: 1.4}, {look: [-0.4, DOWN], wait: 1}, {look: [0.6, -0.8], wait: 1}, {look: [0.2, DOWN], wait: 1.6}, {play: 'wash'}],
        snow: [{look: [-0.5, -0.9], wait: 1.2}, {play: 'dabLeft'}, {look: [0.5, -0.9], wait: 0.9}, {play: 'dabRight'}, {play: 'perk'}],
        sun: [{play: 'tumble'}, {play: 'sway', times: 2}],
        storm: [{play: 'cower'}, {look: [-0.9, -0.5], wait: 1.2}, {play: 'cower'}],
        any: [{play: 'gaze', times: 2}],
    },
    music: {playing: [{play: 'sway', times: 14}], any: [{play: 'sniff'}, {play: 'dabRight'}]},
    // the line is a bug, and it nearly had it
    wifi: {any: [down(-0.9, 0.8), down(-0.3, 0.5), down(0.3, 0.5), down(0.9, 0.9), {play: 'dabRight'}, down(0.2, 0.5), down(-0.6, 0.8), {play: 'pounce'}, down(0, 1.4)]},
    system: {warm: [{play: 'knead', times: 4}, {play: 'limber'}], any: [down(-0.4), {play: 'sniff'}]},
    calendar: {any: [down(0, 2), {play: 'dabLeft'}, down(0.4, 1.4)]},
    today: {any: [down(-0.6, 1.6), down(-0.6, 1), {play: 'dabLeft'}, you(1.6)]},
    // a corner that could be peeled; and nobody saw it
    sticky: {any: [{walk: 1}, down(0.9, 1.4), {play: 'dabLeft'}, {play: 'dabRight'}, down(0.9, 0.8), you(2)]},
    github: {any: [{walk: 0}, down(0.2, 0.6), {walk: 0.33}, down(0.2, 0.6), {walk: 0.66}, down(0.2, 0.6), {walk: 1}, {play: 'perk'}]},
    updates: {any: [{play: 'sniff'}, down(0, 1.2), {play: 'dabRight'}, {play: 'sniff'}]},
    yarn: {any: [down(-0.5, 2), {play: 'dabRight'}, down(-0.5, 1.2)]},
    bed: {any: [{play: 'knead', times: 5}]},
    box: {any: [{play: 'peek'}, {wait: 2.5}, {play: 'peek'}]},
    sill: {any: [{turn: AWAY, wait: 0.8}, {play: 'gaze', times: 5}]},
    post: {any: [{turn: 1.15, wait: 0.5}, {play: 'scratch', times: 12}, {play: 'limber'}]},
    bowl: {any: [{turn: 1.2, wait: 0.5}, {play: 'eat', times: 14}, {play: 'wash'}]},
};
/** "Come on, throw it": the ball, you, the ball, please. */
export const INVITE = [down(-0.5, 1.6), you(1.8), {play: 'call'}, down(-0.5, 1), you(1), {play: 'beckon'}, you(2)];

const WASH = [{play: 'wash'}], STRETCH = [{play: 'limber'}], STROLL = [{walk: 0}, {wait: 1}, {walk: 1}, {play: 'sniff'}];
// by mood, when it is only being a cat
const ANYWHERE = {
    lazy: [WASH, STRETCH, [{look: [0.8, 0], wait: 2.5}, {look: [-0.8, 0.1], wait: 2}]],
    curious: [STROLL, [{play: 'perk'}, {look: [0.9, -0.6], wait: 1.8}, {look: [-0.7, -0.6], wait: 1.4}], [{play: 'gaze', times: 2}], WASH],
    playful: [[{play: 'tumble'}, {play: 'perk'}], [{play: 'pounce'}, {play: 'dabLeft'}], [{play: 'topple'}, {play: 'wash'}], STROLL],
    // that is its back you see
    grumpy: [[{turn: AWAY, wait: 40}], [{turn: AWAY, wait: 25}, {play: 'wash'}], WASH],
};
const ON_THE_BAR = [WASH, STRETCH, [{play: 'perk'}]];
// cards it lies on, not sits on, and how
const HOLDS = {clock: 'ledge', today: 'loaf', calendar: 'loaf', box: 'boxed'};

const own = (type, feel) => HERE[type]?.[feel] ?? HERE[type]?.any ?? null;

/** The pose it keeps there. */
export function holds({what, mood, key}, seat) {
    if (['sleep', 'nap'].includes(what))
        return 'sleep';
    if (!seat)
        return what === 'rest' ? 'sleep' : 'sit';
    if (seat.type === 'box')
        return 'boxed';
    if (seat.on === 'inside')
        return seat.type === 'bed' ? 'loaf' : 'sit';
    if (what === 'rest')
        return pick(['loaf', 'nod'], key, 'rest');
    // the edge is narrow for lying down when it only sits beside the card
    return seat.on === 'top' && (HOLDS[seat.type] ?? (mood === 'lazy' ? 'ledge' : null)) || 'sit';
}

/** What it does on coming there; [] for just being there. */
export function arrives({what}, seat, fresh) {
    if (what === 'sleep' || what === 'nap')
        return seat?.type === 'bed' ? own('bed') : [];
    if (!seat)
        return [];
    return [...fresh ? [{play: 'sniff'}] : [], ...own(seat.type, seat.feel) ?? (fresh ? [] : [{play: 'sniff'}])];
}

/** And what now and then, by a number from 0 to 1 (day.js, beat()). */
export function does({what, mood, key}, seat, chance, n) {
    if (what === 'sleep' || what === 'nap')
        return [{play: chance < 0.3 ? 'stir' : 'doze'}];
    if (!seat)
        return pick(ON_THE_BAR, key, n, 'bar');
    const list = own(seat.type, seat.feel);
    return list && chance < 0.55 ? list : pick(ANYWHERE[mood], key, n, 'any');
}

export const steps = () => [...Object.values(HERE).flatMap(Object.values), INVITE, ...Object.values(ANYWHERE).flat(), ...ON_THE_BAR].flat();
