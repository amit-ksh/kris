package ai.kris;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.ContentObserver;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

/** Reads the screen while a task runs. Show me: points at the next step. Do it: acts, after Core.check allows it. */
public class KrisService extends AccessibilityService {
    private static final int STEPS = 25, ELEMENTS = 150;
    static KrisService live;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService work = Executors.newSingleThreadExecutor(), voice = Executors.newSingleThreadExecutor();
    private final Set<String> mine = new HashSet<>();      // what Kris itself typed in this task
    private final Runnable look = this::look, unanswered = () -> end("You did not answer, so I stopped.", "fail");

    private String task;
    private Core.Talk talk;                // the steps so far, as the model sees them
    private int steps;
    private boolean doing;                 // Do it, not Show me
    private int turn;                      // a reply for an older screen is dropped
    private boolean showing;               // Show me: a step is on screen, waiting for you
    private int waits, errors, early;
    private volatile boolean photo;        // a photo was saved since the last step
    private boolean tapped;                // Show me: you did tap something
    private volatile int saying;           // which words are being spoken
    private boolean unproven, doubted;     // the last step changed nothing; and that has been pointed out
    private ContentObserver photos;

    private List<Core.Element> elements = new ArrayList<>();
    private List<AccessibilityNodeInfo> nodes = new ArrayList<>();
    private AccessibilityNodeInfo list;    // the biggest thing that scrolls
    private String app = "", pkg = "", seen = "", scanned = "", last = "";
    private int repeats;
    private Core.Step current;             // the one being carried out
    private Core.Element box;              // the textbox last typed in
    private AccessibilityNodeInfo boxNode;

    private Stage stage;
    private Island island;
    private boolean onTop;

    @Override
    protected void onServiceConnected() {
        live = this;
        photos = new ContentObserver(main) {        // that a photo was saved, not which one or what is in it
            @Override
            public void onChange(boolean self) {
                photo = true;
            }
        };
        getContentResolver().registerContentObserver(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, true, photos);
    }

    @Override
    public boolean onUnbind(Intent intent) {
        stop();
        live = null;
        if (photos != null) getContentResolver().unregisterContentObserver(photos);
        photos = null;
        return super.onUnbind(intent);
    }

    @Override
    public void onInterrupt() {
        Voice.hush();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        if (task == null || doing || !showing || event.getPackageName() == null) return;
        String from = event.getPackageName().toString();
        String keyboard = Settings.Secure.getString(getContentResolver(), Settings.Secure.DEFAULT_INPUT_METHOD);
        if (from.equals(getPackageName()) || (keyboard != null && keyboard.startsWith(from + "/"))) return;
        if (event.getEventType() == AccessibilityEvent.TYPE_VIEW_CLICKED && steps > 0 && !tapped) {
            CharSequence what = event.getContentDescription() != null ? event.getContentDescription() : TextUtils.join(" ", event.getText());
            talk.more(what.length() == 0 ? "They tapped something." : "They tapped “" + Core.plain(what.toString()) + "”, and it worked.");
            tapped = true;
        }
        next(1200);                        // you tapped or the screen changed: look again once it settles
    }

    // ----- a task -----
    void start(String wanted, boolean doIt) {
        stop();
        task = wanted;
        doing = doIt;
        talk = new Core.Talk(wanted, doIt);
        steps = 0;
        photo = tapped = unproven = doubted = false;
        mine.clear();
        app = pkg = seen = scanned = last = "";
        waits = errors = repeats = early = 0;
        box = null;
        boxNode = null;
        if (Core.payment(wanted)) {
            end("I do not open banking, payment or password apps.", "fail");
            return;
        }
        show(doing ? "On it…" : "Open the app you need help with…", null, "think");
        next(doing ? 900 : 2500);
    }

    void stop() {
        task = null;
        showing = false;
        turn++;
        saying++;
        main.removeCallbacksAndMessages(null);
        Voice.hush();
        remove(stage);
        remove(island);
        stage = null;
        island = null;
        elements = new ArrayList<>();
        nodes = new ArrayList<>();
        list = null;
    }

    private void next(long wait) {
        turn++;
        main.removeCallbacks(look);
        main.postDelayed(look, wait);
    }

