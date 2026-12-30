package ai.kris;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/**
 * Everything Kris draws over the screen: the feather, the lock-on round what it touches, the scan while it reads and the
 * glow round the edges. The same motion as app/cursor.py. It never takes a touch.
 */
final class Stage extends View {
    private static final double SWEEP = 0.75;
    private final float dp;
    private final Feather feather = new Feather();
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG), brush = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final long zero = SystemClock.uptimeMillis();
    private final int[] offset = new int[2];
    private final List<float[]> trail = new ArrayList<>();
    private final List<RectF> found = new ArrayList<>();
    private double[] hits = new double[0];

    private float x, y, fromX, fromY, midX, midY, toX, toY;
    private double begun, duration, clicked = -9, born = -9, leaving, moodSince, baseSince, lean;
    private boolean travelling;
    private String mood = "think", base = "think";
    private Runnable arrived;
    private RectF lock, scan;
    private double lockSince, lockLife, scanSince = -9, auraSince, auraEnds;
    private int aura = Feather.ACCENT;

    Stage(Context context) {
        super(context);
        dp = getResources().getDisplayMetrics().density;
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeCap(Paint.Cap.ROUND);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    private double now() {
        return (SystemClock.uptimeMillis() - zero) / 1000.0;
    }

    private static double ease(double t) {
        return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    }

    private static double clamp(double v) {
        return Math.max(0, Math.min(1, v));
    }

    // ----- what the service asks for -----
    void appear(float atX, float atY) {
        x = atX;
        y = atY;
        born = auraSince = now();
        leaving = auraEnds = 0;
        aura = Feather.ACCENT;
        invalidate();
    }

    void feel(String next) {
        double now = now();
        if (Feather.once(next) > 0) {
            mood = next;
            moodSince = now;
        } else if (!next.equals(base) || !mood.equals(next)) {
            base = mood = next;
            baseSince = moodSince = now;
        }
        aura = next.equals("ask") || next.equals("done") || next.equals("fail") ? Feather.tint(next, aura) : Feather.ACCENT;
        invalidate();
    }

    /** Travel along a shallow curve, then do something. */
    void glide(float goX, float goY, Runnable then) {
        float dx = goX - x, dy = goY - y, distance = (float) Math.hypot(dx, dy);
        arrived = then;
        fromX = x;
        fromY = y;
        toX = goX;
        toY = goY;
        float bend = distance < 1 ? 0 : Math.min(90 * dp, distance * 0.18f) / distance;
        midX = x + dx / 2 - dy * bend;
        midY = y + dy / 2 + dx * bend;
        begun = now();
        duration = Math.max(0.24, Math.min(0.55, 0.2 + distance / dp / 1800));
        travelling = true;
        trail.clear();
        invalidate();
    }

    void click() {
        clicked = now();
        feel("click");
    }

    void lock(int[] box, boolean hold) {
        lock = new RectF(box[0], box[1], box[2], box[3]);
        lockSince = now();
        lockLife = hold ? 1e9 : 1.15;
        invalidate();
    }

    void unlock() {
        lock = null;
    }

    /** A beam runs down the screen, and each thing really found there lights up as it is reached. */
    void read(RectF area, List<Core.Element> elements) {
        scan = area;
        scanSince = now();
        found.clear();
        for (Core.Element e : elements) {
            if (found.size() < 80 && e.box[2] - e.box[0] > 3 * dp && e.box[3] - e.box[1] > 3 * dp) found.add(new RectF(e.box[0], e.box[1], e.box[2], e.box[3]));
        }
        hits = new double[found.size()];
        java.util.Arrays.fill(hits, -1);
        invalidate();
    }

    void leave(double after) {
        leaving = auraEnds = now() + after;
        invalidate();
    }

    // ----- drawing -----
    private int teal(double alpha) {
        return Feather.fade(Feather.ACCENT, alpha);
    }

    private void line(Canvas c, float x1, float y1, float x2, float y2, int colour, float width) {
        pen.setColor(colour);
        pen.setStrokeWidth(width * dp);
        c.drawLine(x1, y1, x2, y2, pen);
    }

    private void brackets(Canvas c, RectF b, float arm, int colour, float width) {
        for (int i = 0; i < 4; i++) {
            float px = i % 2 == 0 ? b.left : b.right, py = i < 2 ? b.top : b.bottom, sx = i % 2 == 0 ? arm : -arm, sy = i < 2 ? arm : -arm;
            line(c, px, py, px + sx, py, colour, width);
            line(c, px, py, px, py + sy, colour, width);
        }
    }

    /** Wide and faint to thin and bright, so it looks lit. */
    private void glowing(Canvas c, RectF b, float arm, double alpha, float core) {
        brackets(c, b, arm, teal(alpha * 0.10), core + 7);
        brackets(c, b, arm, teal(alpha * 0.24), core + 3);
        brackets(c, b, arm, teal(alpha), core);
    }

    private static RectF grown(RectF r, float by) {
        return new RectF(r.left - by, r.top - by, r.right + by, r.bottom + by);
    }

    @Override
    protected void onDraw(Canvas c) {
        double now = now();
        if (leaving > 0 && now > leaving + 0.6) return;         // nothing left to draw, so stop asking for frames
        getLocationOnScreen(offset);
        drawAura(c, now);
        c.save();
        c.translate(-offset[0], -offset[1]);
        drawScan(c, now);
        drawLock(c, now);
        Runnable then = null;
        if (travelling) {
            double t = Math.min(1, (now - begun) / duration), k = ease(t);
            x = (float) (fromX * (1 - k) * (1 - k) + midX * 2 * (1 - k) * k + toX * k * k);
            y = (float) (fromY * (1 - k) * (1 - k) + midY * 2 * (1 - k) * k + toY * k * k);
            if (t >= 1) {
                travelling = false;
                then = arrived;
                arrived = null;
            }
        }
        drawFeather(c, now);
        c.restore();
        if (then != null) post(then);
        postInvalidateOnAnimation();
    }

    private void drawFeather(Canvas c, double now) {
        double arrive = clamp((now - born) / 0.3), alpha = arrive * (leaving > 0 && now > leaving ? clamp(1 - (now - leaving) / 0.35) : 1);
        if (alpha <= 0) return;
        double limit = Feather.once(mood);
        if (limit > 0 && now - moodSince > limit) {
            mood = base;
            moodSince = baseSince;
        }
        String shown = travelling ? "move" : mood;
        double t = now - moodSince;
        int colour = Feather.tint(shown, Feather.ACCENT);
        float cx = x + 12 * dp, cy = y + 14 * dp, radius = (float) (34 * (1 + 0.07 * Math.sin(now * 2.6))) * dp;
        brush.setShader(new RadialGradient(cx, cy, radius, new int[]{Feather.fade(colour, 0.47 * alpha), Feather.fade(colour, 0.22 * alpha), Feather.fade(colour, 0)},
                new float[]{0, 0.55f, 1}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, radius, brush);
        brush.setShader(null);
        if (shown.equals("ask") || shown.equals("point")) {     // rings while it points or needs you
            for (double k : new double[]{now * 0.9 % 1, (now * 0.9 + 0.5) % 1}) {
                pen.setColor(Feather.fade(colour, 0.59 * (1 - k) * alpha));
                pen.setStrokeWidth(1.6f * dp);
                c.drawCircle(cx, cy, (float) (18 + 36 * k) * dp, pen);
            }
        }
        double age = now - clicked;                             // ripples where it tapped
        for (double delay : new double[]{0, 0.12}) {
            double k = (age - delay) / 0.43;
            if (k < 0 || k > 1) continue;
            float size = (float) (6 + 30 * ease(k)) * dp;
            brush.setColor(teal((1 - k) * 0.2));
            c.drawCircle(x, y, size, brush);
            pen.setColor(teal((1 - k) * 0.85));
            pen.setStrokeWidth(2.2f * dp);
            c.drawCircle(x, y, size, pen);
        }
        lean = lean * 0.6 + (trail.isEmpty() ? 0 : (x - trail.get(trail.size() - 1)[0]) / dp * 2.2) * 0.4;
        if (travelling) {
            trail.add(new float[]{x, y});
            if (trail.size() > 7) trail.remove(0);
        } else trail.clear();
        for (int i = 0; i < trail.size() - 1; i++) {
            float[] past = trail.get(i);
            if (Math.abs(past[0] - x) + Math.abs(past[1] - y) > 4 * dp) feather.mini(c, past[0], past[1], -42, (0.12f + 0.026f * i) * dp, teal(0.14 + 0.09 * i));
        }
        if (shown.equals("type")) {                             // ink dots off the quill
            for (int i = 0; i < 4; i++) {
                double k = (now * 2.4 + i * 0.25) % 1;
                brush.setColor(teal(0.9 * (1 - k)));
                c.drawCircle(x - (float) (4 + 20 * k) * dp, y + (float) (3 + 3 * Math.sin(i * 2 + now * 9)) * dp, (float) (2.4 * (1 - k) + 0.6) * dp, brush);
            }
        }
        c.save();
        if (arrive < 1) {                                       // it unfurls as it arrives
            float grow = (float) (0.4 + 0.6 * ease(arrive));
            c.rotate((float) (-70 * (1 - ease(arrive))), x, y);
            c.scale(grow, grow, x, y);
        }
        feather.draw(c, x, y, dp * 1.05f, shown, t, 0, lean, alpha);
        c.restore();
        if (shown.equals("done") && t < 0.9) {                  // a burst of small feathers
            for (int i = 0; i < 10; i++) {
                double angle = i * 0.628, far = (16 + 46 * ease(Math.min(1, t / 0.8))) * dp;
                feather.mini(c, cx + (float) (Math.cos(angle) * far), cy + (float) (Math.sin(angle) * far), (float) Math.toDegrees(angle) - 90,
                        0.17f * dp, Feather.fade(0xFF34D36A, 0.9 * (1 - t / 0.9)));
            }
        }
    }

    private void drawLock(Canvas c, double now) {
        if (lock == null) return;
        double age = now - lockSince;
        if (age > lockLife) {
            lock = null;
            return;
        }
        double fade = Math.min(1, age / 0.12) * clamp((lockLife - age) / 0.3);
        double grow = 3 + 18 * (1 - ease(Math.min(1, age / 0.38))) + (lockLife > 1e6 ? 2.5 * Math.sin(age * 4) : 0);
        RectF box = grown(lock, (float) grow * dp);
        pen.setColor(teal(0.14 * fade));
        pen.setStrokeWidth(6 * dp);
        c.drawRoundRect(box, 9 * dp, 9 * dp, pen);
        pen.setColor(teal(0.7 * fade));                         // dashes march round it
        pen.setStrokeWidth(1.2f * dp);
        pen.setPathEffect(new DashPathEffect(new float[]{4.8f * dp, 6 * dp}, (float) (-age * 26) * dp));
        c.drawRoundRect(box, 7 * dp, 7 * dp, pen);
        pen.setPathEffect(null);
        glowing(c, box, Math.max(6 * dp, Math.min(18 * dp, Math.min(box.width() / 3, box.height() / 2.5f))), fade, 2.4f);
        double k = (age - 0.38) / 0.4;                          // one pulse as it locks
        if (k >= 0 && k <= 1) {
            pen.setColor(teal((1 - k) * 0.8 * fade));
            pen.setStrokeWidth(1.4f * dp);
            c.drawRoundRect(grown(box, (float) (14 * k) * dp), 10 * dp, 10 * dp, pen);
        }
    }

    private void drawScan(Canvas c, double now) {
        double age = now - scanSince, life = 1.5;
        if (scan == null || age > life) return;
        double fade = Math.min(1, age / 0.12) * clamp((life - age) / 0.3), beam = fade * clamp(1 - (age - SWEEP) / 0.25);
        float at = scan.top + scan.height() * (float) ease(Math.min(1, age / SWEEP)), tail = 130 * dp, top = Math.max(scan.top, at - tail);
        if (at > top) {
            brush.setShader(new LinearGradient(0, at - tail, 0, at, teal(0), teal(0.24 * beam), Shader.TileMode.CLAMP));
            c.drawRect(scan.left, top, scan.right, at, brush);
            brush.setShader(null);
            float grid = 22 * dp;                               // a dot grid wakes behind the beam
            for (float row = scan.top + (float) Math.ceil((top - scan.top) / grid) * grid; row < at; row += grid) {
                brush.setColor(teal(0.8 * beam * (1 - (at - row) / tail)));
                for (float column = scan.left + grid / 2; column < scan.right; column += grid) c.drawCircle(column, row, 1.1f * dp, brush);
            }
        }
        line(c, scan.left, at, scan.right, at, teal(0.10 * beam), 9);
        line(c, scan.left, at, scan.right, at, teal(0.24 * beam), 5);
        line(c, scan.left, at, scan.right, at, teal(beam), 2);
        line(c, scan.left, at, scan.right, at, Feather.fade(0xFFEBFFFA, 0.9 * beam), 1);
        for (int i = 0; i < found.size(); i++) {                // lock a bracket on each thing it found
            RectF item = found.get(i);
            if (at < item.centerY()) continue;
            if (hits[i] < 0) hits[i] = age;
            double flash = clamp(1 - (age - hits[i]) / 0.35);
            brush.setColor(teal(0.22 * flash * fade));
            c.drawRect(item, brush);
            brackets(c, grown(item, (float) (2 + 7 * flash) * dp), Math.max(3 * dp, Math.min(9 * dp, Math.min(item.width(), item.height()) / 3)), teal((0.6 + 0.4 * flash) * fade), 1.5f);
        }
    }

    /** A glow round the edges, so it is always plain that Kris is at work. */
    private void drawAura(Canvas c, double now) {
        double fade = Math.min(1, (now - auraSince) / 0.45) * (auraEnds > 0 && now > auraEnds ? clamp(1 - (now - auraEnds) / 0.6) : 1);
        if (fade <= 0) return;
        float w = getWidth(), h = getHeight(), thick = 18 * dp;
        double breathe = 0.78 + 0.22 * Math.sin(now * 2.2);
        int[] shades = {Feather.fade(aura, 0.42 * fade * breathe), Feather.fade(aura, 0.12 * fade * breathe), Feather.fade(aura, 0)};
        float[] stops = {0, 0.45f, 1};
        float[][] sides = {{0, 0, 0, thick, 0, 0, w, thick}, {w, 0, w - thick, 0, w - thick, 0, w, h}, {0, h, 0, h - thick, 0, h - thick, w, h}, {0, 0, thick, 0, 0, 0, thick, h}};
        for (float[] s : sides) {
            brush.setShader(new LinearGradient(s[0], s[1], s[2], s[3], shades, stops, Shader.TileMode.CLAMP));
            c.drawRect(s[4], s[5], s[6], s[7], brush);
        }
        float total = 2 * (w + h), reach = 150 * dp;            // two lights that run clockwise round the screen
        float[] starts = {0, w, w + h, 2 * w + h};
        for (int side = 0; side < 4; side++) {
            boolean flat = side % 2 == 0;
            float length = flat ? w : h;
            for (double from : new double[]{0, 0.5}) {
                float head = (float) ((now * 0.16 + from) % 1) * total;
                for (float place : new float[]{head - total, head, head + total}) {
                    float local = place - starts[side];
                    if (local < -reach || local > length + reach) continue;
                    float along = side < 2 ? local : length - local;
                    for (float[] depth : new float[][]{{3 * dp, 1}, {9 * dp, 0.32f}}) {
                        int[] light = {Feather.fade(aura, 0), Feather.fade(aura, depth[1] * fade), Feather.fade(aura, 0)};
                        brush.setShader(flat ? new LinearGradient(along - reach, 0, along + reach, 0, light, null, Shader.TileMode.CLAMP)
                                : new LinearGradient(0, along - reach, 0, along + reach, light, null, Shader.TileMode.CLAMP));
                        if (side == 0) c.drawRect(0, 0, w, depth[0], brush);
                        else if (side == 1) c.drawRect(w - depth[0], 0, w, h, brush);
                        else if (side == 2) c.drawRect(0, h - depth[0], w, h, brush);
                        else c.drawRect(0, 0, depth[0], h, brush);
                    }
                }
            }
        }
        brush.setShader(null);
    }
}
