package dev.growops;

import org.bukkit.Bukkit;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.server.PluginEnableEvent;

/**
 * Refreshes custom item definitions and plant displays once ItemsAdder finishes loading (or reloading).
 * The event class is resolved by reflection so the plugin does not need the ItemsAdder API at compile time.
 */
public final class IaLoadListener implements Listener {
    private final GrowOpsPlugin plugin;

    public IaLoadListener(GrowOpsPlugin plugin) {
        this.plugin = plugin;
        try {
            @SuppressWarnings("unchecked")
            Class<? extends org.bukkit.event.Event> cls =
                    (Class<? extends org.bukkit.event.Event>) Class.forName("dev.lone.itemsadder.api.Events.ItemsAdderLoadDataEvent");
            Bukkit.getPluginManager().registerEvent(cls, this, org.bukkit.event.EventPriority.NORMAL,
                    (l, ev) -> {
                        if (Bukkit.isPrimaryThread()) {
                            plugin.onItemsAdderLoaded();
                        } else {
                            Bukkit.getScheduler().runTask(plugin, plugin::onItemsAdderLoaded);
                        }
                    }, plugin);
        } catch (Exception ex) {
            plugin.getLogger().warning("Could not listen for ItemsAdder load event: " + ex.getMessage());
        }
    }

    @EventHandler
    public void unused(PluginEnableEvent e) {
    }
}