    /** The last words of a task, on screen and aloud. */
    private void end(String text, String mood) {
        main.removeCallbacks(unanswered);
        task = null;
        showing = false;
        turn++;
        show(text, null, mood);
        speak(text);
        if (stage != null) {
            stage.unlock();
            stage.leave(2.2);
        }
        main.postDelayed(this::stop, 9000);
    }

    private void look() {
        if (task == null) return;
        if (Build.VERSION.SDK_INT >= 33) clearCache();       // Android keeps a copy that can be a page behind
        AccessibilityNodeInfo root = getRootInActiveWindow();
        String at = root == null || root.getPackageName() == null ? "" : root.getPackageName().toString();
        boolean nowhere = at.isEmpty() || at.equals(getPackageName());
        if (nowhere && !doing) {
            showing = true;
            show("Open the app you need help with…", null, "wait");
            return;
        }
        pkg = nowhere ? "" : at;
        boolean home = nowhere || at.equals(launcher());
        app = home ? "Home screen" : label(at);
        if (!home && Core.offLimits(app, pkg)) {
            end("I do not read banking, payment or password apps.", "fail");
            return;
        }
        final List<Core.Element> before = elements;
        final String from = scanned;
        elements = new ArrayList<>();
        nodes = new ArrayList<>();
        list = null;
        if (!home || !doing) walk(root, 0, "");             // from the home screen, open_app is enough, so nothing on it is sent
        if (doing && !home && elements.size() < 2 && waits < 5) {      // still opening
            waits++;
            elements = before;
            next(700);
            return;
        }
        waits = 0;
        for (Core.Element e : elements) {
            if (pagesAddress(e) && Core.offLimits(e.value + " " + e.name, "")) {
                end("I do not read banking or payment pages.", "fail");
                return;
            }
        }
        String now = Core.screen(app, elements);
        if (steps > 0) {
            unproven = doing && !photo && now.equals(seen);
            if (photo) talk.more("A new photo was saved on the phone.");
            else if (unproven) talk.more("The screen did not change.");
            else if (pkg.equals(from)) talk.more(Core.changes(before, elements));
        }
        photo = false;
        seen = now;
        final String body = talk.body(now);
        // once something was tapped or typed and the screen shows it, ask apart from the next step whether that was all
        final boolean ask = doing && steps > 0 && !unproven && current != null && (current.kind.equals("tap") || current.kind.equals("type_text") || current.kind.equals("press_enter"));
        final String check = ask || !doing && steps > 0 ? talk.check(now) : null, closing = ask ? talk.body(now, true) : null, onward = doing ? null : talk.onward(now);
        final List<Core.Element> shown = elements;
        final int turnNow = turn;
        showing = false;
        if (stage != null) stage.unlock();
        if (!home && !pkg.equals(scanned)) {                // the beam runs once for each app
            scanned = pkg;
            stage().read(new RectF(0, dp(28), width(), height() - dp(20)), elements);
            stage.feel("read");
        } else if (doing) stage().feel("think");
        show(steps == 0 ? "Thinking…" : doing ? "Looking…" : "Checking the screen…", null, "think");
        final String key = Keys.load(this);
        work.execute(() -> {
            try {
                FutureTask<Boolean> over = new FutureTask<>(() -> Core.finished(new Sarvam(key).chat(check)));
                if (ask) new Thread(over).start();
                Core.Step next = Core.step(new Sarvam(key).chat(body), shown);
                if (ask && !next.kind.equals("finish") && !next.oneKey() && yes(over)) {
                    Core.Step last = Core.step(new Sarvam(key).chat(closing), shown);
                    if (last.kind.equals("finish")) next = last;
                }
                // it may not call it finished before the screen shows it; after three times the person can judge
                if (!doing && check != null && next.kind.equals("finish") && !next.plain() && early < 3 && !Core.finished(new Sarvam(key).chat(check))) {
                    early++;
                    next = Core.step(new Sarvam(key).chat(onward), shown);
                }
                final Core.Step step = next;
                main.post(() -> {
                    if (turnNow != turn || task == null) return;
                    errors = 0;
                    if (doing) decide(step);
                    else present(step);
                });
            } catch (Exception e) {
                String why = e.getMessage() == null ? "Could not reach Sarvam." : e.getMessage();
                main.post(() -> {
                    if (turnNow != turn || task == null) return;
                    if (++errors < 3) next(2500L * errors);
                    else if (doing) end(why, "fail");
                    else {
                        showing = true;
                        show(why + " Press Next to try again.", null, "wait");
                    }
                });
            }
        });
    }

