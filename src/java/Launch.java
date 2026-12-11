package lilith;
import com.lilithsthrone.controller.MainController;
import com.lilithsthrone.main.Main;
import javafx.scene.control.Tooltip;
import javafx.scene.web.WebEngine;
import javafx.stage.Stage;

import java.lang.reflect.Modifier;

public final class Launch {
    private Launch() {}

    public static void main(String[] args) {
        if (args.length == 1 && "--check-compatibility".equals(args[0])) {
            try {
                checkCompatibility();
                System.out.println("LILITH_BRIDGE_COMPATIBLE");
            } catch (ReflectiveOperationException | LinkageError error) {
                System.err.println("Incompatible game or JavaFX: " + error);
                System.exit(1);
            }
            return;
        }
        Bridge bridge = new Bridge(System.getenv("LILITH_BRIDGE_TOKEN"));
        bridge.start();
        try {
            Main.main(args);
        } finally {
            bridge.close();
        }
    }
    private static void checkCompatibility() throws ReflectiveOperationException {
        if (!Modifier.isStatic(Main.class.getMethod("main", String[].class).getModifiers())
                || !Modifier.isStatic(Main.class.getField("mainController").getModifiers())
                || Main.class.getField("mainController").getType() != MainController.class
                || !Modifier.isStatic(Main.class.getField("primaryStage").getModifiers())
                || Main.class.getField("primaryStage").getType() != Stage.class) {
            throw new NoSuchFieldException("Lilith's Throne's JavaFX entry point changed");
        }
        for (String name : new String[] {"getWebEngine", "getWebEngineAttributes", "getWebEngineRight",
                "getWebEngineButtonsLeft", "getWebEngineButtonsRight", "getWebEngineTooltip"}) {
            if (MainController.class.getMethod(name).getReturnType() != WebEngine.class) {
                throw new NoSuchMethodException(name + " must return a JavaFX WebEngine");
            }
        }
        if (MainController.class.getMethod("getTooltip").getReturnType() != Tooltip.class) {
            throw new NoSuchMethodException("getTooltip must return a JavaFX Tooltip");
        }
    }
}
