package ai.kris;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** Kris's own screen, in the colours of the desktop app. */
public class MainActivity extends Activity {
    private static final int PANEL = 0xFF1D1E21, CARD = 0xFF292A2E, FIELD = 0xFF303136, INK = 0xFFF5F5F7, INK2 = 0xFFA9A9B0, TEAL = 0xFF32D4B6, ON_TEAL = 0xFF03211C;
    private final Voice voice = new Voice();
    private boolean listening, wasOn;
    private EditText task;
    private LinearLayout page;
    private FeatherView hero;

    private static final String[][] DISCLOSURE = {
            {"What I read", "The text and labels on your screen, only while a task you started is running. Password boxes are hidden, and banking, payment and password apps are never read."},
            {"Where it goes", "To Sarvam AI, with your own API key, to work out the next step. Your voice goes there too when you use the microphone."},
            {"What I do", "In Do it, I tap, type, scroll and open apps for the task you gave. In Show me, I only point and you do the tapping."},
            {"What I ask first", "Before I send, post, buy, call, share, delete or install anything, or change a phone setting. I never type passwords or OTPs. Stop is always on the screen."}};
    private static final String[] TRY = {"Open the camera and take a photo", "Start a 5 minute timer", "कैलकुलेटर खोलो और 18 गुना 24 निकालो"};

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(PANEL);
        getWindow().setNavigationBarColor(PANEL);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(20), dp(18), dp(20), dp(28));
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(PANEL);
        scroll.setFillViewport(true);
        scroll.addView(page, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        if (Build.VERSION.SDK_INT >= 30) {                      // Android 15 draws behind the bars
            scroll.setOnApplyWindowInsetsListener((v, in) -> {
                android.graphics.Insets bars = in.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
                v.setPadding(0, bars.top, 0, bars.bottom);
                return android.view.WindowInsets.CONSUMED;
            });
            getWindow().setDecorFitsSystemWindows(false);
        }
        setContentView(scroll);
        draw();
    }

    // ----- building blocks -----
    private int dp(float n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable round(int colour, float radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(colour);
        shape.setCornerRadius(dp(radius));
        return shape;
    }

    private TextView text(ViewGroup into, String words, float size, int colour, boolean strong, int above) {
        TextView view = new TextView(this);
        view.setText(words);
        view.setTextSize(size);
        view.setTextColor(colour);
        view.setTypeface(strong ? Island.STRONG : Island.FONT);
        view.setLineSpacing(0, 1.12f);
        add(into, view, ViewGroup.LayoutParams.WRAP_CONTENT, above);
        return view;
    }

    private void add(ViewGroup into, View view, int height, int above) {
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, height);
        place.topMargin = dp(above);
        into.addView(view, place);
    }

    private TextView button(ViewGroup into, String words, int back, int ink, int above, Runnable go) {
        TextView view = new TextView(this);
        view.setText(words);
        view.setTextSize(16);
        view.setTextColor(ink);
        view.setTypeface(Island.STRONG);
        view.setGravity(Gravity.CENTER);
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33FFFFFF), round(back, 14), null));
        view.setOnClickListener(v -> go.run());
        add(into, view, dp(52), above);
        return view;
    }

    private EditText field(String hint, int type) {
        EditText view = new EditText(this);
        view.setHint(hint);
        view.setHintTextColor(0xFF7C7C84);
        view.setTextColor(INK);
        view.setTextSize(17);
        view.setTypeface(Island.FONT);
        view.setInputType(type);
        view.setBackground(round(FIELD, 14));
        view.setPadding(dp(16), dp(14), dp(16), dp(14));
        add(page, view, ViewGroup.LayoutParams.WRAP_CONTENT, 16);
        return view;
    }

    private LinearLayout card(int above) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(round(CARD, 16));
        box.setPadding(dp(16), dp(14), dp(16), dp(16));
        add(page, box, ViewGroup.LayoutParams.WRAP_CONTENT, above);
        return box;
    }

    // ----- the screens -----
    private void draw() {
        String typed = task == null ? "" : task.getText().toString();
        page.removeAllViews();
        task = null;
        wasOn = KrisService.live != null;
        hero = new FeatherView(this);
        add(page, hero, dp(190), 0);
        if (!Keys.prefs(this).getBoolean("agreed2", false)) {       // asked again when Kris learned to act
            text(page, "Before you start", 26, INK, true, 0);
            for (String[] part : DISCLOSURE) {
                text(page, part[0], 16, TEAL, true, 16);
                text(page, part[1], 15, INK2, false, 3);
            }
            button(page, "I agree", TEAL, ON_TEAL, 24, () -> {
                Keys.prefs(this).edit().putBoolean("agreed2", true).apply();
                draw();
            });
            button(page, "No thanks", FIELD, INK, 10, this::finish);
            return;
        }
        if (Keys.load(this).isEmpty()) {
            text(page, "Your Sarvam key", 26, INK, true, 0);
            text(page, "It is stored encrypted on this phone and goes only to Sarvam.", 15, INK2, false, 4);
            EditText key = field("Paste your API key", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
            button(page, "Save", TEAL, ON_TEAL, 12, () -> {
                try {
                    Keys.save(this, key.getText().toString().trim());
                } catch (Exception e) {
                    say("Could not save the key.");
                }
                draw();
            });
            return;
        }
        text(page, "What should I do?", 26, INK, true, 0).setGravity(Gravity.CENTER);
        text(page, "Say it in your own language.", 15, INK2, false, 2).setGravity(Gravity.CENTER);
        if (!wasOn) {
            LinearLayout box = card(18);
            text(box, "One more step", 16, INK, true, 0);
            text(box, "Turn on Kris in Accessibility settings, then come back here.", 15, INK2, false, 3);
            button(box, "Open Accessibility settings", TEAL, ON_TEAL, 12, () -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
        }
        task = field("Tell me the task", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        task.setText(typed);
        TextView mic = button(page, "Speak", FIELD, INK, 10, () -> {});
        mic.setOnClickListener(v -> microphone(mic));
        button(page, "Do it", TEAL, ON_TEAL, 10, () -> begin(true));
        button(page, "Show me how", FIELD, INK, 10, () -> begin(false));
        text(page, "Try", 13, INK2, true, 22);
        for (String idea : TRY) {
            TextView chip = button(page, idea, CARD, INK, 8, () -> task.setText(idea));
            chip.setTextSize(15);
            chip.setTypeface(Island.FONT);
            chip.setGravity(Gravity.CENTER_VERTICAL);
            chip.setPadding(dp(16), 0, dp(16), 0);
        }
        CheckBox speak = new CheckBox(this);
        speak.setText("Talk to me");
        speak.setTextColor(INK);
        speak.setTextSize(15);
        speak.setButtonTintList(ColorStateList.valueOf(TEAL));
        speak.setChecked(Keys.prefs(this).getBoolean("speak", true));
        speak.setOnCheckedChangeListener((v, on) -> Keys.prefs(this).edit().putBoolean("speak", on).apply());
        add(page, speak, ViewGroup.LayoutParams.WRAP_CONTENT, 18);
        TextView remove = button(page, "Remove my key", PANEL, INK2, 4, () -> {
            Keys.prefs(this).edit().remove("key").remove("iv").apply();
            draw();
        });
        remove.setTextSize(14);
    }

    private void say(String words) {
        Toast.makeText(this, words, Toast.LENGTH_LONG).show();
    }

    private void microphone(TextView mic) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        if (!listening) {
            Voice.hush();
            voice.start();
            listening = true;
            hero.voice = voice;
            hero.feel("listen");
            mic.setText("Listening. Tap when done");
            mic.setTextColor(TEAL);
            return;
        }
        listening = false;
        hero.voice = null;
        hero.feel("read");
        mic.setText("Writing it down…");
        mic.setEnabled(false);
        final String key = Keys.load(this);
        new Thread(() -> {
            String heard = "", wrong = "I did not catch that.";
            try {
                heard = new Sarvam(key).transcribe(voice.stop());
            } catch (Exception e) {
                wrong = "Could not turn that into text.";
            }
            final String words = heard, why = wrong;
            runOnUiThread(() -> {
                mic.setText("Speak");
                mic.setTextColor(INK);
                mic.setEnabled(true);
                hero.feel("think");
                if (words.isEmpty()) say(why);
                else if (task != null) task.setText(words);
            });
        }).start();
    }

    private void begin(boolean doIt) {
        String wanted = task.getText().toString().trim();
        if (wanted.isEmpty()) {
            say("Tell me the task first.");
            return;
        }
        if (KrisService.live == null) {
            say("Turn on Kris in Accessibility settings first.");
            return;
        }
        KrisService.live.start(wanted, doIt);
        moveTaskToBack(true);                  // back to whatever you were doing
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (page != null && wasOn != (KrisService.live != null)) draw();       // coming back from the settings screen
    }

    @Override
    protected void onPause() {
        if (listening) {
            listening = false;
            try {
                voice.stop();                  // never keep listening out of sight
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
            draw();
        }
        super.onPause();
    }
}
