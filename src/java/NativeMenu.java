package lilith;

import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.control.CheckMenuItem;
import javafx.scene.control.Menu;
import javafx.scene.control.MenuButton;
import javafx.scene.control.MenuItem;
import javafx.scene.control.SeparatorMenuItem;
import javafx.scene.control.RadioMenuItem;
import javafx.scene.control.ToggleGroup;
import javafx.scene.layout.StackPane;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Consumer;

final class NativeMenu {
    private final Consumer<String> choose;
    private final Consumer<String> command;
    private final Map<String, String> languages;
    private final Map<String, RadioMenuItem> choices = new LinkedHashMap<>();
    private StackPane wrapper;
    private MenuButton menu;
    private CheckMenuItem auto;
    private MenuItem original;
    private MenuItem translate;
    private MenuItem retry;
    private final NativeSettings settings;

    NativeMenu(Consumer<String> choose, Consumer<String> command, String token) {
        this.choose = choose;
        this.command = command;
        this.settings = new NativeSettings(token);
        this.languages = readLanguages();
    }

    void update(Scene scene, String language, boolean connected, boolean automatic,
                boolean showingOriginal, boolean canRetry) {
        if (scene == null) return;
        if (scene.getRoot() != wrapper) {
            attach(scene);
        }
        RadioMenuItem selected = choices.get(language);
        if (selected != null) selected.setSelected(true);
        menu.setText("Translation: " + (connected ? languages.getOrDefault(language, "English") : "Connecting…"));
        menu.setDisable(!connected);
        auto.setSelected(automatic);
        original.setText(showingOriginal ? "Show translation" : "Show original");
        original.setOnAction(event -> command.accept(showingOriginal ? "translated" : "original"));
        original.setDisable("en".equals(language));
        translate.setDisable("en".equals(language));
        retry.setDisable(!canRetry);
    }

    private void attach(Scene scene) {
        settings.close();
        Parent game = scene.getRoot();
        wrapper = new StackPane();
        scene.setRoot(wrapper);
        wrapper.getChildren().add(game);

        menu = new MenuButton();
        menu.setId("lilith-translation-menu");
        menu.setAccessibleText("Game translation language");
        menu.setFocusTraversable(false);
        menu.getStylesheets().add(NativeMenu.class.getResource("/native-menu.css").toExternalForm());
        choices.clear();
        Menu language = new Menu("Language");
        ToggleGroup selection = new ToggleGroup();
        languages.forEach((code, name) -> {
            RadioMenuItem item = new RadioMenuItem(name);
            item.setToggleGroup(selection);
            item.setOnAction(event -> choose.accept(code));
            choices.put(code, item);
            language.getItems().add(item);
        });
        auto = new CheckMenuItem("Auto translate");
        auto.setOnAction(event -> command.accept(auto.isSelected() ? "auto-on" : "auto-off"));
        original = new MenuItem("Show original");
        translate = action("Translate now", "translate-now");
        retry = action("Retry failed translation", "retry");
        MenuItem fullSettings = new MenuItem("Full settings…");
        fullSettings.setOnAction(event -> settings.open(wrapper));
        menu.getItems().setAll(language, auto, original, translate, retry, new SeparatorMenuItem(), fullSettings);
        StackPane.setAlignment(menu, Pos.TOP_RIGHT);
        StackPane.setMargin(menu, new Insets(8, 12, 0, 0));
        wrapper.getChildren().add(menu);
    }

    private MenuItem action(String caption, String commandName) {
        MenuItem item = new MenuItem(caption);
        item.setOnAction(event -> command.accept(commandName));
        return item;
    }

    private static Map<String, String> readLanguages() {
        Map<String, String> result = new LinkedHashMap<>();
        result.put("en", "Original English");
        try (InputStream resource = NativeMenu.class.getResourceAsStream("/languages.tsv")) {
            if (resource == null) throw new IOException("Missing languages.tsv");
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(resource, StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    String[] fields = line.split("\t", 2);
                    if (fields.length == 2 && fields[0].matches("[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")) {
                        result.putIfAbsent(fields[0], fields[1]);
                    }
                }
            }
        } catch (IOException error) {
            throw new IllegalStateException("Cannot load translation languages", error);
        }
        return result;
    }
}
