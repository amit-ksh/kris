package ai.kris;

import android.annotation.SuppressLint;
import android.content.Context;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaPlayer;
import android.media.MediaRecorder;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Records what you say (for Sarvam speech to text) and plays what Kris says. */
final class Voice {
    private static final int RATE = 16000, LIMIT = RATE * 2 * 20;
    private volatile boolean recording;
    volatile float level;                      // how loud you are, 0 to 1
    private Thread thread;
    private final ByteArrayOutputStream sound = new ByteArrayOutputStream();
    private static MediaPlayer player;

    @SuppressLint("MissingPermission")        // the activity asks before calling this
    void start() {
        int size = Math.max(AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), 4096);
        final AudioRecord mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, size);
        sound.reset();
        recording = true;
        mic.startRecording();
        thread = new Thread(() -> {
            byte[] part = new byte[size];
            while (recording && sound.size() < LIMIT) {
                int n = mic.read(part, 0, part.length);
                if (n <= 0) continue;
                sound.write(part, 0, n);
                double sum = 0;
                for (int i = 0; i + 1 < n; i += 2) {
                    int s = (short) ((part[i] & 0xff) | (part[i + 1] << 8));
                    sum += s * s;
                }
                level = (float) Math.min(1, Math.sqrt(sum / (n / 2.0)) / 2500);
            }
            level = 0;
            mic.stop();
            mic.release();
        });
        thread.start();
    }

    /** Stops and returns a WAV file. */
    byte[] stop() throws InterruptedException {
        recording = false;
        if (thread != null) thread.join(2000);
        byte[] samples = sound.toByteArray();
        ByteBuffer wav = ByteBuffer.allocate(44 + samples.length).order(ByteOrder.LITTLE_ENDIAN);
        wav.put("RIFF".getBytes()).putInt(36 + samples.length).put("WAVEfmt ".getBytes()).putInt(16).putShort((short) 1).putShort((short) 1)
                .putInt(RATE).putInt(RATE * 2).putShort((short) 2).putShort((short) 16).put("data".getBytes()).putInt(samples.length).put(samples);
        return wav.array();
    }

    static void play(Context c, byte[] wav) throws Exception {
        File file = new File(c.getCacheDir(), "say.wav");
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(wav);
        }
        hush();
        player = new MediaPlayer();
        player.setDataSource(file.getPath());
        player.prepare();
        player.start();
    }

    static synchronized void hush() {
        if (player != null) {
            player.release();
            player = null;
        }
    }
}
