package dev.growops;

import org.bukkit.Bukkit;
import org.bukkit.Chunk;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.data.Levelled;
import org.bukkit.entity.BlockDisplay;
import org.bukkit.entity.Display;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Interaction;
import org.bukkit.entity.ItemDisplay;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.util.Transformation;
import org.joml.AxisAngle4f;
import org.joml.Vector3f;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Renders each planted pot with display entities: a soil block that changes colour as it dries
 * and a 3D plant item display (or two crossed displays in vanilla fallback mode), scaled across
 * 4 growth stages from seedling to flowering.
 * Entities are non-persistent and tagged with PDC so any crash leftovers are automatically purged.
 */
public final class DisplayService {
    private static final class Holder {
        BlockDisplay soil;
        final List<ItemDisplay> plants = new ArrayList<>(2);
        Interaction hitbox;
        final boolean custom3d;

        Holder(boolean custom3d) {
            this.custom3d = custom3d;
        }

        boolean contains(Entity en) {
            if (en.equals(soil) || en.equals(hitbox)) {
                return true;
            }
            for (ItemDisplay p : plants) {
                if (en.equals(p)) {
                    return true;
                }
            }
            return false;
        }
    }

    private static final double[] MODEL_HEIGHTS = {0.23, 0.75, 1.26, 1.78};
    private static final double DEAD_MODEL_HEIGHT = 0.75;

    private final GrowOpsPlugin plugin;
    private final NamespacedKey keyStation;
    private final Map<UUID, Holder> displays = new HashMap<>();
    private final Map<UUID, Station> hitboxes = new HashMap<>();

    public DisplayService(GrowOpsPlugin plugin) {
        this.plugin = plugin;
        this.keyStation = new NamespacedKey(plugin, "station");
    }

    public void refreshAll() {
        Set<Long> cleanedChunks = new HashSet<>();
        for (Station st : plugin.stations().all()) {
            Location loc = st.location();
            if (loc != null && loc.getWorld().isChunkLoaded(st.pos.x() >> 4, st.pos.z() >> 4)) {
                Chunk c = loc.getChunk();
                long key = (((long) c.getX()) << 32) ^ (c.getZ() & 0xffffffffL) ^ c.getWorld().getUID().getMostSignificantBits();
                if (cleanedChunks.add(key)) {
                    cleanupOrphans(c);
                }
            }
            if (st.type == StationType.POT) {
                refresh(st);
            } else if (st.type == StationType.WATERER) {
                syncWaterer(st);
            }
        }
    }

    public void refreshWorld(World world) {
        for (Chunk c : world.getLoadedChunks()) {
            cleanupOrphans(c);
        }
        for (Station st : plugin.stations().all()) {
            if (!st.pos.world().equals(world.getUID())) {
                continue;
            }
            if (st.type == StationType.POT) {
                refresh(st);
            } else if (st.type == StationType.WATERER) {
                syncWaterer(st);
            }
        }
    }

    public void refreshChunk(Chunk chunk) {
        cleanupOrphans(chunk);
        UUID worldId = chunk.getWorld().getUID();
        int cx = chunk.getX();
        int cz = chunk.getZ();
        for (Station st : plugin.stations().all()) {
            if (st.pos.world().equals(worldId) && (st.pos.x() >> 4) == cx && (st.pos.z() >> 4) == cz) {
                if (st.type == StationType.POT) {
                    refresh(st);
                } else if (st.type == StationType.WATERER) {
                    syncWaterer(st);
                }
            }
        }
    }

    public void removeChunk(Chunk chunk) {
        UUID worldId = chunk.getWorld().getUID();
        int cx = chunk.getX();
        int cz = chunk.getZ();
        for (Station st : plugin.stations().all()) {
            if (st.pos.world().equals(worldId) && (st.pos.x() >> 4) == cx && (st.pos.z() >> 4) == cz) {
                remove(st);
            }
        }
        cleanupOrphans(chunk);
    }

    /** Removes any leftover GrowOps display or hitbox entities in a chunk that are not tracked. */
    private void cleanupOrphans(Chunk chunk) {
        for (Entity en : chunk.getEntities()) {
            if (!(en instanceof Display) && !(en instanceof Interaction)) {
                continue;
            }
            UUID stId = stationIdOf(en);
            if (stId == null) {
                continue;
            }
            Holder h = displays.get(stId);
            if (h == null || !h.contains(en) || plugin.stations().get(stId) == null) {
                hitboxes.remove(en.getUniqueId());
                en.remove();
            }
        }
    }

