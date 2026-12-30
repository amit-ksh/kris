package ai.kris;

import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.animation.PathInterpolator;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The black pill that says what Kris is doing, with Stop always on it, and the card that asks for your yes. */
final class Island extends LinearLayout {
    static final Typeface FONT = Typeface.create("sans-serif", Typeface.NORMAL), STRONG = Typeface.create("sans-serif-medium", Typeface.NORMAL);
    private final float dp;
    private final TextView says, under;
    private final ImageView mark;
    private final LinearLayout answers;
    final TextView next, stop, yes, no;
    private ObjectAnimator sway;

    Island(Context context) {
        super(context);
        dp = getResources().getDisplayMetrics().density;
        setOrientation(VERTICAL);
        setBackground(round(0xFF0B0B0D, 18, 0x8C2FD4B6));
        setPadding(px(14), px(9), px(9), px(9));
        setElevation(px(8));
        LinearLayout row = new LinearLayout(context);
        row.setGravity(Gravity.CENTER_VERTICAL);
        mark = new ImageView(context);
        mark.setImageResource(R.drawable.mark);
        row.addView(mark, new LayoutParams(px(26), px(26)));
        LinearLayout words = new LinearLayout(context);
        words.setOrientation(VERTICAL);
        says = label(15, 0xFFF5F5F7, STRONG);
        says.setMaxLines(4);
        says.setEllipsize(TextUtils.TruncateAt.END);
        under = label(12, 0x99F5F5F7, FONT);
        under.setSingleLine(true);
        under.setEllipsize(TextUtils.TruncateAt.END);
        words.addView(says);
        words.addView(under);
        LayoutParams middle = new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1);
        middle.setMargins(px(12), 0, px(10), 0);
        row.addView(words, middle);
        next = button("Next", 0xFF14A38C, Color.WHITE);
        stop = button("Stop", 0xFFFF453A, Color.WHITE);
        row.addView(next, new LayoutParams(LayoutParams.WRAP_CONTENT, px(40)));
        LayoutParams last = new LayoutParams(LayoutParams.WRAP_CONTENT, px(40));
        last.leftMargin = px(6);
        row.addView(stop, last);
        addView(row);
        answers = new LinearLayout(context);
        answers.setPadding(0, px(10), px(5), px(3));
        no = button("Don’t", 0xFF303136, 0xFFF5F5F7);
        yes = button("Allow", 0xFF32D4B6, 0xFF03211C);
        answers.addView(no, new LayoutParams(0, px(46), 1));
        LayoutParams right = new LayoutParams(0, px(46), 1);
        right.leftMargin = px(8);
        answers.addView(yes, right);
        addView(answers);
    }

    private int px(float n) {
        return Math.round(n * dp);
    }

    private GradientDrawable round(int colour, float radius, int edge) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(colour);
        shape.setCornerRadius(radius * dp);
        if (edge != 0) shape.setStroke(Math.max(1, px(1)), edge);
        return shape;
    }

    private TextView label(float size, int colour, Typeface font) {
        TextView view = new TextView(getContext());
        view.setTextSize(size);
        view.setTextColor(colour);
        view.setTypeface(font);
        return view;
    }

    private RippleDrawable pressable(int back) {
        return new RippleDrawable(ColorStateList.valueOf(0x40FFFFFF), round(back, 11, 0), null);
    }

    private TextView button(String words, int back, int ink) {
        TextView view = label(14, ink, STRONG);
        view.setText(words);
        view.setGravity(Gravity.CENTER);
        view.setPadding(px(14), 0, px(14), 0);
        view.setBackground(pressable(back));
        view.setClickable(true);
        return view;
    }

    void show(String text, String task, boolean guide, boolean asking, String mood) {
        if (!text.contentEquals(says.getText())) {
            says.setText(text);
            says.setAlpha(0);
            says.animate().alpha(1).setDuration(220).start();
        }
        under.setText(task);
        under.setVisibility(task.isEmpty() ? GONE : VISIBLE);
        next.setVisibility(guide ? VISIBLE : GONE);
        stop.setVisibility(asking ? GONE : VISIBLE);
        boolean over = mood.equals("done") || mood.equals("fail");
        stop.setText(over ? "OK" : "Stop");
        stop.setBackground(pressable(over ? 0xFF303136 : 0xFFFF453A));
        answers.setVisibility(asking ? VISIBLE : GONE);
        ((GradientDrawable) getBackground()).setStroke(Math.max(1, px(asking ? 1.5f : 1)), asking ? 0xFFFF9F0A : mood.equals("done") ? 0xFF34D36A : 0x8C2FD4B6);
        if (sway != null) sway.cancel();
        mark.setRotation(0);
        if (over) return;
        float far = mood.equals("type") ? 15 : mood.equals("ask") ? 12 : 6;
        sway = ObjectAnimator.ofFloat(mark, View.ROTATION, -far, far);
        sway.setDuration(mood.equals("type") ? 160 : mood.equals("ask") ? 300 : 900);
        sway.setRepeatCount(ValueAnimator.INFINITE);
        sway.setRepeatMode(ValueAnimator.REVERSE);
        sway.start();
    }

    /** Slides in from the edge it sits on. */
    void arrive(boolean fromTop) {
        setAlpha(0);
        setTranslationY(px(fromTop ? -14 : 14));
        animate().alpha(1).translationY(0).setDuration(260).setInterpolator(new PathInterpolator(.32f, .72f, 0, 1)).start();
    }

    @Override
    protected void onDetachedFromWindow() {
        if (sway != null) sway.cancel();
        super.onDetachedFromWindow();
    }
}
