// SPDX-License-Identifier: GPL-3.0-or-later
// Plays a list of steps (quirks.js) with whichever cat is there, one after the other, as each comes to rest.
import GLib from 'gi://GLib';

export class Act {
    _steps = [];
    _timer = 0;

    /** `cat`: the homes; it tells `rested()`. */
    constructor(cat) {
        this._cat = cat;
    }

    get on() {
        return !!this._then;
    }

    /** `seat`: where it may walk, or null. `then()` once it is through, not when it is stopped. */
    run(steps, seat, then = () => {}) {
        this.stop();
        if (!this._cat.available)
            return false;
        Object.assign(this, {_steps: [...steps], _seat: seat, _then: then});
        this._next();
        return true;
    }

    stop() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        this._steps = [];
        if (this._then && this._cat.figure && this._cat.perch.held !== 'gone')
            this._ease();
        this._then = null;
    }

    _ease() {
        const {figure, perch} = this._cat;
        perch.turn();
        perch.look(0, 0);
        figure.go();
    }

    _next() {
        const step = this._steps.shift(), {figure, perch} = this._cat, seat = this._seat;
        if (!step) {
            this._ease();
            const then = this._then;
            this._then = null;
            return then();
        }
        this._wait = step.wait ?? 0;
        if (step.turn !== undefined)
            perch.turn(step.turn);
        if (step.look)
            perch.look(...step.look);
        if (step.play)
            perch.play(step.play, step.times);
        if (step.walk !== undefined && seat && seat.to - seat.from > 12 * figure.unit)
            perch.walk((seat.from + (seat.to - seat.from) * step.walk - seat.x) / figure.unit - perch.x);
        figure.go();
        if (perch.still)
            this._later(this._wait);
    }

    /** The cat came to rest. */
    rested() {
        if (this._then && !this._timer)
            this._later(this._wait);
    }

    // never from inside whatever told it
    _later(seconds) {
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, Math.max(20, seconds * 1000), () => {
            this._timer = 0;
            if (this._cat.available)
                this._next();
            else
                this.stop();
            return GLib.SOURCE_REMOVE;
        });
    }
}
