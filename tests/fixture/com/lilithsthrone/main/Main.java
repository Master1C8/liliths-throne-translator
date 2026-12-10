package com.lilithsthrone.main;

import com.lilithsthrone.controller.MainController;
import javafx.animation.Animation;
import javafx.animation.KeyFrame;
import javafx.animation.Timeline;
import javafx.application.Application;
import javafx.application.Platform;
import javafx.scene.web.WebEngine;
import javafx.scene.Scene;
import javafx.scene.layout.StackPane;
import javafx.stage.Stage;
import javafx.util.Duration;

public class Main extends Application {
    public static MainController mainController;
    public static Stage primaryStage;
    private boolean wasTranslated;

    public static void main(String[] args) {
        launch(args);
    }

    @Override
    public void start(Stage stage) {
        mainController = new MainController();
        primaryStage = stage;
        stage.setScene(new Scene(new StackPane(), 800, 600));
        WebEngine engine = mainController.getWebEngine();
        Timeline timer = new Timeline(new KeyFrame(Duration.millis(250), event -> {
            Object translated = engine.executeScript("(function(){var p=document.querySelector('p');"
                + "return !!p && p.textContent==='در را باز کنید.' && getComputedStyle(p).direction==='rtl'"
                + " && getComputedStyle(p).textAlign==='right';})()");
            if (Boolean.TRUE.equals(translated) && !wasTranslated) {
                wasTranslated = true;
                System.out.println("APPLIED");
                System.out.flush();
            }
            if (wasTranslated && Boolean.TRUE.equals(engine.executeScript(
                "(function(){var p=document.querySelector('p');return p.textContent==='Open the door.'"
                + " && getComputedStyle(p).direction==='ltr' && p.style.textAlign==='';})()"))) {
                System.out.println("RESTORED");
                System.out.flush();
                Platform.exit();
            }
        }));
        timer.setCycleCount(Animation.INDEFINITE);
        timer.play();
    }
}
