package lilith;
import com.lilithsthrone.main.Main;

public final class Launch {
    private Launch() {}

    public static void main(String[] args) {
        Bridge bridge = new Bridge(System.getenv("LILITH_BRIDGE_TOKEN"));
        bridge.start();
        try {
            Main.main(args);
        } finally {
            bridge.close();
        }
    }
}
