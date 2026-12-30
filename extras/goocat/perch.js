// SPDX-License-Identifier: GPL-3.0-or-later
// The cat on its perch: it holds a pose, plays a move, walks a little along the edge, and goes back to the pose. No GNOME in here.
// `still` says that nothing would change in the next frame, so nothing has to be drawn.
import {ALL as MOVES, LEDGE, LOAF, LOW} from './cat/house.js';
import {SIT, clamp, mix, pose, smooth} from './cat/moves.js';

const SIDE = -0.35;             // turned a little, so that it has a shape and not only a face
const SIDES = {ledge: -1.15, loaf: -0.7};       // and more, lying along something
const WALKS = 1.35;             // turned this far to walk along an edge

/** The poses it can hold, drawn to be read at the height of a taskbar: big clear shapes, no small paws. */
export const HOLDS = {
    sit: SIT,
    alert: pose({hy: 33, cy: 19, earL: -0.12, earR: -0.12}, SIT),
    // hot: as much of it on the cool floor as it can
    flat: pose({py: 6, cy: 6, cz: 5, hy: 13, hz: 13, open: 0.5, earL: 0.35, earR: 0.35, flz: 14, frz: 14, flx: 9, frx: -9,
        blx: 11, brx: -11, blz: -8, brz: -8, ts: 0.9}, SIT),
    sleep: MOVES.doze.at(0),
    loaf: LOAF,
    ledge: LEDGE,
    boxed: LOW,
    nod: pose({open: 0.3, hpitch: 0.28, hroll: 0.2, hy: 27, hz: 9, earL: 0.25, earR: 0.25}, SIT),
    gone: pose({melt: 1, open: 0, earL: 0.7, earR: 0.7}),
};
const LAIN = ['sleep'];           // it lies down to it, and gets up from it

const near = d => Math.atan2(Math.sin(d), Math.cos(d));

export class Perch {
    constructor(held = 'sit') {
        this.held = held;
        this.move = null;
        this._next = null;
        this.sunk = held === 'gone' ? 1 : 0;
        this._t = 0;
        this._from = null;
        this._blend = 1;
        this._over = 0.35;
        this._look = [0, 0];
        this._want = [0, 0];
        this._blink = 1;
        this._paw = 'dabRight';
        this._since = Infinity;
        this._yaw = this._side = SIDE;
        this._rounds = this._left = 0;
        /** How far it has walked from its place, to the right, in its units. */
        this.x = 0;
        this._hold = -1;
    }

    /** The pose to keep. It melts away for `gone`, and pours out again after it. */
    hold(name) {
        if (!Object.hasOwn(HOLDS, name) || name === this.held)
            return;
        const was = this.held, down = LAIN.includes(name), up = LAIN.includes(was);
        // whatever it is doing it finishes, unless it has to get up, lie down or go
        if (this.move && down === up && name !== 'gone') {
            this.held = name;
            this.turn();
            return;
        }
        this._leave(was === 'gone' || name === 'gone' ? 0.5 : 0.7);
        this.held = name;
        if (name !== 'gone')
            this.turn();
        this._t = this._left = 0;
        this._rounds = 1;
        this._next = null;
        this.move = down === up || [was, name].includes('gone') ? null : down ? 'nestle' : 'rouse';
    }

    /** Gone at once, for when nobody sees it go. */
    vanish() {
        Object.assign(this, {held: 'gone', move: null, sunk: 1, x: 0, _t: 0, _blend: 1, _blink: 1, _hold: -1, _left: 0, _next: null, _yaw: SIDE, _side: SIDE, _look: [0, 0], _want: [0, 0]});
    }

    /** Goes on from this picture instead of from its own. */
    take(from) {
        this._from = from;
    }

    /** `rounds`: how often, for a move that ends where it begins. */
    play(name, rounds = 1) {
        const move = MOVES[name];
        if (!move || this.held === 'gone' || name === this.move)
            return;
        const lies = LAIN.includes(this.held);
        this._leave(lies || move.loop ? 0.45 : 0.16);
        this.move = name;
        this._rounds = rounds;
        this._next = lies && move.ends !== 'doze' ? 'nestle' : null;
        this._t = this._left = 0;
    }

    /** So far along the edge it sits on, to the right, or to the left below 0. */
    walk(far) {
        if (this.held === 'gone' || LAIN.includes(this.held) || Math.abs(far) < 1)
            return;
        this._leave(0.45);
        this.move = 'stroll';
        this._rounds = Infinity;
        this._next = null;
        this._t = 0;
        this._left = far;
        this._side = Math.sign(far) * WALKS;
    }

