package ai.kris;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;

/** The big feather on Kris's own screen. It fans out with your voice while it listens. */
final class FeatherView extends View {
    private final Feather feather = new Feather();
    private final Paint glow = new Paint(Paint.ANTI_ALIAS_FLAG), ring = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float dp;
    private final long zero = SystemClock.uptimeMillis();
    private String mood = "think";
    private double since, level;
    Voice voice;                   // set while listening

    FeatherView(Context context) {
        super(context);
        dp = getResources().getDisplayMetrics().density;
        ring.setStyle(Paint.Style.STROKE);
        ring.setStrokeWidth(1.6f * dp);
        setContentDescription("Kris");
    }

    void feel(String next) {
        mood = next;
        since = (SystemClock.uptimeMillis() - zero) / 1000.0;
        invalidate();
    }

    @Override
    protected void onDraw(Canvas c) {
        double now = (SystemClock.uptimeMillis() - zero) / 1000.0;
        level = voice == null ? 0 : level * 0.55 + voice.level * 0.45;
        float size = 1.75f * dp, cx = getWidth() / 2f, cy = getHeight() / 2f, radius = (float) (78 * (1 + 0.05 * Math.sin(now * 2.6) + 0.35 * level)) * dp;
        glow.setShader(new RadialGradient(cx, cy, radius, new int[]{Feather.fade(Feather.ACCENT, 0.34), Feather.fade(Feather.ACCENT, 0.12), Feather.fade(Feather.ACCENT, 0)},
                new float[]{0, 0.55f, 1}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, radius, glow);
        if (voice != null) {
            for (double k : new double[]{now * 0.9 % 1, (now * 0.9 + 0.5) % 1}) {
                ring.setColor(Feather.fade(Feather.ACCENT, 0.55 * (1 - k)));
                c.drawCircle(cx, cy, (float) (44 + 46 * k) * dp, ring);
            }
        }
        feather.draw(c, cx - 25 * size, cy - 27 * size, size, mood, now - since, Math.min(1, level), 0, 1);
        postInvalidateOnAnimation();
    }
}
