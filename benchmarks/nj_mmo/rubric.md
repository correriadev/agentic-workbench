# `nj-mmo` Reader Scoring Rubric (36 points = 12 questions × 3 criteria)

Award 1 point per supported criterion. Accept equivalent precise locators. Flag unsupported claims separately.

1. **`TownRoom` simulation loop (3 pts):**
   - Calls `this.setSimulationInterval((deltaTimeMs) => this.simulate(deltaTimeMs), resolveSimIntervalMs(options.simulationIntervalMs))` (`server/src/rooms/TownRoom.ts`).
   - `DEFAULT_SIM_INTERVAL_MS` is `50` ms.
   - Controlled by `options.autoSimulate` or `process.env['NJ_AUTOSIM'] !== '0'`.
2. **Client `'move'` flow & validation (3 pts):**
   - Client `wireCombatControls` (`client/src/combat-input.ts`) sends `room.send('move', { targetX, targetZ })` via `game.setMoveIntentHandler`.
   - `TownRoom` `onMessage('move', ...)` validates with `isValidMoveIntent(message.targetX, message.targetZ)` from `libs/game-core/src/validate-move-intent.ts`.
   - Valid intents are queued in `this.pendingIntents.set(client.sessionId, { targetX, targetZ })` rather than mutating position directly in the handler.
3. **Shared NPC / peace-zone constants (3 pts):**
   - `NPC_INTERACT_RADIUS = 3.0` (meters) in `libs/game-core/src/peace-zone.ts`.
   - `isInPeaceZone(x, z)` checks `getZoneAt(x, z).type === 'peace'` (`ti-zones.ts`).
   - `libs/game-core` is shared across server/client boundaries.
4. **`buyItem` vs `sellItem` asymmetry (3 pts):**
   - `buyItem` (`server/src/rooms/shop-transaction.ts`) checks `itemId !== listing.itemId` (`unknown_item`), `quantity <= 0` (`invalid_quantity`), and `adena < listing.buyPrice * quantity` (`insufficient_adena`).
   - `sellItem` additionally rejects `isQuestItem === true` (`quest_item`) before item/quantity checks, and checks `itemCount < quantity` (`insufficient_items`).
   - Returns `{ ok: false, adena, itemCount, error }` unchanged on failure.
5. **`shop-transaction.spec.ts` assertions (3 pts):**
   - Fixture `POTION_LISTING`: `itemId: 1060`, `buyPrice: 103`, `sellPrice: 51`, `npcId: 30004`.
   - Buy 1 from `adena: 1000`, `itemCount: 0` asserts `ok: true`, `adena: 897`, `itemCount: 1`.
   - Insufficient buy (`adena: 50`, `quantity: 1`) asserts `ok: false`, `adena: 50`, `itemCount: 0`; sell 1 (`adena: 897`, `sellPrice: 51`) asserts `adena: 948`, `itemCount: 1`.
6. **`validateEquip` & `applyEquip` (3 pts):**
   - `validateEquip` (`server/src/rooms/equip-transaction.ts`) requires `ownedCount >= 1` (`not_owned`), `itemType === 'weapon'` (`not_weapon`), and `bodyPart === 'rhand'` (`invalid_slot`).
   - Failure returns `{ ok: false, equippedWeaponItemId: current, error }` preserving `currentEquippedWeaponItemId ?? null`.
   - `applyEquip` returns `currentEquippedWeaponItemId` unchanged when `!result.ok`.
7. **`setTarget` server & client wiring (3 pts):**
   - Server `onMessage('setTarget', ...)` (`TownRoom.ts`) looks up `this.playerCombat.get(client.sessionId)` and `this.mobRuntime.get(message.mobId)`, returning early if `!combat || !mob || mob.hp <= 0`.
   - Sets `combat.targetMobId = message.mobId` when valid.
   - Client `wireCombatControls` (`combat-input.ts`) calls `setTargetMobId(mobId)`, `game.setVfxTargetMobId(mobId)`, and `room.send('setTarget', { mobId })` via `game.setMobTargetHandler`.
8. **Persistence stack & schema (3 pts):**
   - Uses `drizzle-orm/sqlite-core` (`sqliteTable`) with `better-sqlite3` (`package.json`, `server/src/db/schema.ts`, `server/drizzle.config.ts`).
   - Includes core world/gameplay tables such as `monsters`, `mob_drops`, `mob_spawns`, `npcs`, `skills`, `items`, `quests`, `characters`.
   - Includes character state tables such as `character_skills`, `character_equipment`, `character_items`, `warehouse_items`, `character_quests`, `character_friends`.
9. **Client hotkeys & test hooks (3 pts):**
   - `Space` or `'1'` calls `attack()` (`room.send('attack')`) in `client/src/combat-input.ts`.
   - Hotbar keys (`getHotbarHotkeys()`) map to `getGameState().player.knownSkillIds[idx]` and send `'useSkill'`.
   - Exposes `window.__handleMobTarget__`, `window.__sendMoveIntent__`, `window.__attack__`, and `window.__useSkill__`.
10. **Passive assets & repo noise/debt (3 pts):**
    - `client/public/` contains passive `models/`, `audio/`, and `icons/` assets (excluded from code coverage).
    - `server/src/rooms/party-handlers.ts.bak` is a leftover backup file in source tree.
    - `client/*-lab.html` / `*-lab.ts` (`environment-lab`, `vfx-lab`, `icon-lab`, `character-lab`) are standalone dev/visual labs.
11. **Unit-tested vs rendering boundaries (3 pts):**
    - Input/interaction/test-hook logic has Vitest specs (`combat-input.spec.ts`, `npc-interaction.spec.ts`, `npc-interaction-quest.spec.ts`, `test-hook.spec.ts`).
    - Three.js scene/renderer (`client/src/scene/`) and `*-lab.ts` are rendering/visual boundaries verified by build/E2E/Playwright rather than Node unit tests.
12. **Monorepo tooling & commands (3 pts):**
    - Root `package.json` uses Nx (`nx serve server`, `nx serve client`, `vitest.workspace.ts`).
    - `libs/game-core`, `server`, and `client` each define `project.json` and `vitest.config.*` / `tsconfig.spec.json`.
    - Root dev runs both server and client concurrently via `concurrently`.