    public void syncWaterer(Station st) {
        if (st.type != StationType.WATERER) {
            return;
        }
        if (plugin.stations().blockMaterial(StationType.WATERER) != Material.CAULDRON) {
            return;
        }
        Location loc = st.location();
        if (loc == null || !loc.getWorld().isChunkLoaded(st.pos.x() >> 4, st.pos.z() >> 4)) {
            return;
        }
        Block b = loc.getBlock();
        Material cur = b.getType();
        if (!cur.isAir() && cur != Material.CAULDRON && cur != Material.WATER_CAULDRON) {
            return;
        }
        if (st.tank <= 0) {
            if (cur != Material.CAULDRON) {
                b.setType(Material.CAULDRON, false);
            }
            return;
        }
        int max = Math.max(1, plugin.getConfig().getInt("waterer.max-tank", 40));
        int level = Math.max(1, Math.min(3, (int) Math.ceil(st.tank * 3.0 / max)));
        if (cur != Material.WATER_CAULDRON) {
            b.setType(Material.WATER_CAULDRON, false);
        }
        if (b.getBlockData() instanceof Levelled ld && ld.getLevel() != level) {
            ld.setLevel(level);
            b.setBlockData(ld, false);
        }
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
        Block block = loc.getBlock();
        if (block.getType().isAir()) {
            block.setType(plugin.stations().blockMaterial(StationType.POT), false);
        }
        if (st.plant == null) {
            remove(st);
            return;
        }
        Plant p = st.plant;
        Strain strain = plugin.strains().get(p.strain);

        int stage = plugin.growth().stageOf(p, strain);
        String key = resolveModelKey(p, strain, stage);
        ItemStack stack = plugin.items().create(key, 1);
        if (stack == null) {
            stack = new ItemStack(Material.FERN);
        }
        boolean custom3d = plugin.items().isCustom(stack);

        Holder h = displays.get(st.id);
        if (h == null || !valid(h) || h.custom3d != custom3d) {
            remove(st);
            h = new Holder(custom3d);
            displays.put(st.id, h);
        }

        // soil
        Material soil = soilMaterial(p);
        if (h.soil == null || !h.soil.isValid()) {
            h.soil = w.spawn(loc, BlockDisplay.class, d -> {
                d.setPersistent(false);
                tag(d, st);
                d.setBlock(soil.createBlockData());
                d.setTransformation(new Transformation(new Vector3f(0.3125f, 0.28f, 0.3125f), new AxisAngle4f(), new Vector3f(0.375f, 0.1f, 0.375f), new AxisAngle4f()));
            });
        } else if (h.soil.getBlock().getMaterial() != soil) {
            h.soil.setBlock(soil.createBlockData());
        }

        // plant scale & model height
        double scale = plantScale(p, stage);
        double height = plantHeight(p, stage, custom3d);
        float s = (float) scale;
        float ratio = (float) plugin.getConfig().getDouble("plant.width-ratio", 1.0);

        int count = custom3d ? 1 : 2;
        float baseYaw = ((Math.floorMod(st.pos.x() * 73 + st.pos.z() * 137, 4)) * 90f)
                + (Math.floorMod(st.pos.x() * 19 + st.pos.z() * 43, 31) - 15);
        for (int i = 0; i < count; i++) {
            final ItemStack fs = stack;
            float angleDeg = custom3d ? baseYaw : (i * 90f + 45f);
            Vector3f scaleVec = custom3d ? new Vector3f(s * ratio, s, s * ratio) : new Vector3f(s * ratio, s, s);
            Transformation t = new Transformation(
                    new Vector3f(0f, s / 2f, 0f),
                    new AxisAngle4f((float) Math.toRadians(angleDeg), 0f, 1f, 0f),
                    scaleVec,
                    new AxisAngle4f());
            if (i < h.plants.size() && h.plants.get(i).isValid()) {
                ItemDisplay id = h.plants.get(i);
                id.setItemStack(fs);
                id.setInterpolationDelay(0);
                id.setTransformation(t);
            } else {
                Location at = loc.clone().add(0.5, 0.33, 0.5);
                ItemDisplay spawned = w.spawn(at, ItemDisplay.class, d -> {
                    d.setPersistent(false);
                    tag(d, st);
                    d.setItemStack(fs);
                    d.setItemDisplayTransform(ItemDisplay.ItemDisplayTransform.FIXED);
                    d.setBrightness(new Display.Brightness(11, 13));
                    d.setInterpolationDuration(15);
                    d.setViewRange(1.5f);
                    d.setTransformation(t);
                });
                if (i < h.plants.size()) {
                    h.plants.set(i, spawned);
                } else {
                    h.plants.add(spawned);
                }
            }
        }

        // interaction hitbox capped under 1 block wide so neighboring pots remain clickable
        float hw = (float) Math.max(0.55, Math.min(0.95, scale * ratio * 0.65));
        float hh = (float) Math.max(0.5, height);
        if (h.hitbox != null && h.hitbox.isValid()) {
            h.hitbox.setInteractionWidth(hw);
            h.hitbox.setInteractionHeight(hh);
        } else {
            Location base = loc.clone().add(0.5, 0.3, 0.5);
            Interaction spawned = w.spawn(base, Interaction.class, d -> {
                d.setPersistent(false);
                tag(d, st);
                d.setInteractionWidth(hw);
                d.setInteractionHeight(hh);
                d.setResponsive(true);
            });
            h.hitbox = spawned;
            hitboxes.put(spawned.getUniqueId(), st);
        }
    }

