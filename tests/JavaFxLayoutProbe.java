import javafx.application.Application;
import javafx.application.Platform;
import javafx.animation.PauseTransition;
import javafx.scene.Scene;
import javafx.scene.layout.StackPane;
import javafx.util.Duration;
import javafx.concurrent.Worker;
import javafx.scene.web.WebEngine;
import javafx.scene.web.WebView;
import javafx.stage.Stage;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/**
 * Run with the game's Java 8 runtime. Put layout-assertions.js and layout.html
 * on the probe classpath. Generate layout.html with
 * node tests/layout-fixture.mjs src/web/embedded.css.
 */
public final class JavaFxLayoutProbe extends Application {
    public static void main(String[] args) {
        launch(args);
    }

    @Override
    public void start(Stage stage) throws Exception {
        WebView view = new WebView();
        WebEngine engine = view.getEngine();
        String html = resource("/layout.html");
        String probe = resource("/layout-assertions.js");
        engine.getLoadWorker().stateProperty().addListener((observable, previous, next) -> {
            if (next != Worker.State.SUCCEEDED) return;
            try {
                engine.executeScript(probe);
                verify(stage, engine, 0);
            } catch (Throwable error) {
                error.printStackTrace(System.err);
                System.exit(1);
            }
        });
        stage.setOpacity(0);
        stage.setScene(new Scene(new StackPane(view), 395, 570));
        stage.show();
        engine.loadContent(html);
    }

    private void verify(Stage stage, WebEngine engine, int index) {
        int[] widths = {395, 330, 285};
        if (index == widths.length) {
            Platform.exit();
            return;
        }
        int width = widths[index];
        stage.setWidth(stage.getWidth() + width - stage.getScene().getWidth());
        PauseTransition layout = new PauseTransition(Duration.millis(180));
        layout.setOnFinished(event -> {
            try {
                String report = (String) engine.executeScript("window.checkLayout(" + width + ")");
                System.out.println(width + "px\n" + report);
                if (report.contains("FAIL")) throw new AssertionError("Invalid panel geometry");
                verify(stage, engine, index + 1);
            } catch (Throwable error) {
                error.printStackTrace(System.err);
                System.exit(1);
            }
        });
        layout.play();
    }

    private static String resource(String path) throws Exception {
        try (InputStream input = JavaFxLayoutProbe.class.getResourceAsStream(path)) {
            if (input == null) throw new IllegalArgumentException("Missing test resource " + path);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int count;
            while ((count = input.read(buffer)) != -1) bytes.write(buffer, 0, count);
            return new String(bytes.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
