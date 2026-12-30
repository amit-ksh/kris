package ai.kris;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;

/** The peacock feather that is Kris's pointer. The same shapes and movements as app/feather.py; its tip is at (0, 0). */
final class Feather {
    static final int ACCENT = 0xFF2FD4B6;

    static final class Pose {
        double angle, scale = 1, dx, dy, fan, eyeX, eyeY, opacity = 1;
    }

    /** How long a mood that plays once lasts, or 0. */
    static double once(String mood) {
        return mood.equals("click") ? 0.45 : mood.equals("keys") ? 0.55 : 0;
    }

    static int tint(String mood, int otherwise) {
        switch (mood) {
            case "ask": return 0xFFFF9F0A;
            case "fail": return 0xFFFF5A4F;
            case "done": return 0xFF34D36A;
            default: return otherwise;
        }
    }

    static Pose pose(String mood, double t, double level, double lean) {
        Pose p = new Pose();
        double k, dip;
        switch (mood) {
            case "think":
                p.angle = 9 * Math.sin(t * 2.6);
                p.scale = 1 + 0.035 * Math.sin(t * 3.1);
                p.eyeX = 2.4 * Math.cos(t * 2.2);
                p.eyeY = 1.8 * Math.sin(t * 2.2);
                break;
            case "read":
                p.angle = 5 * Math.sin(t * 1.7);
                p.eyeX = 4.2 * Math.sin(t * 5.2);
                p.scale = 1.05;
                break;
            case "move":
                p.angle = Math.max(-24, Math.min(24, lean));
                p.fan = 0.25;
                break;
            case "type":
                p.angle = 7 * Math.sin(t * 21);
                p.dx = 1.8 * Math.sin(t * 15);
                p.dy = 1.6 * Math.abs(Math.sin(t * 21));
                p.eyeY = 1;
                break;
            case "click":
                dip = Math.sin(Math.PI * Math.min(1, t / 0.26));
                p.scale = 1 - 0.2 * dip;
                p.dx = p.dy = -2.5 * dip;
                p.fan = 0.5 * dip;
                break;
            case "keys":
                dip = Math.abs(Math.sin(Math.PI * Math.min(1, t / 0.55) * 2));
                p.scale = 1 - 0.13 * dip;
                p.dy = 3 * dip;
                break;
            case "open":
                k = Math.min(1, t / 0.7);
                p.angle = k < 1 ? 360 * (1 - Math.pow(1 - k, 3)) : 6 * Math.sin(t * 2.4);
                p.scale = 1 + 0.18 * Math.sin(Math.PI * k);
                p.fan = 1 - k;
                break;
            case "scroll":
                p.dy = 7 * Math.sin(t * 7.5);
                p.angle = 4 * Math.sin(t * 7.5);
                break;
            case "ask":
                double beat = t % 1.5;
                p.angle = 17 * Math.sin(beat * 30) * Math.max(0, 1 - beat / 0.45);
                p.scale = 1.08 + 0.05 * Math.sin(t * 4);
                p.fan = 0.3;
                break;
            case "point":
                p.dx = p.dy = 4.5 * Math.abs(Math.sin(t * 3.4));
                p.scale = 1.04;
                p.fan = 0.2;
                break;
            case "wait":
                p.scale = 0.9;
                p.opacity = 0.55 + 0.15 * Math.sin(t * 1.8);
                p.angle = 4 * Math.sin(t * 1.2);
                break;
            case "listen":
                p.angle = 3 * Math.sin(t * 3);
                p.scale = 1.04 + 0.22 * level;
                p.fan = Math.min(1, 0.2 + level * 1.4);
                break;
            case "done":
                k = Math.min(1, t / 0.55);
                p.scale = 1 + 0.38 * Math.sin(Math.PI * k);
                p.fan = k;
                p.angle = -10 * Math.sin(Math.PI * k);
                break;
            case "fail":
                k = Math.min(1, t / 0.4);
                p.angle = 34 * k + 3 * Math.sin(t * 9) * (1 - k);
                p.scale = 1 - 0.08 * k;
                break;
            default:
        }
        return p;
    }

    private static Path shape(float... v) {
        Path path = new Path();
        path.moveTo(v[0], v[1]);
        for (int i = 2; i < v.length; i += 6) path.cubicTo(v[i], v[i + 1], v[i + 2], v[i + 3], v[i + 4], v[i + 5]);
        path.close();
        return path;
    }