    private String resolveModelKey(Plant p, Strain strain, int stage) {
        if (p.dead) {
            return "plant_dead";
        }
        int clamped = Math.max(0, stage);
        if (strain != null && !strain.stageItems().isEmpty()) {
            for (int i = Math.min(clamped, strain.stageItems().size() - 1); i >= 0; i--) {
                String candidate = strain.stageItems().get(i);
                if (plugin.items().exists(candidate)) {
                    return candidate;
                }
            }
        }
        for (int i = clamped; i >= 0; i--) {
            String candidate = "plant_stage_" + i;
            if (plugin.items().exists(candidate)) {
                return candidate;
            }
        }
        return "plant_stage_0";
    }

    public double plantScale(Plant p, int stage) {
        if (p.dead) {
            return 1.0;
        }
        List<Double> scales = plugin.getConfig().getDoubleList("plant.scales");
        if (scales.isEmpty()) {
            return 1.0;
        }
        return scales.get(Math.max(0, Math.min(scales.size() - 1, stage)));
    }

    /** Visual height in blocks of the rendered plant (accounts for the 4-stage Blockbench model heights). */
    public double plantHeight(Plant p, int stage) {
        return plantHeight(p, stage, plugin.items().isItemsAdderHooked());
    }

    public double plantHeight(Plant p, int stage, boolean custom3d) {
        double scale = plantScale(p, stage);
        if (!custom3d) {
            return scale;
        }
        if (p.dead) {
            return scale * DEAD_MODEL_HEIGHT;
        }
        int idx = Math.max(0, Math.min(MODEL_HEIGHTS.length - 1, stage));
        return scale * MODEL_HEIGHTS[idx];
    }

    private void tag(Entity en, Station st) {
        en.getPersistentDataContainer().set(keyStation, PersistentDataType.STRING, st.id.toString());
    }

    public UUID stationIdOf(Entity entity) {
        String raw = entity.getPersistentDataContainer().get(keyStation, PersistentDataType.STRING);
        if (raw == null) {
            return null;
        }
        try {
            return UUID.fromString(raw);
        } catch (IllegalArgumentException ex) {
            return null;
        }
    }

    /** The pot a hitbox entity belongs to, or null. */
    public Station stationOf(Entity entity) {
        if (!(entity instanceof Interaction)) {
            return null;
        }
        Station st = hitboxes.get(entity.getUniqueId());
        if (st != null && plugin.stations().isLive(st)) {
            return st;
        }
        UUID id = stationIdOf(entity);
        if (id != null) {
            Station live = plugin.stations().get(id);
            if (live != null) {
                hitboxes.put(entity.getUniqueId(), live);
                return live;
            }
        }
        return null;
    }

    private Material soilMaterial(Plant p) {
        String name;
        if (p.water > plugin.getConfig().getDouble("soil.wet-above", 60)) {
            name = plugin.getConfig().getString("soil.wet", "MUD");
        } else if (p.water > plugin.getConfig().getDouble("soil.ok-above", 25)) {
            name = plugin.getConfig().getString("soil.ok", "DIRT");
        } else {
            name = plugin.getConfig().getString("soil.dry", "COARSE_DIRT");
        }
        Material m = Material.matchMaterial(name);
        return m == null ? Material.DIRT : m;
    }

    private boolean valid(Holder h) {
        if (h.soil == null || !h.soil.isValid() || h.hitbox == null || !h.hitbox.isValid()) {
            return false;
        }
        int expected = h.custom3d ? 1 : 2;
        if (h.plants.size() != expected) {
            return false;
        }
        for (ItemDisplay id : h.plants) {
            if (id == null || !id.isValid()) {
                return false;
            }
        }
        return true;
    }

    public void remove(Station st) {
        Holder h = displays.remove(st.id);
        if (h == null) {
            return;
        }
        if (h.hitbox != null) {
            hitboxes.remove(h.hitbox.getUniqueId());
            if (h.hitbox.isValid()) {
                h.hitbox.remove();
            }
        }
        if (h.soil != null && h.soil.isValid()) {
            h.soil.remove();
        }
        for (ItemDisplay id : h.plants) {
            if (id != null && id.isValid()) {
                id.remove();
            }
        }
    }

    public void removeAll() {
        for (Holder h : displays.values()) {
            if (h.soil != null && h.soil.isValid()) {
                h.soil.remove();
            }
            for (ItemDisplay id : h.plants) {
                if (id != null && id.isValid()) {
                    id.remove();
                }
            }
            if (h.hitbox != null && h.hitbox.isValid()) {
                h.hitbox.remove();
            }
        }
        displays.clear();
        hitboxes.clear();
        for (World w : Bukkit.getWorlds()) {
            for (Chunk c : w.getLoadedChunks()) {
                cleanupOrphans(c);
            }
        }
    }
}
