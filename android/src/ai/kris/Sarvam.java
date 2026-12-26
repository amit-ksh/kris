package ai.kris;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.Map;

/** The three Sarvam calls the phone app makes. The key goes only to api.sarvam.ai. */
public final class Sarvam {
    private static final String BASE = "https://api.sarvam.ai";
    private final String key;

    public Sarvam(String key) { this.key = key; }

    private String post(String path, String type, byte[] body) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(BASE + path).openConnection();
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(20000);
        c.setReadTimeout(90000);
        c.setDoOutput(true);
        c.setRequestProperty("api-subscription-key", key);
        c.setRequestProperty("Content-Type", type);
        try (OutputStream out = c.getOutputStream()) {
            out.write(body);
        }
        int status = c.getResponseCode();
        if (status != 200) {
            throw new IOException(status == 401 || status == 403 ? "The API key was not accepted."
                    : status == 402 ? "Your Sarvam credits are used up." : status == 429 ? "Too many requests. Wait a little."
                    : "Sarvam returned error " + status + ".");
        }
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] part = new byte[8192];
            for (int n; (n = in.read(part)) > 0; ) all.write(part, 0, n);
            return all.toString("UTF-8");
        } finally {
            c.disconnect();
        }
    }

    public String chat(String body) throws IOException {
        return post("/v2/chat/completions", "application/json", body.getBytes(StandardCharsets.UTF_8));
    }

    /** Speech (a WAV file) to text. */
    public String transcribe(byte[] wav) throws IOException {
        String edge = "----kris" + System.nanoTime();
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        for (String[] field : new String[][]{{"model", "saaras:v4"}, {"language_code", "unknown"}, {"mode", "transcribe"}}) {
            body.write(("--" + edge + "\r\nContent-Disposition: form-data; name=\"" + field[0] + "\"\r\n\r\n" + field[1] + "\r\n").getBytes(StandardCharsets.UTF_8));
        }
        body.write(("--" + edge + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"task.wav\"\r\nContent-Type: audio/wav\r\n\r\n").getBytes(StandardCharsets.UTF_8));
        body.write(wav);
        body.write(("\r\n--" + edge + "--\r\n").getBytes(StandardCharsets.UTF_8));
        Object text = ((Map<?, ?>) Json.read(post("/speech-to-text", "multipart/form-data; boundary=" + edge, body.toByteArray()))).get("transcript");
        return text == null ? "" : text.toString().trim();
    }

    /** Text to speech: returns a WAV file. */
    public byte[] speak(String text, String language) throws IOException {
        String body = Json.write(Json.map("text", text.length() > 500 ? text.substring(0, 500) : text, "target_language_code", language, "model", "bulbul:v3"));
        Map<?, ?> reply = (Map<?, ?>) Json.read(post("/text-to-speech", "application/json", body.getBytes(StandardCharsets.UTF_8)));
        return Base64.getDecoder().decode(String.valueOf(((List<?>) reply.get("audios")).get(0)));
    }
}
