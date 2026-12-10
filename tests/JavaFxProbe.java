import javafx.application.Application;
import javafx.application.Platform;
import javafx.concurrent.Worker;
import javafx.scene.web.WebEngine;
import javafx.scene.web.WebView;
import javafx.stage.Stage;
import netscape.javascript.JSObject;

import java.nio.charset.StandardCharsets;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;

public final class JavaFxProbe extends Application {
    public static void main(String[] args) {
        launch(args);
    }

    @Override
    public void start(Stage stage) throws Exception {
        final String script;
        try (InputStream stream = getClass().getResourceAsStream("/game-dom.js")) {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int count;
            while ((count = stream.read(buffer)) != -1) bytes.write(buffer, 0, count);
            script = new String(bytes.toByteArray(), StandardCharsets.UTF_8);
        }
        WebView view = new WebView();
        view.resize(800, 600);
        final WebEngine engine = view.getEngine();
        engine.getLoadWorker().stateProperty().addListener((observable, previous, state) -> {
            if (state != Worker.State.SUCCEEDED) return;
            try {
                JSObject install = (JSObject) engine.executeScript(script);
                JSObject bridge = (JSObject) install.call("call", null, "main-11111111-1111-1111-1111-111111111111", "main");
                String snapshot = (String) bridge.call("sync", "{}", true);
                if (!snapshot.contains("Open the door.") || snapshot.contains("Private source")) {
                    throw new AssertionError("Game capture violated text and privacy expectations");
                }
                String id = "main-11111111-1111-1111-1111-111111111111:1";
                String patch = "{\"" + id + "\":\"Translated synthetic text\"}";
                bridge.call("sync", patch, true);
                if (!"Translated synthetic text".equals(engine.executeScript("document.querySelector('p').textContent"))) {
                    throw new AssertionError("Translation was not applied to the original text node");
                }
                bridge.call("sync", "{}", true);
                if (!"Open the door.".equals(engine.executeScript("document.querySelector('p').textContent"))) {
                    throw new AssertionError("Source text was not restored");
                }
                engine.executeScript("document.querySelector('p').firstChild.nodeValue='A new screen.'");
                bridge.call("sync", patch, true);
                if (!"A new screen.".equals(engine.executeScript("document.querySelector('p').textContent"))) {
                    throw new AssertionError("Stale translation replaced newly rendered text");
                }
                System.out.println("JavaFX game DOM checks passed");
            } catch (Throwable error) {
                error.printStackTrace(System.err);
                System.exit(1);
            } finally {
                Platform.exit();
            }
        });
        engine.loadContent("<html><body><p>Open the door.</p><div class='saveLoadButton'>Private source</div></body></html>");
    }
}