    /** No answer is a no: then Kris just takes the next step. */
    private static boolean yes(Future<Boolean> answer) {
        try {
            return answer.get(8, TimeUnit.SECONDS);
        } catch (Exception e) {
            return false;
        }
    }

    // ----- Show me -----
    private void present(Core.Step step) {
        if (step.kind.equals("finish") && !step.plain()) {
            end(step.text, "done");
            return;
        }
        if (steps >= STEPS) {
            end("That was a lot of steps, so I stopped here.", "fail");
            return;
        }
        steps++;
        if (step.target != null && step.target.role.equals("text")) {
            talk.add(step, "“" + Core.plain(step.target.name) + "” is only a label and cannot be tapped, so it was not shown. Choose another.");
            next(100);
            return;
        }
        if (step.target != null && !fresh(step.target)) {
            talk.add(step, "The screen changed before it was shown. Look again.");
            next(400);
            return;
        }
        tapped = false;
        talk.add(step, "Shown to them.");
        show(step.text, step.target, "point");
        if (step.target != null) {
            stage().lock(step.target.box, true);
            stage.glide(centre(step.target)[0], centre(step.target)[1], null);
            stage.feel("point");
        } else stage().feel("wait");
        speak(step.text);
        showing = true;
    }

    /** Android may hand out an old position, such as the last page's Start button. Reads it again; false if it is gone. */
    private boolean fresh(Core.Element e) {
        AccessibilityNodeInfo node = nodes.get(e.id - 1);
        if (!node.refresh() || !node.isVisibleToUser()) return false;
        Rect area = new Rect();
        node.getBoundsInScreen(area);
        System.arraycopy(new int[]{area.left, area.top, area.right, area.bottom}, 0, e.box, 0, 4);
        return true;
    }

    // ----- Do it -----
    private void decide(Core.Step step) {
        if (step.kind.equals("finish") && unproven && !doubted) {       // it may not claim what the screen does not show
            doubted = true;
            steps++;
            talk.add(step, "Not finished yet: your last step changed nothing on the screen, so it did not work. Do the right step, or finish and say plainly that it did not work.");
            next(100);
            return;
        }
        if (step.kind.equals("finish")) {
            end(step.text, "done");
            return;
        }
        if (steps >= STEPS) {
            end("That was a lot of steps, so I stopped here.", "fail");
            return;
        }
        String same = step.kind + "|" + step.text + "|" + (step.target == null ? "" : step.target.name) + "|" + seen;
        repeats = same.equals(last) ? repeats + 1 : 0;
        last = same;
        if (repeats >= 3) {
            end("I am stuck on this screen, so I stopped.", "fail");
            return;
        }
        current = step;
        if (step.kind.equals("tap") && step.target.role.equals("text") && repeats == 0) {
            did("“" + Core.plain(step.target.name) + "” is only a label, so it was not tapped. Choose a button or switch.", 100);
            return;
        }
        if (step.kind.equals("lost")) {
            did("There is no “" + Core.plain(step.text) + "” on this screen, so nothing was done.", 300);
            return;
        }
        if (step.kind.equals("press_enter") && !Core.searches(box)) {
            did("Enter is only for search boxes, so it was not pressed. Tap the button that sends or saves.", 100);
            return;
        }
        Core.Verdict verdict = Core.check(step, app, pkg, task + " " + seen, mine, box);
        if (verdict.kind.equals(Core.REFUSE)) {
            end(verdict.why, "fail");
            return;
        }
        if (verdict.kind.equals(Core.ALLOW)) {
            act(step);
            return;
        }
        final int mineNow = turn;
        show(verdict.why, step.target, "ask");
        if (step.target != null) {
            fresh(step.target);
            stage().lock(step.target.box, true);
            stage.glide(centre(step.target)[0], centre(step.target)[1], null);
        }
        stage().feel("ask");
        island.yes.setOnClickListener(v -> {
            main.removeCallbacks(unanswered);
            if (mineNow == turn && task != null) act(step);
        });
        island.no.setOnClickListener(v -> {
            if (mineNow == turn && task != null) end("Okay, I left it.", "fail");
        });
        main.postDelayed(unanswered, 60000);
    }

