package ai.kris;

import android.accessibilityservice.AccessibilityService;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Reads the screen and draws over it. It performs no taps, typing or gestures of its own. */
public class KrisService extends AccessibilityService {
    private static final int STEPS = 25, ELEMENTS = 150;
    static KrisService live;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private final List<String> done = new ArrayList<>();
    private final Runnable look = this::look;
    private String task;
    private int turn;                      // a reply for an older screen is dropped
    private boolean showing;               // a step is on screen, waiting for you
    private View ring;
    private LinearLayout bar;
    private TextView says;

    @Override
    protected void onServiceConnected() {
        live = this;
    }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        stop();
        live = null;
        return super.onUnbind(intent);
    }

    @Override
    public void onInterrupt() {
        Voice.hush();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        if (task == null || !showing || event.getPackageName() == null) return;
        String from = event.getPackageName().toString();
        String keyboard = Settings.Secure.getString(getContentResolver(), Settings.Secure.DEFAULT_INPUT_METHOD);
        if (from.equals(getPackageName()) || (keyboard != null && keyboard.startsWith(from + "/"))) return;
        next(1200);                        // you tapped or the screen changed: look again once it settles
    }

    void start(String wanted) {
        stop();
        task = wanted;
        done.clear();
        show("Open the app you need help with…", null);
        next(2500);
    }

    void stop() {
        task = null;
        showing = false;
        turn++;
        main.removeCallbacks(look);
        Voice.hush();
        remove(ring);
        remove(bar);
        ring = null;
        bar = null;
    }

    private void next(long wait) {
        turn++;
        main.removeCallbacks(look);
        main.postDelayed(look, wait);
    }

    private void look() {
        if (task == null) return;
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null || root.getPackageName() == null || root.getPackageName().toString().equals(getPackageName())) {
            showing = true;
            show("Open the app you need help with…", null);
            return;
        }
        String pkg = root.getPackageName().toString(), app = label(pkg);
        if (Core.offLimits(app, pkg)) {
            show("Kris does not read banking or payment apps.", null);
            task = null;
            main.postDelayed(this::stop, 5000);
            return;
        }
        final List<Core.Element> elements = new ArrayList<>();
        walk(root, elements, 0);
        final String body = Core.request(task, done, Core.screen(app, elements));
        final int mine = turn;
        showing = false;
        remove(ring);
        ring = null;
        show("Looking…", null);
        final String key = Keys.load(this);
        work.execute(() -> {
            try {
                Core.Step step = Core.step(new Sarvam(key).chat(body), elements);
                main.post(() -> {
                    if (mine == turn && task != null) present(step);
                });
            } catch (Exception e) {
                String why = e.getMessage() == null ? "Could not reach Sarvam." : e.getMessage();
                main.post(() -> {
                    if (mine == turn && task != null) {
                        showing = true;
                        show(why + " Press Next to try again.", null);
                    }
                });
            }
        });
    }

    private void present(Core.Step step) {
        done.add(step.text);
        boolean over = step.kind.equals("finish") || done.size() >= STEPS;
        show(step.text, step.target);
        speak(step.text);
        showing = !over;
        if (over) {
            task = null;
            main.postDelayed(this::stop, 8000);
        }
    }

    private void speak(String text) {
        if (!Keys.prefs(this).getBoolean("speak", true)) return;
        final String key = Keys.load(this);
        final String language = text.matches("(?s).*[ऀ-ॿ].*") ? "hi-IN" : "en-IN";
        final int mine = turn;
        work.execute(() -> {
            try {
                byte[] wav = new Sarvam(key).speak(text, language);
                main.post(() -> {
                    try {
                        if (mine == turn) Voice.play(this, wav);
                    } catch (Exception ignored) {
                        // the words are on screen either way
                    }
                });
            } catch (Exception ignored) {
                // the words are on screen either way
            }
        });
    }

    private String label(String pkg) {
        try {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString();
        } catch (PackageManager.NameNotFoundException e) {
            return pkg;
        }
    }

    private static String textOf(AccessibilityNodeInfo node) {
        if (node.getText() != null && node.getText().length() > 0) return node.getText().toString();
        if (node.getContentDescription() != null) return node.getContentDescription().toString();
        return "";
    }

    private void walk(AccessibilityNodeInfo node, List<Core.Element> found, int depth) {
        if (node == null || depth > 40 || found.size() >= ELEMENTS) return;
        if (node.isVisibleToUser()) {
            boolean editable = node.isEditable(), press = node.isClickable() || node.isCheckable() || editable;
            String name = textOf(node);
            if (press && name.isEmpty() && !editable) {            // a tappable row is named by what is inside it
                StringBuilder inside = new StringBuilder();
                for (int i = 0; i < node.getChildCount() && inside.length() < 60; i++) {
                    AccessibilityNodeInfo child = node.getChild(i);
                    if (child != null) inside.append(textOf(child)).append(' ');
                }
                name = inside.toString().trim();
            }
            String value = "";
            if (editable) {
                value = node.isShowingHintText() || node.getText() == null ? "" : node.getText().toString();
                name = node.getHintText() != null ? node.getHintText().toString()
                        : node.getContentDescription() != null ? node.getContentDescription().toString() : "";
            }
            Rect box = new Rect();
            node.getBoundsInScreen(box);
            if ((press || !name.isEmpty()) && box.width() > 2 && box.height() > 2) {
                String role = editable ? "textbox" : node.isCheckable() ? "checkbox" : node.isClickable() ? "button" : "text";
                found.add(new Core.Element(found.size() + 1, role, name, value, node.isPassword(),
                        new int[]{box.left, box.top, box.right, box.bottom}));
            }
        }
        for (int i = 0; i < node.getChildCount(); i++) walk(node.getChild(i), found, depth + 1);
    }

    // ----- what you see -----
    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private WindowManager.LayoutParams place(int width, int height, int flags) {
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(width, height, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                flags | WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        return p;
    }

    private void remove(View view) {
        if (view != null && view.isAttachedToWindow()) getSystemService(WindowManager.class).removeViewImmediate(view);
    }

    private void show(String text, Core.Element target) {
        WindowManager windows = getSystemService(WindowManager.class);
        remove(ring);
        ring = null;
        if (target != null) {
            GradientDrawable outline = new GradientDrawable();
            outline.setStroke(dp(3), Color.parseColor("#2FD4B6"));
            outline.setCornerRadius(dp(10));
            outline.setColor(Color.argb(30, 47, 212, 182));
            ring = new View(this);
            ring.setBackground(outline);
            WindowManager.LayoutParams p = place(target.box[2] - target.box[0] + dp(8), target.box[3] - target.box[1] + dp(8),
                    WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS);
            p.x = target.box[0] - dp(4);
            p.y = target.box[1] - dp(4);
            windows.addView(ring, p);
        }
        if (bar == null) {
            bar = new LinearLayout(this);
            GradientDrawable pill = new GradientDrawable();
            pill.setColor(Color.parseColor("#0B0B0D"));
            pill.setStroke(dp(1), Color.parseColor("#2FD4B6"));
            pill.setCornerRadius(dp(18));
            bar.setBackground(pill);
            bar.setGravity(Gravity.CENTER_VERTICAL);
            bar.setPadding(dp(16), dp(6), dp(6), dp(6));
            says = new TextView(this);
            says.setTextColor(Color.WHITE);
            says.setTextSize(15);
            bar.addView(says, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
            Button forward = new Button(this);
            forward.setText("Next");
            forward.setOnClickListener(v -> {
                if (task != null) next(100);
            });
            bar.addView(forward);
            Button end = new Button(this);
            end.setText("Stop");
            end.setOnClickListener(v -> stop());
            bar.addView(end);
        }
        says.setText(text);
        int screen = getResources().getDisplayMetrics().heightPixels;
        WindowManager.LayoutParams p = place(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT, 0);
        // keep clear of the thing being pointed at
        p.y = target != null && target.box[1] > screen / 2 ? dp(40) : screen - dp(200);
        if (bar.isAttachedToWindow()) windows.updateViewLayout(bar, p);
        else windows.addView(bar, p);
    }
}