    // the same four shapes as the logo, with the tip moved to the origin
    static final Path VANE = shape(0, 0, 15, 9, 24, 21, 24, 33, 24, 45, 14, 53, 0, 53, -14, 53, -24, 45, -24, 33, -24, 21, -15, 9, 0, 0);
    private static final Path RING = shape(0, 15, 9, 21, 15, 28, 15, 36, 15, 44, 8, 49, 0, 49, -8, 49, -15, 44, -15, 36, -15, 28, -9, 21, 0, 15);
    private static final Path EYE = shape(0, 26, 6, 26, 10, 30, 10, 36, 10, 41, 6, 45, 2.5f, 45, 1, 45, .8f, 42.4f, 0, 42.4f,
            -.8f, 42.4f, -1, 45, -2.5f, 45, -6, 45, -10, 41, -10, 36, -10, 30, -6, 26, 0, 26);
    private static final Shader BODY = new LinearGradient(0, 0, 0, 53, 0xFF46E0C3, 0xFF0E7C6C, Shader.TileMode.CLAMP);

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path curve = new Path();

    Feather() {
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeCap(Paint.Cap.ROUND);
        line.setStrokeJoin(Paint.Join.ROUND);
    }

    static int fade(int colour, double alpha) {
        return Color.argb((int) (255 * Math.max(0, Math.min(1, alpha))), Color.red(colour), Color.green(colour), Color.blue(colour));
    }

    private void stroke(Canvas c, Path path, int colour, float width) {
        line.setColor(colour);
        line.setStrokeWidth(width);
        c.drawPath(path, line);
    }

    /** One unit is one dp when `unit` is the screen's density. */
    void draw(Canvas c, float x, float y, float unit, String mood, double t, double level, double lean, double opacity) {
        Pose p = pose(mood, t, level, lean);
        int saved = opacity * p.opacity < 0.995
                ? c.saveLayerAlpha(x - 140 * unit, y - 140 * unit, x + 140 * unit, y + 140 * unit, (int) (255 * Math.max(0, opacity * p.opacity))) : c.save();
        c.translate(x + (float) p.dx * unit, y + (float) p.dy * unit);
        c.rotate((float) (-42 + p.angle));
        float size = 0.72f * (float) p.scale * unit;
        c.scale(size, size);

        for (int i = 0; i < 9; i++) {                       // loose barbs that stir, and open out when excited
            float along = 46 + i * 4.3f, from = 1 + Math.max(0, i - 2) * 1.1f;
            double stir = 2.2 * Math.sin(t * 5 + i * 0.9), reach = (19 - i * 1.2) * (1 + 0.55 * p.fan);
            for (int side = -1; side <= 1; side += 2) {
                curve.rewind();
                curve.moveTo(from, along);
                curve.quadTo((float) (from + side * reach * 0.7), along - 3, (float) (from + side * (reach + stir)), (float) (along - 10 - 6 * p.fan));
                stroke(c, curve, Color.argb(210 - i * 16, 79, 227, 198), 1.7f);
            }
        }
        for (float[] shadow : new float[][]{{5, 26}, {3, 40}}) {
            c.save();
            c.translate(shadow[0], shadow[0]);
            fill.setColor(Color.argb((int) shadow[1], 0, 0, 0));
            c.drawPath(VANE, fill);
            c.restore();
        }
        curve.rewind();
        curve.moveTo(0, 50);
        curve.cubicTo(1, 66, 4, 78, 10 + 3 * (float) Math.sin(t * 3), 90);
        stroke(c, curve, Color.WHITE, 5.4f);
        stroke(c, curve, 0xFF1FA99A, 3);
        fill.setColor(Color.WHITE);
        fill.setShader(BODY);
        c.drawPath(VANE, fill);
        fill.setShader(null);
        stroke(c, VANE, Color.WHITE, 2.8f);
        fill.setColor(tint(mood, 0xFFCFFBE6));
        c.drawPath(RING, fill);
        c.translate((float) p.eyeX, (float) p.eyeY);
        fill.setColor(0xFF10275E);
        c.drawPath(EYE, fill);
        fill.setColor(0xEBFFFFFF);
        c.drawCircle(3.6f, 32.5f, 2.3f, fill);
        c.restoreToCount(saved);
    }

    /** A tiny feather for bursts and trails. */
    void mini(Canvas c, float x, float y, float angle, float size, int colour) {
        c.save();
        c.translate(x, y);
        c.rotate(angle);
        c.scale(size, size);
        fill.setColor(colour);
        c.drawPath(VANE, fill);
        c.restore();
    }
}
