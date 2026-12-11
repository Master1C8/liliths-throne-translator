package lilith;

import com.lilithsthrone.controller.MainController;
import com.lilithsthrone.main.Main;
import javafx.application.Platform;
import javafx.scene.web.WebEngine;
import netscape.javascript.JSObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

final class Bridge implements AutoCloseable {
    private static final long INTERVAL_MS = 450;
    private static final int MAX_RESPONSE = 2 * 1024 * 1024;
    private static final String SESSION_URL = "http://127.0.0.1:39767/lilith/game";
    private static final String SCRIPT = readScript();

    private static final class TranslationPatch {
        final String text;
        final String language;

        TranslationPatch(String text, String language) {
            this.text = text;
            this.language = language;
        }
    }

    private final String token;
    private final AtomicBoolean queued = new AtomicBoolean();
    private final AtomicReference<String> snapshot = new AtomicReference<>("{\"views\":[]}");
    private final Map<WebEngine, String> engines = new IdentityHashMap<>();
    private final Thread worker;
    private final AtomicReference<String> requestedLanguage = new AtomicReference<>();
    private final ArrayBlockingQueue<String> actions = new ArrayBlockingQueue<>(32);
    private final NativeMenu menu;
    private String gameVersion;
    private int actionSequence;
    private String pendingAction;
    private volatile boolean running = true;
    private volatile TranslationPatch patch = new TranslationPatch("{}", "en");
    private volatile boolean connected;
    private volatile boolean automatic = true;
    private volatile boolean showingOriginal;
    private volatile boolean canRetry;

    Bridge(String token) {
        if (token == null || !token.matches("[a-f0-9]{64}")) {
            throw new IllegalArgumentException("Launch the game through Lilith's Throne Translator.");
        }
        this.token = token;
        this.menu = new NativeMenu(requestedLanguage::set, actions::offer, token);
        this.worker = new Thread(this::loop, "Lilith translator bridge");
        this.worker.setDaemon(true);
    }

    void start() {
        worker.start();
    }

    @Override
    public void close() {
        running = false;
        worker.interrupt();
    }

    private void loop() {
        while (running) {
            try {
                String command = requestedLanguage.get();
                if (pendingAction == null) {
                    pendingAction = actions.poll();
                    if (pendingAction != null) actionSequence++;
                }
                String data = snapshot.get();
                StringBuilder request = new StringBuilder(data.substring(0, data.length() - 1));
                if (command != null) request.append(",\"language\":\"").append(command).append("\"");
                if (pendingAction != null) {
                    request.append(",\"action\":{\"name\":\"").append(pendingAction)
                        .append("\",\"sequence\":").append(actionSequence).append('}');
                }
                patch = exchange(request.append('}').toString());
                pendingAction = null;
                if (command != null) requestedLanguage.compareAndSet(command, null);
            } catch (IOException error) {
                patch = new TranslationPatch("{}", patch.language);
                connected = false;
            }
            if (queued.compareAndSet(false, true)) {
                try {
                    Platform.runLater(() -> {
                        try {
                            updateViews();
                        } finally {
                            queued.set(false);
                        }
                    });
                } catch (IllegalStateException notStarted) {
                    queued.set(false);
                }
            }
            try {
                Thread.sleep(INTERVAL_MS);
            } catch (InterruptedException stopped) {
                Thread.currentThread().interrupt();
                return;
            }
        }
    }

    private void updateViews() {
        MainController controller = Main.mainController;
        if (controller == null) return;
        TranslationPatch current = patch;
        if (Main.primaryStage != null) menu.update(Main.primaryStage.getScene(), current.language, connected, automatic, showingOriginal, canRetry);
        if (gameVersion == null) gameVersion = detectGameVersion();
        StringBuilder payload = new StringBuilder("{\"game_version\":\"")
            .append(gameVersion).append("\",\"views\":[");
        appendView(payload, controller.getWebEngine(), "main", true, current);
        appendView(payload, controller.getWebEngineAttributes(), "attributes", true, current);
        appendView(payload, controller.getWebEngineRight(), "right", true, current);
        appendView(payload, controller.getWebEngineButtonsLeft(), "left-buttons", true, current);
        appendView(payload, controller.getWebEngineButtonsRight(), "right-buttons", true, current);
        appendView(payload, controller.getWebEngineTooltip(), "tooltip",
            controller.getTooltip() != null && controller.getTooltip().isShowing(), current);
        if (payload.charAt(payload.length() - 1) == ',') payload.setLength(payload.length() - 1);
        snapshot.set(payload.append("]}").toString());
    }

    private static String detectGameVersion() {
        try {
            Object version = Main.class.getField("VERSION_NUMBER").get(null);
            if (version instanceof String && ((String) version).matches("[A-Za-z0-9.+_-]{1,64}")) {
                return (String) version;
            }
        } catch (ReflectiveOperationException ignored) {
            // Some game builds do not expose a version field.
        }
        return "";
    }

    private void appendView(StringBuilder payload, WebEngine engine, String role, boolean active, TranslationPatch current) {
        if (engine == null || engine.getDocument() == null) return;
        try {
            Object existing = engine.executeScript("window.__vnLilithTextBridge");
            if (!(existing instanceof JSObject)) {
                JSObject install = (JSObject) engine.executeScript(SCRIPT);
                String namespace = role + "-" + UUID.randomUUID();
                existing = install.call("call", null, namespace, role);
                engines.put(engine, namespace);
            }
            if (!engines.containsKey(engine)) return;
            JSObject bridge = (JSObject) existing;
            String json = (String) bridge.call("sync", current.text, active, current.language);
            if (!"null".equals(json)) payload.append(json).append(',');
        } catch (RuntimeException changedDocument) {
            // JavaFX can replace a document between accesses. The next tick rebinds it.
        }
    }

    private TranslationPatch exchange(String data) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(SESSION_URL).openConnection(java.net.Proxy.NO_PROXY);
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(750);
        connection.setReadTimeout(1100);
        connection.setRequestMethod("POST");
        connection.setRequestProperty("X-VNRevival-Token", token);
        connection.setRequestProperty("Content-Type", "application/json");
        connection.setDoOutput(true);
        byte[] body = data.getBytes(StandardCharsets.UTF_8);
        connection.setFixedLengthStreamingMode(body.length);
        try {
            try (OutputStream out = connection.getOutputStream()) {
                out.write(body);
            }
            try (InputStream in = connection.getInputStream()) {
                String incoming = readUtf8(in);
                String selected = connection.getHeaderField("X-Lilith-Language");
                connected = "true".equals(connection.getHeaderField("X-Lilith-Connected"));
                automatic = "true".equals(connection.getHeaderField("X-Lilith-Auto"));
                showingOriginal = "source".equals(connection.getHeaderField("X-Lilith-Mode"));
                canRetry = "true".equals(connection.getHeaderField("X-Lilith-Retry"));
                return new TranslationPatch(incoming, selected == null ? "en" : selected);
            }
        } finally {
            connection.disconnect();
        }
    }

    private static String readUtf8(InputStream stream) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int count;
        while ((count = stream.read(buffer)) != -1) {
            if (output.size() + count > MAX_RESPONSE) throw new IOException("Bridge message too large");
            output.write(buffer, 0, count);
        }
        return new String(output.toByteArray(), StandardCharsets.UTF_8);
    }

    private static String readScript() {
        try (InputStream stream = Bridge.class.getResourceAsStream("/game-dom.js")) {
            if (stream == null) throw new IOException("Missing game-dom.js");
            return readUtf8(stream);
        } catch (IOException error) {
            throw new IllegalStateException("Cannot load the game bridge", error);
        }
    }
}
