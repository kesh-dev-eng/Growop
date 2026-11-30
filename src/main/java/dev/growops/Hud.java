package dev.growops;

import org.bukkit.Bukkit;
import org.bukkit.FluidCollisionMode;
import org.bukkit.block.Block;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.util.RayTraceResult;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** Action-bar readout of the pot or station the player is looking at. Toggle with /growops hud. */
public final class Hud implements Listener {
    private final GrowOpsPlugin plugin;
    private final Set<UUID> enabled = new HashSet<>();
    private final Set<UUID> disabled = new HashSet<>();

    public Hud(GrowOpsPlugin plugin) {
        this.plugin = plugin;
    }

    public boolean toggle(Player p) {
        UUID id = p.getUniqueId();
        boolean on = !isOn(p);
        if (on) {
            enabled.add(id);
            disabled.remove(id);
        } else {
            enabled.remove(id);
            disabled.add(id);
        }
        return on;
    }

    private boolean isOn(Player p) {
        UUID id = p.getUniqueId();
        if (enabled.contains(id)) {
            return true;
        }
        return !disabled.contains(id) && plugin.getConfig().getBoolean("hud.default-enabled", true);
    }

    public void tick() {
        for (Player p : Bukkit.getOnlinePlayers()) {
            if (!isOn(p) || !p.hasPermission("growops.hud")) {
                continue;
            }
            RayTraceResult r = p.rayTraceBlocks(5, FluidCollisionMode.NEVER);
            if (r == null || r.getHitBlock() == null) {
                continue;
            }
            Block b = r.getHitBlock();
            Station st = plugin.stations().get(b);
            if (st == null) {
                continue;
            }
            switch (st.type) {
                case POT -> p.sendActionBar(plugin.growth().describe(st));
                case WATERER -> p.sendActionBar(Text.c("<aqua>Auto-Waterer <dark_gray>| <white>Tank: "
                        + st.tank + "/" + plugin.getConfig().getInt("waterer.max-tank", 40)
                        + " <gray>(Right-click with Water Bucket)"));
                case TENT -> p.sendActionBar(Text.c("<green>Grow Tent <dark_gray>- <white>Boosts pots within "
                        + plugin.getConfig().getInt("tent.radius", 6) + " blocks"));
                case PROCESSING -> p.sendActionBar(Text.c("<gold>Processing Table <dark_gray>- <white>Right-click to Bag, Grind, or Roll"));
                case PRESS -> p.sendActionBar(Text.c("<gray>Weed Press <dark_gray>- <white>Right-click with "
                        + plugin.getConfig().getInt("processing.press.ground-per-brick", 4) + "x Ground Weed"));
                case LOCKUP -> p.sendActionBar(Text.c("<dark_gray>Secret Lockup <dark_gray>- <white>"
                        + (plugin.getConfig().getBoolean("lockup.require-sneak", true)
                        ? "Sneak + Right-click to open" : "Right-click to open")));
            }
        }
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) {
        enabled.remove(e.getPlayer().getUniqueId());
        disabled.remove(e.getPlayer().getUniqueId());
    }
}
