package dev.growops;

import org.bukkit.Chunk;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;

import java.util.List;

/**
 * Renders each planted pot using vanilla Minecraft potted saplings and plants
 * (e.g. POTTED_OAK_SAPLING -> POTTED_FLOWERING_AZALEA_BUSH) with no 3D display entities.
 */
public final class DisplayService {
    private static final List<String> DEFAULT_STAGES = List.of(
            "POTTED_OAK_SAPLING",
            "POTTED_SPRUCE_SAPLING",
            "POTTED_FERN",
            "POTTED_AZALEA_BUSH",
            "POTTED_FLOWERING_AZALEA_BUSH"
    );

    private final GrowOpsPlugin plugin;

    public DisplayService(GrowOpsPlugin plugin) {
        this.plugin = plugin;
    }

    public void refreshAll() {
        for (Station st : plugin.stations().all()) {
            refresh(st);
        }
    }

    public void refreshChunk(Chunk chunk) {
        for (Station st : plugin.stations().all()) {
            if (st.type == StationType.POT
                    && st.pos.world().equals(chunk.getWorld().getUID())
                    && (st.pos.x() >> 4) == chunk.getX() && (st.pos.z() >> 4) == chunk.getZ()) {
                refresh(st);
            }
        }
    }

    public void removeChunk(Chunk chunk) {
        // Plants are real blocks saved in the chunk; nothing to despawn.
    }

    public void refresh(Station st) {
        if (st.type != StationType.POT) {
            return;
        }
        Location loc = st.location();
        if (loc == null) {
            return;
        }
        World w = loc.getWorld();
        if (!w.isChunkLoaded(st.pos.x() >> 4, st.pos.z() >> 4)) {
            return;
        }
        Block b = loc.getBlock();
        if (!isPotBlock(b.getType())) {
            return;
        }
        Material target = targetMaterial(st);
        if (b.getType() != target) {
            b.setType(target, false);
        }
    }

    private Material targetMaterial(Station st) {
        if (st.plant == null) {
            return plugin.stations().blockMaterial(StationType.POT);
        }
        if (st.plant.dead) {
            String deadName = plugin.getConfig().getString("plant.dead-block", "POTTED_DEAD_BUSH");
            Material dead = deadName == null ? null : Material.matchMaterial(deadName);
            return dead != null && dead.isBlock() ? dead : Material.POTTED_DEAD_BUSH;
        }
        Strain strain = plugin.strains().get(st.plant.strain);
        int stage = plugin.growth().stageOf(st.plant, strain);

        List<String> list = (strain != null && !strain.stageBlocks().isEmpty())
                ? strain.stageBlocks()
                : plugin.getConfig().getStringList("plant.stage-blocks");
        if (list.isEmpty()) {
            list = DEFAULT_STAGES;
        }
        int idx = Math.max(0, Math.min(list.size() - 1, stage));
        Material m = Material.matchMaterial(list.get(idx));
        if (m != null && m.isBlock()) {
            return m;
        }
        Material fallback = Material.matchMaterial(DEFAULT_STAGES.get(Math.min(idx, DEFAULT_STAGES.size() - 1)));
        return fallback != null ? fallback : Material.POTTED_FERN;
    }

    private boolean isPotBlock(Material m) {
        return m == Material.FLOWER_POT
                || m == plugin.stations().blockMaterial(StationType.POT)
                || m.name().startsWith("POTTED_");
    }

    public void remove(Station st) {
        // Plants are real blocks managed by StationManager; no entities to remove.
    }

    public void removeAll() {
        // No entities to remove.
    }
}
