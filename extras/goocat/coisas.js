// SPDX-License-Identifier: GPL-3.0-or-later
// As coisas do gato: o novelo, a tigela, os corações e as notas de música. Só desenho e números, sem GTK.
// Unidades do gato: x para a direita, y para baixo, o chão no 0. O contorno segue as cores dele, para ler em fundo claro e escuro.
const TAU = Math.PI * 2;
const PINK = '#e06a86', LIGHT = '#f7a3b4';
export const BALL = 8;          // raio do novelo

const ink = (cr, color, alpha = 1) => cr.setSourceRGBA(...[1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255), alpha);
const frac = v => v - Math.floor(v);

/** O novelo no (0, 0), rodado de `angle`. */
export function drawBall(cr, look, angle, alpha) {
    cr.newPath();
    cr.arc(0, 0, BALL, 0, TAU);
    ink(cr, PINK, alpha);
    cr.fillPreserve();
    ink(cr, look.rim, alpha);
    cr.setLineWidth(1.4);
    cr.stroke();
    cr.save();
    cr.arc(0, 0, BALL - 0.7, 0, TAU);
    cr.clip();
    cr.rotate(angle);
    ink(cr, LIGHT, alpha);
    cr.setLineWidth(0.9);
    for (const [turn, count] of [[0, 3], [TAU / 3, 2]]) {
        cr.rotate(turn);
        for (let i = 0; i < count; i++) {
            cr.newPath();
            cr.arc(0, BALL * 1.5, BALL * (0.9 + i * 0.35), 0, TAU);
            cr.stroke();
        }
    }
    cr.restore();
}

/** A tigela, com o meio da borda em `x`. */
export function drawBowl(cr, look, x, alpha) {
    const path = () => {
        cr.newPath();
        cr.moveTo(x - 11, -7);
        cr.lineTo(x + 11, -7);
        cr.lineTo(x + 8, 1);
        cr.lineTo(x - 8, 1);
        cr.closePath();
    };
    // a ração, um montinho por cima da borda
    cr.save();
    cr.translate(x, -7);
    cr.scale(8.5, 3);
    cr.newPath();
    cr.arc(0, 0, 1, Math.PI, TAU);
    cr.restore();
    ink(cr, '#a8703c', alpha);
    cr.fill();
    path();
    ink(cr, PINK, alpha);
    cr.fillPreserve();
    ink(cr, look.rim, alpha);
    cr.setLineWidth(1.4);
    cr.stroke();
}

/** Corações que sobem da cabeça; `t` de 0 a 1 é o carinho inteiro. */
export function drawHearts(cr, look, t) {
    [[-15, 0], [15, 0.22], [2, 0.42]].forEach(([x, start]) => {
        const k = (t - start) / 0.5;
        if (k <= 0 || k >= 1)
            return;
        const s = 2.6 + k * 1.2, alpha = Math.min(1, k * 5, (1 - k) * 2.5);
        cr.save();
        cr.translate(x + Math.sin(k * TAU) * 1.5, -46 - k * 20);
        cr.scale(s, s);
        cr.newPath();
        cr.moveTo(0, 1);
        cr.curveTo(-1.6, -0.1, -1, -1.3, 0, -0.5);
        cr.curveTo(1, -1.3, 1.6, -0.1, 0, 1);
        cr.closePath();
        cr.restore();
        ink(cr, look.body, alpha * 0.8);
        cr.setLineWidth(2.2);
        cr.strokePreserve();
        ink(cr, PINK, alpha);
        cr.fill();
    });
}

/** Notas dos dois lados, enquanto ele dança; `seconds` só cresce. */
export function drawNotes(cr, look, seconds) {
    for (const [side, lag] of [[-1, 0], [1, 0.5]]) {
        const k = frac(seconds / 2.4 + lag), x = side * (17 + k * 5) + Math.sin(k * TAU) * 1.5, y = -34 - k * 28, alpha = Math.sin(k * Math.PI);
        for (const [color, wide, seen] of [[look.body, 2.6, 0.8], [look.rim, 1.2, 1]]) {
            ink(cr, color, alpha * seen);
            cr.setLineWidth(wide);
            cr.newPath();
            cr.arc(x, y, 1.5, 0, TAU);
            cr.fillPreserve();
            cr.stroke();
            cr.newPath();
            cr.moveTo(x + 1.6, y);
            cr.lineTo(x + 1.6, y - 8);
            cr.lineTo(x + 5, y - 6);
            cr.stroke();
        }
    }
}
