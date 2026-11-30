package dev.growops;

import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;

import java.util.Map;

public final class Util {
    private Util() {
    }

    public static void give(Player p, ItemStack it) {
        if (it == null || it.getType().isAir() || it.getAmount() <= 0) {
            return;
        }
        int max = Math.max(1, it.getMaxStackSize());
        int rem = it.getAmount();
        while (rem > 0) {
            int n = Math.min(max, rem);
            ItemStack part = it.clone();
            part.setAmount(n);
            rem -= n;
            Map<Integer, ItemStack> left = p.getInventory().addItem(part);
            for (ItemStack l : left.values()) {
                p.getWorld().dropItemNaturally(p.getLocation(), l);
            }
        }
    }

    public static void consumeMainHand(Player p, int n) {
        ItemStack h = p.getInventory().getItemInMainHand();
        if (h.getAmount() <= n) {
            p.getInventory().setItemInMainHand(null);
        } else {
            h.setAmount(h.getAmount() - n);
            p.getInventory().setItemInMainHand(h);
        }
    }

    public static void bar(Player p, String mini) {
        p.sendActionBar(Text.c(mini));
    }
}
