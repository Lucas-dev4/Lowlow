// SPDX-License-Identifier: GPL-3.0-or-later
// The cat's day. The hour decides what it does, the date where and how: the same moment always gives the same answer, so a
// lock or a restart changes nothing, and yet no two days are alike. Numbers and words only, no GNOME in here.
const MINUTE = 60_000, DAY = 86_400_000;

// from (hours): what it does, how long it stays in one place (minutes), what it likes to be on for that
const HABITS = [
    [0, 'sleep', 600, ['bed', 'box']],
    [7.75, 'eat', 20, ['bowl']],
    [8.25, 'explore', 28],
    [10.5, 'rest', 50, ['sill', 'bed']],
    [11.5, 'explore', 30],
    [13, 'nap', 70, ['bed', 'box', 'sill']],
    [15.5, 'explore', 28],
    [17.5, 'eat', 20, ['bowl']],
    [18, 'play', 25, ['yarn', 'post', 'box']],
    [19.5, 'explore', 32],
    [21.5, 'rest', 50, ['sill', 'bed']],
    [23.25, 'sleep', 600, ['bed', 'box']],
];
const DRIFT = 20;               // minutes a habit comes earlier or later than yesterday, at most
export const MOODS = ['lazy', 'curious', 'playful', 'grumpy'];

/** 0 up to 1, always the same for the same words. */
export function chance(...of) {
    let h = 2166136261;
    for (const c of of.join('|'))
        h = Math.imul(h ^ c.codePointAt(0), 16777619);
    h = Math.imul(h ^ h >>> 15, 2246822507);
    h = Math.imul(h ^ h >>> 13, 3266489909);
    return ((h ^ h >>> 16) >>> 0) / 4294967296;
}
export const pick = (list, ...of) => list[Math.floor(chance(...of) * list.length)];

const midnight = at => new Date(at.getFullYear(), at.getMonth(), at.getDate());
// days since 1970 by the calendar here, whatever summer time does to the hours
const number = at => Math.round(Date.UTC(at.getFullYear(), at.getMonth(), at.getDate()) / DAY);

/** The day's habits as [{what, from, to, stay, likes, n}], times in ms. */
export function habits(at) {
    const start = midnight(at), day = number(at);
    const time = (hours, drift) => new Date(start.getFullYear(), start.getMonth(), start.getDate(), 0, Math.round(hours * 60 + drift)).getTime();
    const from = HABITS.map(([hours], i) => time(hours, i ? Math.round((chance(day, 'drift', i) * 2 - 1) * DRIFT / 2) : 0));
    return HABITS.map(([, what, stay, likes = []], n) => ({what, n, stay, likes, from: from[n], to: from[n + 1] ?? time(24, 0)}));
}

// Every place once, in an order of its own, before any comes again; and never the same one twice running.
function turn(places, count) {
    if (places.length < 2)
        return places[0] ?? null;
    const n = places.length, order = round => places.map(p => [chance('order', round, p), p]).sort((a, b) => a[0] - b[0]).map(([, p]) => p);
    const round = Math.floor(count / n), now = order(round);
    if (n > 2 && round > 0 && now[0] === order(round - 1)[n - 1])
        [now[0], now[1]] = [now[1], now[0]];
    return n === 2 ? places[count % 2] : now[count % n];
}

/**
 * What it is at just now. `places`: [{id, type}], where it could be. Returns {what, mood, place (an id or null), key, from, to}:
 * `to` is when that changes (ms), `key` names this stay.
 */
export function now(at, places = []) {
    const t = at.getTime(), day = number(at), all = habits(at), habit = all.findLast(h => h.from <= t) ?? all[0];
    const stays = Math.max(1, Math.round((habit.to - habit.from) / MINUTE / habit.stay)), long = (habit.to - habit.from) / stays;
    const stay = Math.min(stays - 1, Math.floor((t - habit.from) / long));
    const sorted = [...places].sort((a, b) => a.id < b.id ? -1 : 1);
    const liked = habit.likes.map(type => sorted.filter(p => p.type === type)).filter(list => list.length);
    let place;
    if (habit.what === 'sleep') {
        // where it went to bed, not somewhere else from midnight on
        const night = habit.n ? day : day - 1;
        place = (liked[0] ?? sorted).map(p => p.id)[Math.floor(chance(night, 'bed') * (liked[0] ?? sorted).length)];
    } else if (liked.length && (habit.what === 'eat' || chance(day, habit.n, stay, 'likes') < 0.8)) {
        place = turn(liked.flat().map(p => p.id), day + habit.n + stay);
    } else {
        // so many stays before this one, counted on from day to day
        const wandering = h => h.what === 'explore' ? Math.max(1, Math.round((h.to - h.from) / MINUTE / h.stay)) : 0;
        const before = all.slice(0, habit.n).reduce((sum, h) => sum + wandering(h), 0);
        place = turn(sorted.map(p => p.id), day * 23 + before + stay);
    }
    return {what: habit.what, mood: pick(MOODS, day, Math.floor(habit.n / 3), 'mood'), place: place ?? null, key: `${day}.${habit.n}.${stay}`,
        from: habit.from + stay * long, to: Math.round(habit.from + (stay + 1) * long)};
}

// minutes between two things it does by itself, while it stays somewhere
const PAUSES = {sleep: [25, 50], nap: [18, 35], rest: [7, 13], eat: [4, 7], explore: [4, 9], play: [2.5, 5]};
const PACE = {lazy: 1.35, curious: 0.9, playful: 0.75, grumpy: 1.15};

/** When it does something next, after `at` (ms), and a number to choose what by. */
export function beat({what, mood, key, from}, at) {
    const [least, most] = PAUSES[what];
    let t = from, n = 0;
    do
        t += Math.round((least + (most - least) * chance(key, 'beat', n++)) * PACE[mood] * MINUTE);
    while (t <= at);
    return {at: t, n, chance: chance(key, 'quirk', n)};
}