    /** Carries out one allowed step. */
    private void act(Core.Step step) {
        final int turnNow = turn;
        Stage s = stage();
        switch (step.kind) {
            case "open_app": {
                Map<String, String> apps = apps();
                String name = Core.pickApp(step.text, apps.keySet());
                if (name == null) {
                    did("No app called “" + step.text + "” is on this phone.", 200);
                    return;
                }
                if (Core.offLimits(name, apps.get(name))) {
                    end("I do not open banking, payment or password apps.", "fail");
                    return;
                }
                show("Opening " + name, null, "open");
                s.glide(width() / 2f, height() * 0.42f, () -> {
                    if (turnNow != turn || task == null) return;
                    s.feel("open");
                    main.postDelayed(() -> {
                        if (turnNow != turn || task == null) return;
                        Intent open = getPackageManager().getLaunchIntentForPackage(apps.get(name));
                        if (open != null) startActivity(open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                        did("Opened " + name + ".", 2200);
                    }, 450);
                });
                return;
            }
            case "go": {
                boolean home = step.text.equals("home"), quick = step.text.equals("quick_settings");
                show(home ? "Going to the home screen" : quick ? "Opening quick settings" : "Going back", null, "keys");
                s.feel("keys");
                main.postDelayed(() -> {
                    if (turnNow != turn || task == null) return;
                    performGlobalAction(home ? GLOBAL_ACTION_HOME : quick ? GLOBAL_ACTION_QUICK_SETTINGS : GLOBAL_ACTION_BACK);
                    did(home ? "Went to the home screen." : quick ? "Opened quick settings." : "Went back.", 1300);
                }, 350);
                return;
            }
            case "scroll": {
                boolean up = step.text.equals("up");
                if (list == null) {
                    did("Nothing on this screen scrolls.", 200);
                    return;
                }
                show(up ? "Scrolling up" : "Scrolling down", null, "scroll");
                Rect area = new Rect();
                list.getBoundsInScreen(area);
                s.glide(area.exactCenterX(), area.exactCenterY(), () -> {
                    if (turnNow != turn || task == null) return;
                    s.feel("scroll");
                    boolean ok = list.performAction(up ? AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD : AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);
                    did(ok ? "Scrolled " + step.text + "." : "It is already at the " + (up ? "top." : "end."), 1100);
                });
                return;
            }
            case "press_enter": {
                show("Pressing Enter", null, "keys");
                s.feel("keys");
                boolean ok = Build.VERSION.SDK_INT >= 30 && boxNode != null && boxNode.refresh()
                        && boxNode.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
                did(ok ? "Pressed Enter." : "Enter did not work here. Look for a button instead.", 2600);
                return;
            }
            default:
        }
        AccessibilityNodeInfo node = nodes.get(step.target.id - 1);
        if (!fresh(step.target)) {               // it changed while you were deciding
            did("“" + Core.plain(step.target.name) + "” is no longer on the screen.", 300);
            return;
        }
        boolean typing = step.kind.equals("type_text");
        show((typing ? "Typing in " : "Tapping ") + brief(step.target.name.isEmpty() ? (typing ? "the box" : "it") : step.target.name), step.target, typing ? "type" : "tap");
        s.lock(step.target.box, false);
        float[] centre = centre(step.target);
        s.glide(typing ? step.target.box[0] + Math.min(dp(40), (step.target.box[2] - step.target.box[0]) / 2f) : centre[0], centre[1], () -> {
            if (turnNow != turn || task == null) return;
            if (typing) {
                s.feel("type");
                main.postDelayed(() -> {
                    if (turnNow == turn && task != null) type(step, node);
                }, 700);
            } else {
                s.click();
                main.postDelayed(() -> {
                    if (turnNow == turn && task != null) tap(step, node, centre);
                }, 130);
            }
        });
    }

    private void tap(Core.Step step, AccessibilityNodeInfo node, float[] centre) {
        AccessibilityNodeInfo press = node;
        while (press != null && !press.isClickable()) press = press.getParent();
        // the second time round, the app ignored the polite way, so use a real touch
        if (repeats > 0 || press == null || !press.performAction(AccessibilityNodeInfo.ACTION_CLICK)) touch(centre[0], centre[1]);
        did("Tapped “" + Core.plain(step.target.name) + "”.", 1400);
    }

    private void touch(float x, float y) {
        Path spot = new Path();
        spot.moveTo(x, y);
        dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(spot, 0, 60)).build(), null, null);
    }

    private void type(Core.Step step, AccessibilityNodeInfo node) {
        node.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
        Bundle words = new Bundle();
        words.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, step.text);
        boolean ok = node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, words);
        if (ok) {
            mine.add(step.text);
            box = step.target;
            boxNode = node;
        }
        did(ok ? "Typed “" + Core.plain(step.text) + "” in “" + Core.plain(step.target.name) + "”. It is not sent." : "That box did not accept text. Tap it first.", Core.searches(step.target) ? 2600 : 1300);     // results take a moment
    }

    private void did(String what, long wait) {
        steps++;
        talk.add(current, what);
        next(wait);
    }

    // ----- reading -----
    private Map<String, String> apps() {
        Map<String, String> found = new LinkedHashMap<>();
        PackageManager pm = getPackageManager();
        for (ResolveInfo one : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
            if (!one.activityInfo.packageName.equals(getPackageName())) found.putIfAbsent(one.loadLabel(pm).toString(), one.activityInfo.packageName);
        }
        return found;
    }

    private String launcher() {
        ResolveInfo home = getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY);
        return home == null ? "" : home.activityInfo.packageName;
    }

    private String label(String name) {
        try {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(name, 0)).toString();
        } catch (PackageManager.NameNotFoundException e) {
            return name;
        }
    }

    private boolean pagesAddress(Core.Element e) {
        String id = nodes.get(e.id - 1).getViewIdResourceName();
        return id != null && id.matches(".*(url_bar|location_bar|address|toolbar_text|mozac_browser_toolbar_url).*");
    }

    private static String textOf(AccessibilityNodeInfo node) {
        // the words on a switch are often only "On" or "Off"; what it is for is in its description
        if (node.isCheckable() && node.getContentDescription() != null && node.getContentDescription().length() > 0) return node.getContentDescription().toString();
        if (node.getText() != null && node.getText().length() > 0) return node.getText().toString();
        if (node.getContentDescription() != null) return node.getContentDescription().toString();
        return "";
    }

    /** A tappable row is named by the words inside it. */
    private static void inside(AccessibilityNodeInfo node, StringBuilder words, int depth) {
        for (int i = 0; i < node.getChildCount() && words.length() < 110 && depth < 5; i++) {
            AccessibilityNodeInfo child = node.getChild(i);
            if (child == null || child.isClickable() || child.isEditable() || !child.isVisibleToUser()) continue;
            String own = textOf(child);
            if (own.isEmpty()) inside(child, words, depth + 1);
            else words.append(own).append(' ');
        }
    }

    private void walk(AccessibilityNodeInfo node, int depth, String covered) {
        if (node == null || depth > 45 || elements.size() >= ELEMENTS) return;
        if (Build.VERSION.SDK_INT < 33) node.refresh();
        if (node.isVisibleToUser()) {
            boolean editable = node.isEditable(), press = node.isClickable() || node.isCheckable() || editable;
            String name = textOf(node), value = "";
            if (editable) {
                value = node.isShowingHintText() || node.getText() == null ? "" : node.getText().toString();
                name = node.getHintText() != null ? node.getHintText().toString() : node.getContentDescription() != null ? node.getContentDescription().toString() : "";
            } else if (press && name.isEmpty()) {
                StringBuilder words = new StringBuilder();
                inside(node, words, 0);
                name = words.toString().trim();
            }
            if (press && name.isEmpty()) name = Core.fromId(node.getViewIdResourceName());
            Rect area = new Rect();
            node.getBoundsInScreen(area);
            boolean repeated = !press && covered.contains(name);     // already said by the row it is in
            if ((press || !name.isEmpty()) && !repeated && area.width() > 2 && area.height() > 2) {
                String role = editable ? "textbox" : node.isCheckable() ? "switch" : node.isClickable() ? "button" : "text";
                String state = !node.isEnabled() ? "disabled" : node.isCheckable() ? node.isChecked() ? "on" : "off" : node.isSelected() ? "selected" : "";
                elements.add(new Core.Element(elements.size() + 1, role, name, value, state, node.isPassword(),
                        new int[]{area.left, area.top, area.right, area.bottom}));
                nodes.add(node);
                if (press) covered = name;
            }
            if (node.isScrollable()) {
                Rect big = new Rect();
                if (list != null) list.getBoundsInScreen(big);
                if (area.width() * area.height() > big.width() * big.height()) list = node;
            }
        }
        for (int i = 0; i < node.getChildCount(); i++) walk(node.getChild(i), depth + 1, covered);
    }

    // ----- what you see and hear -----
    private void speak(String text) {
        if (!Keys.prefs(this).getBoolean("speak", true)) return;
        final String key = Keys.load(this);
        final int now = ++saying;                   // only newer words or Stop cancel these, not a change on the screen
        voice.execute(() -> {
            try {
                if (now != saying) return;
                byte[] wav = new Sarvam(key).speak(text, Core.voice(text));
                main.post(() -> {
                    try {
                        if (now == saying) Voice.play(this, wav);
                    } catch (Exception ignored) {
                        // the words are on screen either way
                    }
                });
            } catch (Exception ignored) {
                // the words are on screen either way
            }
        });
    }

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private Rect screen() {
        if (Build.VERSION.SDK_INT >= 30) return getSystemService(WindowManager.class).getMaximumWindowMetrics().getBounds();
        android.graphics.Point size = new android.graphics.Point();
        getSystemService(WindowManager.class).getDefaultDisplay().getRealSize(size);
        return new Rect(0, 0, size.x, size.y);
    }

    private int width() {
        return screen().width();
    }

    private int height() {
        return screen().height();
    }

    private static String brief(String name) {
        String flat = name.replace('\n', ' ').trim();
        return flat.length() > 34 ? flat.substring(0, 33) + "…" : flat;
    }

    private static float[] centre(Core.Element e) {
        return new float[]{(e.box[0] + e.box[2]) / 2f, (e.box[1] + e.box[3]) / 2f};
    }

    private void remove(View view) {
        if (view != null && view.isAttachedToWindow()) getSystemService(WindowManager.class).removeViewImmediate(view);
    }

    private WindowManager.LayoutParams place(int width, int height, int flags) {
        return new WindowManager.LayoutParams(width, height, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                flags | WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT);
    }

    private Stage stage() {
        if (stage == null) {
            stage = new Stage(this);
            WindowManager.LayoutParams p = place(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS | WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED);
            if (Build.VERSION.SDK_INT >= 28) p.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            getSystemService(WindowManager.class).addView(stage, p);
            stage.appear(width() / 2f, height() * 0.62f);
        }
        return stage;
    }

    private void show(String text, Core.Element target, String mood) {
        stage();
        boolean top = target != null && (target.box[1] + target.box[3]) / 2 > height() * 0.55, fresh = island == null;
        if (fresh) {
            island = new Island(this);
            island.next.setOnClickListener(v -> {
                if (task != null) next(100);
            });
            island.stop.setOnClickListener(v -> stop());
        }
        boolean over = mood.equals("done") || mood.equals("fail");
        island.show(text, over || task == null ? "" : task, !doing && !over, mood.equals("ask"), mood);
        if (over) stage.feel(mood);
        if (target == null && !fresh) top = onTop && !over;               // stay put until there is a reason to move
        if (!fresh && top == onTop) return;
        onTop = top;
        WindowManager.LayoutParams p = place(width() - dp(24), WindowManager.LayoutParams.WRAP_CONTENT, 0);
        p.gravity = (top ? Gravity.TOP : Gravity.BOTTOM) | Gravity.CENTER_HORIZONTAL;
        p.y = dp(top ? 44 : 40);
        if (fresh) getSystemService(WindowManager.class).addView(island, p);
        else getSystemService(WindowManager.class).updateViewLayout(island, p);
        island.arrive(top);
    }
}
