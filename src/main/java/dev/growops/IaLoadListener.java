package dev.growops;

import org.bukkit.Bukkit;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;

/**
 * Reloads ItemsAdder item bindings once ItemsAdder finishes loading its data.
 * Resolved by reflection so ItemsAdder is not needed at compile time.
 */
public final class IaLoadListener implements Listener {
    public IaLoadListener(GrowOpsPlugin plugin) {
        try {
            @SuppressWarnings("unchecked")
            Class<? extends org.bukkit.event.Event> cls =
                    (Class<? extends org.bukkit.event.Event>) Class.forName("dev.lone.itemsadder.api.Events.ItemsAdderLoadDataEvent");
            Bukkit.getPluginManager().registerEvent(cls, this, EventPriority.NORMAL, (l, ev) -> {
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
}
