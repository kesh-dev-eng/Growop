# GrowOps

Paper plugin (Minecraft 26.1.2) for growing, processing and hiding crops, with optional ItemsAdder item textures.

## Build
Push to GitHub: the included workflow builds `GrowOps-1.0.0.jar` (Actions -> Artifacts).
Local: `gradle build` with Java 25.

## Plants & Visuals
- Plants grow inside **Grow Pots** using **vanilla Minecraft saplings and plants** (`POTTED_OAK_SAPLING` -> `POTTED_SPRUCE_SAPLING` -> `POTTED_FERN` -> `POTTED_AZALEA_BUSH` -> `POTTED_FLOWERING_AZALEA_BUSH`, and `POTTED_DEAD_BUSH` when withered).
- No 3D display entities or custom plant models are used, so pots break cleanly and stay bug-free across server restarts.
- Customize the stage blocks in `config.yml` under `plant.stage-blocks` (or per strain in `strains.yml` with `stage-blocks:`).

## ItemsAdder (optional custom item textures)
1. Copy `itemsadder/growops/` into `plugins/ItemsAdder/contents/growops/`
2. Run `/iazip` (or `/iareload`) and restart.
3. Replace any PNG in `textures/item/` with your own art (same file name).
4. In `plugins/GrowOps/items.yml`, each item maps to an `itemsadder:` id and a vanilla `material:` fallback. Set `itemsadder: ""` on any item to use pure vanilla textures instead.

## Strains and effects
| Strain | Effects when smoked |
|---|---|
| Blue Dream | Night Vision, Slow Falling, Regeneration |
| Bubba Kush | Resistance, Slowness, Saturation |
| Super Lemon Haze | Speed, Haste, Jump Boost |
| Azure Haze | Water Breathing, Dolphin's Grace, Night Vision |
| Whitethorn Rose | Regeneration, Absorption, Health Boost |
| OG Kush | Strength, Resistance, Hunger |
| Panama Red | Fire Resistance, Strength, Speed |
| Purple Haze | Levitation, Night Vision, Nausea |
| Ghost Train Haze | Invisibility, Speed II, Night Vision |
| Pineapple Express | Luck, Haste, Jump Boost |

Edit effects in `strains.yml` (`effects: ["SPEED:2", "NIGHT_VISION"]`), timings in `config.yml` under `joint:`.

## Lighting a joint
Hold a Joint and right-click. You need a **Lighter** (`/growops give lighter`) or vanilla flint and steel in your inventory.
The joint changes to a lit joint in your hand while you smoke, then you get the strain's effects. Right-click a lit joint again to put it out. Higher quality = longer effects.
Levitation is capped at 6 s and followed by Slow Falling so nobody falls to their death.

## Updating from an earlier version
Delete `plugins/GrowOps/strains.yml`, `plugins/GrowOps/items.yml`, and `plugins/GrowOps/config.yml` so the updated configs are generated, and replace the ItemsAdder `growops` folder if you use ItemsAdder. Existing planted pots in `data.yml` will automatically update to Minecraft potted saplings/plants on startup.

## Gameplay
- Place Pot / Tent / Auto-Waterer / Processing Table / Press / Lockup by right-clicking a block with the item.
- Plant seeds in a Grow Pot, water with the Watering Can (refill by right-clicking water), and look at any pot or station for live action-bar status (`/growops hud` toggles it).
- Fertilizer: only while growth is under 30%, once per plant. Pests: cure with Pesticide Spray.
- Harvest ready plants (sparkles in strain colour). Buds carry strain + quality through bag / grind / roll / press.
- Lockup: sneak + right-click. Add crew with `/growops lockup add <player>`.
- Grow-ops: `/growops op create lab1`, then look at blocks: `door1`/`door2` (opposite corners of the container door), `switch`, `light` (redstone lamps), `perm <permission>` for job restriction (LuckPerms).
- Permanent lab stations: `/growops fixed pot` (cannot be broken by players).
- `/growops give <item> [amount] [player] [strain]` (strain for bud, weed_bag, ground, joint, brick).
