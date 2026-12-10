package lilith;

import javafx.beans.binding.Bindings;
import javafx.concurrent.Worker;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.control.Button;
import javafx.scene.control.Label;
import javafx.scene.input.Clipboard;
import javafx.scene.input.ClipboardContent;
import javafx.scene.layout.BorderPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.StackPane;
import javafx.scene.web.WebEngine;
import javafx.scene.web.WebView;
import netscape.javascript.JSObject;

public final class NativeSettings {
    private static final String URL = "http://127.0.0.1:39767/embedded";
    private final String token;
    private final Host host = new Host();
    private BorderPane drawer;
    private StackPane parent;
    private WebView web;

    NativeSettings(String token) {
        this.token = token;
    }

    void open(StackPane target) {
        if (drawer != null) {
            if (parent == target) return;
            close();
        }
        parent = target;
        web = new WebView();
        WebEngine engine = web.getEngine();
        engine.setCreatePopupHandler(config -> null);
        engine.locationProperty().addListener((observable, before, location) -> {
            if (!location.isEmpty() && !URL.equals(location) && !"about:blank".equals(location)) {
                engine.getLoadWorker().cancel();
                engine.load("about:blank");
            }
        });
        engine.getLoadWorker().stateProperty().addListener((observable, before, state) -> {
            if (state == Worker.State.SUCCEEDED && URL.equals(engine.getLocation())) {
                JSObject window = (JSObject) engine.executeScript("window");
                window.setMember("lilithSettingsHost", host);
                window.call("startLilithSettings", token);
            }
        });

        Button close = new Button("Close");
        close.setOnAction(event -> close());
        close.setStyle("-fx-background-color: #392947; -fx-text-fill: #f2e6f4; "
            + "-fx-background-radius: 5px; -fx-border-color: #62496b; -fx-border-radius: 5px; "
            + "-fx-padding: 4px 9px;");
        Label title = new Label("Translation settings");
        title.setStyle("-fx-text-fill: #f2e6f4; -fx-font-weight: bold;");
        Region spacer = new Region();
        HBox.setHgrow(spacer, Priority.ALWAYS);
        HBox heading = new HBox(8, title, spacer, close);
        heading.setAlignment(Pos.CENTER_LEFT);
        heading.setPadding(new Insets(8, 12, 8, 12));
        heading.setStyle("-fx-background-color: #302439; -fx-border-color: #62496b; -fx-border-width: 0 0 1 0;");
        drawer = new BorderPane(web, heading, null, null, null);
        drawer.setId("lilith-settings-drawer");
        drawer.setStyle("-fx-background-color: #241b2d; -fx-border-color: #766080;");
        drawer.maxWidthProperty().bind(Bindings.min(395, target.widthProperty().subtract(24)));
        drawer.maxHeightProperty().bind(Bindings.min(605, target.heightProperty().subtract(24)));
        drawer.setPrefSize(395, 605);
        StackPane.setAlignment(drawer, Pos.TOP_RIGHT);
        StackPane.setMargin(drawer, new Insets(12));
        target.getChildren().add(drawer);
        engine.load(URL);
    }

    void close() {
        if (drawer == null) return;
        web.getEngine().load("about:blank");
        parent.getChildren().remove(drawer);
        web = null;
        drawer = null;
        parent = null;
    }

    public static final class Host {
        public void copyText(String text) {
            if (text == null || text.length() > 2 * 1024 * 1024) return;
            ClipboardContent content = new ClipboardContent();
            content.putString(text);
            Clipboard.getSystemClipboard().setContent(content);
        }
    }
}
