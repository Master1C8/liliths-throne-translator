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
                engine.executeScript(
                    "window.choice=document.getElementById('choice'); window.clicked=0;"
                    + "window.choice.onclick=function(){window.clicked++;};"
                );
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
                Object controlPreserved = engine.executeScript(
                    "(function(){var bridge=window.__vnLilithTextBridge;"
                    + "var controls=JSON.parse(bridge.sync('{}',true)).groups.filter(function(g){return g.kind==='control';});"
                    + "if(controls.length!==1 || controls[0].parts.length!==2)return false;"
                    + "var key=controls[0].parts[0],label=controls[0].parts[1],patch={};"
                    + "if(key[1]!=='Shift + 1' || key[2]!=='shortcut' || label[1]!=='Button label')return false;"
                    + "patch[key[0]]='Invalid translated shortcut';patch[label[0]]='A much longer translated button label';"
                    + "bridge.sync(JSON.stringify(patch),true);window.choice.click();"
                    + "return window.choice===document.getElementById('choice') && window.clicked===1"
                    + " && window.choice.querySelector('.hotkey-icon').textContent==='Shift + 1'"
                    + " && window.choice.querySelector('.response-text').textContent==='A much longer translated button label'"
                    + " && !!window.choice.querySelector('.response-text').style.fontSize;})()"
                );
                if (!Boolean.TRUE.equals(controlPreserved)) {
                    throw new AssertionError("Response label, shortcut, or original click handler changed unexpectedly");
                }
                Object stylesRestored = engine.executeScript(
                    "window.__vnLilithTextBridge.sync('{}',true);"
                    + "window.choice.querySelector('.response-text').style.fontSize===''"
                    + " && window.choice.querySelector('.response-text').textContent==='Button label';"
                );
                if (!Boolean.TRUE.equals(stylesRestored)) throw new AssertionError("Response styling was not restored");
                verifyRtl(engine, bridge);
                System.out.println("JavaFX game DOM checks passed");
            } catch (Throwable error) {
                error.printStackTrace(System.err);
                System.exit(1);
            } finally {
                Platform.exit();
            }
        });
        engine.loadContent("<html><body><p>Open the door.</p><div class='saveLoadButton'>Private source</div><div id='choice' class='response-box' style='width:115px;height:28px;white-space:nowrap'><span class='hotkey-icon'>Shift + 1</span><span class='response-text' style='display:block'>Button label</span></div></body></html>");
    }

    private static void verifyRtl(WebEngine engine, JSObject bridge) {
        engine.executeScript(
            "document.body.insertAdjacentHTML('beforeend', \""
            + "<div id='text-content'><p id='story' style='width:280px;font:20px Arial;"
            + "direction:ltr;text-align:left!important'>Follow the corridor.</p>"
            + "<p id='center' style='text-align:center'>A centered title.</p></div>\");"
            + "window.story=document.getElementById('story'); window.center=document.getElementById('center');"
            + "window.translationPatch=function(text){var patch={};"
            + "JSON.parse(window.__vnLilithTextBridge.sync('{}',true)).groups.forEach(function(group){"
            + "group.parts.forEach(function(part){"
            + "if(part[1]==='Follow the corridor.' || part[1]==='A centered title.' || part[1]==='Button label')"
            + "patch[part[0]]=text;});});return JSON.stringify(patch);};"
            + "window.lineBounds=function(node){var lines=[], range=document.createRange();"
            + "for(var i=0;i<node.length;i++){if(/\\s/.test(node.data.charAt(i)))continue;"
            + "range.setStart(node,i);range.setEnd(node,i+1);var rect=range.getBoundingClientRect();"
            + "if(!rect.width || !rect.height)continue;"
            + "var line=lines[lines.length-1];"
            + "if(!line || Math.abs(line.top-rect.top)>3){line={top:rect.top,left:rect.left,right:rect.right};lines.push(line);}"
            + "line.left=Math.min(line.left,rect.left);line.right=Math.max(line.right,rect.right);}return lines;};"
        );
        assertScript(engine, "lineBounds(story.firstChild).length===1", "English fixture did not fit on one line");

        String[][] samples = {
            {"fa", "در راهروی طولانی قدم بزنید و پس از دیدن ساعت Museum 12:45 به در چوبی نزدیک شوید."},
            {"ar", "سر في الممر الطويل وانتظر عند الباب الخشبي حتى تشير الساعة Museum 12:45 إلى موعد اللقاء."},
            {"he", "לכו לאורך המסדרון הארוך וחכו ליד דלת העץ עד שהשעון Museum 12:45 יראה שהגיע הזמן."}
        };
        for (String[] sample : samples) {
            JSObject window = (JSObject) engine.executeScript("window");
            String patch = (String) window.call("translationPatch", sample[1]);
            bridge.call("sync", patch, true, sample[0]);
            assertScript(engine, "getComputedStyle(story).direction==='rtl'", sample[0] + " prose is not RTL");
            assertScript(engine,
                "(function(){var lines=lineBounds(story.firstChild);var end=lines[lines.length-1];"
                + "return lines.length>1 && end.left>lines[0].left+12"
                + " && Math.abs(end.right-story.getBoundingClientRect().right)<8;})()",
                sample[0] + " short continuation line is not aligned to the right edge: "
                + engine.executeScript("JSON.stringify({lines:lineBounds(story.firstChild),"
                    + "right:story.getBoundingClientRect().right,align:getComputedStyle(story).textAlign})"));
            assertScript(engine,
                "getComputedStyle(center).textAlign==='center' && getComputedStyle(choice).direction==='ltr'",
                sample[0] + " centered text or response grid lost its alignment");
            if (!sample[1].equals(engine.executeScript("story.textContent"))) {
                throw new AssertionError(sample[0] + " rendering changed the translated text");
            }
        }

        JSObject window = (JSObject) engine.executeScript("window");
        String patch = (String) window.call("translationPatch", samples[0][1]);
        bridge.call("sync", patch, true, "fa");
        bridge.call("sync", "{}", true, "fa");
        assertScript(engine, "story.textContent==='Follow the corridor.' && story.style.direction==='ltr'"
            + " && story.style.getPropertyValue('text-align')==='left'"
            + " && story.style.getPropertyPriority('text-align')==='important'",
            "Showing the original did not restore prose styling");
        bridge.call("sync", patch, true, "fa");
        bridge.call("sync", patch, true, "ru");
        assertScript(engine, "getComputedStyle(story).direction==='ltr' && getComputedStyle(story).textAlign==='left'",
            "Switching to a left-to-right language did not restore prose styling");
    }

    private static void assertScript(WebEngine engine, String script, String message) {
        if (!Boolean.TRUE.equals(engine.executeScript(script))) throw new AssertionError(message);
    }
}
