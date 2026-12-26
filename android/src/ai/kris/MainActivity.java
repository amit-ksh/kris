package ai.kris;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private final Voice voice = new Voice();
    private boolean listening;
    private EditText task;
    private LinearLayout page;

    private static final String DISCLOSURE = "Before you start\n\n"
            + "Kris uses Android's Accessibility service to read the screen of the app you are in while you have asked it for help.\n\n"
            + "• What is read: the text and labels on that screen. Password boxes are hidden, and banking and payment apps are not read at all.\n"
            + "• Where it goes: to Sarvam AI, with your own API key, to work out the next step. Your voice goes to Sarvam when you use the microphone.\n"
            + "• What Kris does not do: it never taps, types or swipes for you. It only points.\n"
            + "• Nothing is read unless you have started a task.";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        page.setPadding(pad, pad * 2, pad, pad);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(page, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(scroll);
        draw();
    }

    private TextView text(String words, float size) {
        TextView view = new TextView(this);
        view.setText(words);
        view.setTextSize(size);
        view.setPadding(0, 12, 0, 12);
        page.addView(view);
        return view;
    }

    private Button button(String words, Runnable go) {
        Button view = new Button(this);
        view.setText(words);
        view.setOnClickListener(v -> go.run());
        page.addView(view);
        return view;
    }

    private EditText field(String hint, int type) {
        EditText view = new EditText(this);
        view.setHint(hint);
        view.setInputType(type);
        page.addView(view);
        return view;
    }

    private void draw() {
        page.removeAllViews();
        text("Kris", 28);
        if (!Keys.prefs(this).getBoolean("agreed", false)) {
            text(DISCLOSURE, 16);
            button("I agree", () -> {
                Keys.prefs(this).edit().putBoolean("agreed", true).apply();
                draw();
            });
            button("No thanks", this::finish);
            return;
        }
        if (Keys.load(this).isEmpty()) {
            text("Paste your Sarvam API key. It is stored encrypted on this phone.", 16);
            EditText key = field("Sarvam API key", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
            button("Save", () -> {
                try {
                    Keys.save(this, key.getText().toString().trim());
                } catch (Exception e) {
                    say("Could not save the key.");
                }
                draw();
            });
            return;
        }
        if (KrisService.live == null) {
            text("Turn on Kris in Accessibility settings, then come back here.", 16);
            button("Open Accessibility settings", () -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        }
        text("What do you want to learn to do? Kris will point, and you tap.", 16);
        task = field("e.g. send a photo on WhatsApp", InputType.TYPE_CLASS_TEXT);
        Button mic = button("Speak", () -> {});
        mic.setOnClickListener(v -> microphone(mic));
        button("Show me", this::begin);
        CheckBox speak = new CheckBox(this);
        speak.setText("Say each step aloud");
        speak.setChecked(Keys.prefs(this).getBoolean("speak", true));
        speak.setOnCheckedChangeListener((v, on) -> Keys.prefs(this).edit().putBoolean("speak", on).apply());
        page.addView(speak);
        button("Remove my key", () -> {
            Keys.prefs(this).edit().remove("key").remove("iv").apply();
            draw();
        });
    }

    private void say(String words) {
        Toast.makeText(this, words, Toast.LENGTH_LONG).show();
    }

    private void microphone(Button mic) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        if (!listening) {
            Voice.hush();
            voice.start();
            listening = true;
            mic.setText("Listening. Tap when done");
            return;
        }
        listening = false;
        mic.setText("Speak");
        final String key = Keys.load(this);
        new Thread(() -> {
            try {
                String heard = new Sarvam(key).transcribe(voice.stop());
                runOnUiThread(() -> {
                    if (heard.isEmpty()) say("I did not catch that.");
                    else task.setText(heard);
                });
            } catch (Exception e) {
                runOnUiThread(() -> say("Could not turn that into text."));
            }
        }).start();
    }

    private void begin() {
        String wanted = task.getText().toString().trim();
        if (wanted.isEmpty()) return;
        if (KrisService.live == null) {
            say("Turn on Kris in Accessibility settings first.");
            return;
        }
        KrisService.live.start(wanted);
        moveTaskToBack(true);                  // back to whatever you were doing
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (page != null && task == null) draw();       // coming back from the settings screen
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
            task = null;
        }
        super.onPause();
    }
}
