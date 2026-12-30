// SPDX-License-Identifier: GPL-3.0-or-later
// Paints draw.js's shapes with Cairo, which is what a GNOME Shell drawing area hands out.
import Cairo from 'cairo';

const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255);

export function paint(cr, list) {
    cr.setLineCap(Cairo.LineCap.ROUND);
    cr.setLineJoin(Cairo.LineJoin.ROUND);
    cr.setFillRule(Cairo.FillRule.EVEN_ODD);
    for (const s of list) {
        const alpha = Math.max(0, Math.min(1, s.alpha ?? 1));
        cr.newPath();
        for (const p of s.paths) {
            const n = p.length;
            if (s.sharp || n < 5) {
                p.forEach(([x, y], i) => i ? cr.lineTo(x, y) : cr.moveTo(x, y));
            } else {
                const mid = i => [(p[i % n][0] + p[(i + 1) % n][0]) / 2, (p[i % n][1] + p[(i + 1) % n][1]) / 2];
                let [x, y] = s.closed ? mid(n - 1) : p[0];
                cr.moveTo(x, y);
                for (let i = s.closed ? 0 : 1; i < (s.closed ? n : n - 1); i++) {
                    const [qx, qy] = p[i], [ex, ey] = !s.closed && i === n - 2 ? p[n - 1] : mid(i);
                    cr.curveTo(x + (qx - x) * 2 / 3, y + (qy - y) * 2 / 3, ex + (qx - ex) * 2 / 3, ey + (qy - ey) * 2 / 3, ex, ey);
                    [x, y] = [ex, ey];
                }
            }
            if (s.closed)
                cr.closePath();
        }
        if (s.fill) {
            cr.setSourceRGBA(...rgb(s.fill), alpha);
            s.stroke ? cr.fillPreserve() : cr.fill();
        }
        if (s.stroke) {
            cr.setSourceRGBA(...rgb(s.stroke), alpha);
            cr.setLineWidth(s.width);
            cr.stroke();
        }
    }
}
