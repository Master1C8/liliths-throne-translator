package com.lilithsthrone.controller;

import javafx.scene.control.Tooltip;
import javafx.scene.web.WebEngine;
import javafx.scene.web.WebView;

public class MainController {
    private final WebView main = view("<p>Open the door.</p><div class='saveLoadButton'>Private fixture</div>");
    private final WebView attributes = view("<p>Attribute fixture</p>");
    private final WebView right = view("<p>Right fixture</p>");
    private final WebView leftButtons = view("<button>Left choice</button>");
    private final WebView rightButtons = view("<button>Right choice</button>");

    private static WebView view(String html) {
        WebView view = new WebView();
        view.resize(800, 600);
        view.getEngine().loadContent(html);
        return view;
    }

    public WebEngine getWebEngine() { return main.getEngine(); }
    public WebEngine getWebEngineAttributes() { return attributes.getEngine(); }
    public WebEngine getWebEngineRight() { return right.getEngine(); }
    public WebEngine getWebEngineButtonsLeft() { return leftButtons.getEngine(); }
    public WebEngine getWebEngineButtonsRight() { return rightButtons.getEngine(); }
    public WebEngine getWebEngineTooltip() { return null; }
    public Tooltip getTooltip() { return null; }
}