    /** Which way it sits: 0 looks at you, Math.PI away from you, nothing as it likes to. */
    turn(side = (SIDES[this.held] ?? SIDE) * (this._side < 0 ? 1 : -1)) {
        this._side = side;
    }

    // from here on the picture is mixed from what is on screen now
    _leave(over) {
        this._from = this._raw();
        this._blend = 0;
        this._over = over;
    }

    press() {
        this._hold = 0;
    }

    release() {
        if (this._hold >= 0 && this._hold < 0.35) {
            if (this._since < 0.7)
                this._paw = this._paw === 'dabLeft' ? 'dabRight' : 'dabLeft';
            this.play(this._since < 0.7 ? this._paw : this.held === 'sleep' ? 'stir' : 'rub');
            this._since = 0;
        }
        this._hold = -1;
    }

    /** The button went up where nobody could tell it. */
    drop() {
        this._hold = -1;
    }

    scroll() {
        this.play('tumble');
    }

    /** Where the pointer is from the cat: right and down, -1 to 1. (0, 0) looks ahead again. */
    look(x, y) {
        this._want = [clamp(x, -1, 1), clamp(y, -1, 1)];
    }

    blink() {
        if (this.still)
            this._blink = 0;
    }

    /** One breath, for a sleeper. */
    breathe() {
        if (this.still && this.held === 'sleep')
            this.move = 'doze';
    }

    get still() {
        return !this.move && this._blend >= 1 && this._blink >= 1 && this._hold < 0 && this._yaw === this._side &&
            this._look.every((v, i) => v === this._want[i]) && this.sunk === (this.held === 'gone' ? 1 : 0);
    }

    tick(dt) {
        dt = Math.min(dt, 0.1);
        this._since += dt;
        this._blend = Math.min(1, this._blend + dt / this._over);
        this._blink = Math.min(1, this._blink + dt / 0.24);
        this._look = this._look.map((v, i) => {
            const d = this._want[i] - v;
            return Math.abs(d) < 0.01 ? this._want[i] : v + d * Math.min(1, dt * 9);
        });
        const off = near(this._side - this._yaw);
        this._yaw = Math.abs(off) < 0.01 ? this._side : near(this._yaw + off * Math.min(1, dt * 6));
        const sink = this.held === 'gone';
        if (!sink || this._blend >= 1)      // it is a puddle first, then it sinks into the bar
            this.sunk = clamp(this.sunk + (sink ? dt : -dt) / 0.35);
        if (this._hold >= 0) {
            const was = this._hold;
            this._hold += dt;
            if (was < 0.35 && this._hold >= 0.35)
                this.play('pounce');
        }
        if (this._left)
            this._walk(dt);
        const move = MOVES[this.move];
        if (move) {
            this._t += this._left ? 0 : dt / move.seconds;
            if (this._t >= 1 && --this._rounds > 0) {
                this._t -= 1;
            } else if (this._t >= 1) {
                const next = this._next;
                if (this.move !== 'doze')         // a breath ends in the picture it began with
                    this._leave(0.35);
                this.move = this._next = null;
                this._t = 0;
                if (next)
                    this.move = next;
            }
        }
    }

    // once it has turned, at the speed that keeps its paws planted
    _walk(dt) {
        const {speed, seconds} = MOVES.stroll, way = Math.sign(this._left);
        const step = Math.min(Math.abs(this._left), speed * dt * Math.max(0, Math.cos(near(this._side - this._yaw)) * 2 - 1));
        this.x += way * step;
        this._left -= way * step;
        this._t = (this._t + step / (speed * seconds)) % 1;
        if (Math.abs(this._left) < 0.01) {
            this._left = 0;
            this._leave(0.6);
            this.move = null;
            this._t = 0;
            this.turn();
        }
    }

    _raw() {
        const now = this.move ? MOVES[this.move].at(Math.min(1, this._t)) : HOLDS[this.held];
        return this._blend < 1 ? mix(this._from, now, smooth(this._blend), true) : now;
    }

    pose() {
        const p = {...this._raw()}, [x, y] = this._look;
        if (x || y) {
            const eyes = this.move ? 0 : 1;
            p.lookx = clamp(p.lookx + x * eyes, -1, 1);
            p.looky = clamp(p.looky - y * eyes, -1, 1);
            p.hyaw = near(p.hyaw + x * 0.35 * eyes);
        }
        if (this._blink < 1)
            p.open *= 1 - 0.95 * Math.sin(this._blink * Math.PI);
        p.yaw = near(p.yaw + this._yaw);
        return p;
    }
}
