import json
import math
import re
import sqlite3
import time


class SaveDataError(ValueError):
    pass


def friendly_item_name(template_id: str) -> str:
    spaced = template_id.replace("_", " ").replace("-", " ")
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", spaced)
    spaced = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", spaced)
    return " ".join(spaced.split())


def get_item_durability(stats_text: str) -> tuple[float, float] | None:
    data = _parse_item_stats(stats_text)
    stats = data.get("FItemStackAndDurabilityStats")
    if not isinstance(stats, list) or len(stats) < 2 or not isinstance(stats[1], dict):
        return None

    values = stats[1]
    current = values.get("CurrentDurability")
    maximum = values.get("DecayedMaxDurability", values.get("MaxDurability"))
    if current is None or maximum is None:
        return None

    current_value = _as_finite_float(current, "Current durability")
    maximum_value = _as_finite_float(maximum, "Maximum durability")
    if current_value < 0 or maximum_value < 0 or current_value > maximum_value:
        raise SaveDataError("The item's durability values are outside the valid range.")
    return current_value, maximum_value


def update_item_durability(stats_text: str, current: float) -> str:
    data = _parse_item_stats(stats_text)
    durability = get_item_durability(stats_text)
    if durability is None:
        raise SaveDataError("This item does not contain editable durability values.")

    current_value = _as_finite_float(current, "Current durability")
    if current_value < 0 or current_value > durability[1]:
        raise SaveDataError(
            f"Current durability must be between 0 and {durability[1]:g}."
        )

    stats = data["FItemStackAndDurabilityStats"]
    stats[1]["CurrentDurability"] = current_value
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def set_faction_reputation(
    connection: sqlite3.Connection,
    actor_id: int,
    faction_id: int,
    amount: int,
) -> None:
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise SaveDataError("Faction reputation must be an integer.")
    if amount < -2_147_483_648 or amount > 2_147_483_647:
        raise SaveDataError("Faction reputation is outside the supported integer range.")

    connection.execute(
        """
        INSERT INTO player_faction_reputation (actor_id, faction_id, reputation_amount)
        VALUES (?, ?, ?)
        ON CONFLICT(actor_id, faction_id)
        DO UPDATE SET reputation_amount = excluded.reputation_amount
        """,
        (actor_id, faction_id, amount),
    )


def set_building_unlock(
    connection: sqlite3.Connection,
    character_id: int,
    unlock_type: str,
    name: str,
    unlocked: bool,
) -> None:
    tables = {
        "building_set": ("building_progression_learned_building_sets", "learned_building_set"),
        "buildable_piece": ("building_progression_new_buildable_pieces", "new_buildable_piece"),
    }
    if unlock_type not in tables:
        raise SaveDataError(f"Unsupported progression type: {unlock_type}.")
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 256
        or any(ord(character) < 32 or ord(character) == 127 for character in name)
    ):
        raise SaveDataError(
            "Progression ID must be non-empty, under 257 characters, and contain no control characters."
        )
    if not isinstance(unlocked, bool):
        raise SaveDataError("Unlock state must be true or false.")

    table, column = tables[unlock_type]
    if unlocked:
        connection.execute(
            f'INSERT OR IGNORE INTO "{table}" (character_id, "{column}") VALUES (?, ?)',
            (character_id, name),
        )
    else:
        connection.execute(
            f'DELETE FROM "{table}" WHERE character_id = ? AND "{column}" = ?',
            (character_id, name),
        )


def list_editable_inventories(
    connection: sqlite3.Connection,
    pawn_id: int,
    player_id: int | None,
) -> list[tuple]:
    return connection.execute(
        """
        WITH player_base_entities AS (
            SELECT DISTINCT entity.entity_id
            FROM actor_fgl_entities AS entity
            JOIN permission_actor_rank AS rank
              ON rank.permission_actor_id = entity.actor_id
            WHERE rank.player_id = ? AND rank.rank >= 1
        )
        SELECT DISTINCT
            inventory.id,
            inventory.inventory_type,
            inventory.max_item_count,
            inventory.max_item_volume,
            CASE
                WHEN inventory.actor_id = ? THEN 'Character'
                WHEN base.id IS NOT NULL THEN 'Base'
                ELSE 'Vehicle'
            END AS category,
            CASE
                WHEN inventory.actor_id = ? THEN 'Player character'
                WHEN base.id IS NOT NULL THEN COALESCE(base.building_type, 'Base storage')
                ELSE 'Vehicle ' || vehicle.id || ' / ' || COALESCE(module.template_id, 'cargo')
            END AS owner
        FROM inventories AS inventory
        LEFT JOIN placeables AS base
          ON base.id = inventory.actor_id
         AND base.owner_entity_id IN (SELECT entity_id FROM player_base_entities)
        LEFT JOIN vehicle_module_inventories AS vehicle_inventory
          ON vehicle_inventory.inventory_id = inventory.id
        LEFT JOIN vehicle_modules AS module
          ON module.id = inventory.vehicle_module_id
        LEFT JOIN vehicles AS vehicle
          ON vehicle.id = module.vehicle_id
        WHERE inventory.actor_id = ?
           OR base.id IS NOT NULL
           OR (
                vehicle_inventory.inventory_id IS NOT NULL
                AND vehicle.id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM permission_actor_rank AS vehicle_rank
                    WHERE vehicle_rank.permission_actor_id = vehicle.id
                      AND vehicle_rank.player_id = ?
                      AND vehicle_rank.rank >= 1
                )
           )
        ORDER BY category, inventory.id
        """,
        (player_id, pawn_id, pawn_id, pawn_id, player_id),
    ).fetchall()


def list_owned_base_structures(
    connection: sqlite3.Connection,
    player_id: int,
) -> list[tuple]:
    return connection.execute(
        """
        WITH player_base_entities AS (
            SELECT DISTINCT entity.entity_id
            FROM actor_fgl_entities AS entity
            JOIN permission_actor_rank AS rank
              ON rank.permission_actor_id = entity.actor_id
            WHERE rank.player_id = ? AND rank.rank >= 1
        )
        SELECT 'Building piece', building.building_id, building.instance_id,
               building.building_type, building.health, building.sand_buildup
        FROM building_instances AS building
        WHERE building.owner_entity_id IN (SELECT entity_id FROM player_base_entities)
        UNION ALL
        SELECT 'Placeable', placeable.id, 0, placeable.building_type,
               placeable.health, NULL
        FROM placeables AS placeable
        WHERE placeable.owner_entity_id IN (SELECT entity_id FROM player_base_entities)
        ORDER BY 1, 4, 2, 3
        """,
        (player_id,),
    ).fetchall()


def list_owned_vehicles(
    connection: sqlite3.Connection,
    player_state_id: int,
    player_id: int,
) -> list[tuple]:
    return connection.execute(
        """
        SELECT vehicle.id, actor.class, actor.map,
               COUNT(module.id), GROUP_CONCAT(module.template_id, ', ')
        FROM vehicles AS vehicle
        JOIN actors AS actor ON actor.id = vehicle.id
        LEFT JOIN vehicle_modules AS module ON module.vehicle_id = vehicle.id
        WHERE EXISTS (
            SELECT 1 FROM permission_actor_rank AS rank
            WHERE rank.permission_actor_id = vehicle.id
              AND rank.player_id = ? AND rank.rank >= 1
        ) OR EXISTS (
            SELECT 1 FROM recovered_vehicles AS recovered
            WHERE recovered.vehicle_id = vehicle.id
              AND recovered.character_id = ?
        ) OR EXISTS (
            SELECT 1 FROM backup_vehicles AS backup
            WHERE backup.vehicle_id = vehicle.id
              AND backup.character_id = ?
        )
        GROUP BY vehicle.id
        ORDER BY vehicle.id
        """,
        (player_id, player_state_id, player_state_id),
    ).fetchall()


def set_structure_health(
    connection: sqlite3.Connection,
    player_id: int,
    structure_kind: str,
    building_id: int,
    instance_id: int,
    health: float,
) -> None:
    if structure_kind not in {"Building piece", "Placeable"}:
        raise SaveDataError(f"Unsupported structure type: {structure_kind}.")
    health_value = _as_finite_float(health, "Health")
    if health_value < 0 or health_value > 100_000_000:
        raise SaveDataError("Health must be between 0 and 100,000,000.")
    owned_keys = {
        (row[0], row[1], row[2])
        for row in list_owned_base_structures(connection, player_id)
    }
    if (structure_kind, building_id, instance_id) not in owned_keys:
        raise SaveDataError("The selected structure is not part of the player's base.")

    if structure_kind == "Building piece":
        cursor = connection.execute(
            "UPDATE building_instances SET health = ? WHERE building_id = ? AND instance_id = ?",
            (health_value, building_id, instance_id),
        )
    else:
        cursor = connection.execute(
            "UPDATE placeables SET health = ? WHERE id = ? AND health IS NOT NULL",
            (health_value, building_id),
        )
    if cursor.rowcount != 1:
        raise SaveDataError("The selected base structure could not be updated.")


def add_inventory_item(
    connection: sqlite3.Connection,
    pawn_id: int,
    player_id: int | None,
    inventory_id: int,
    template_id: str,
    quantity: int,
) -> int:
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise SaveDataError("Item quantity must be a positive integer.")
    if quantity > 2_147_483_647:
        raise SaveDataError("Item quantity exceeds the supported limit.")

    editable = {
        row[0]: row
        for row in list_editable_inventories(connection, pawn_id, player_id)
    }
    inventory = editable.get(inventory_id)
    if inventory is None:
        raise SaveDataError("Choose a character, owned base, or owned vehicle inventory.")
    if inventory[2] is None:
        raise SaveDataError("This inventory has no known item capacity.")
    item_count = connection.execute(
        "SELECT COUNT(*) FROM items WHERE inventory_id = ?",
        (inventory_id,),
    ).fetchone()[0]
    if inventory[2] >= 0 and item_count >= inventory[2]:
        raise SaveDataError("The selected inventory is already at its item-count limit.")

    source = connection.execute(
        """
        SELECT candidate.stats, candidate.quality_level, candidate.volume_override
        FROM items AS candidate
        WHERE candidate.template_id = ?
          AND NOT EXISTS (
              SELECT 1 FROM inventories AS nested WHERE nested.item_id = candidate.id
          )
        ORDER BY candidate.id
        LIMIT 1
        """,
        (template_id,),
    ).fetchone()
    if source is None:
        raise SaveDataError(
            "That item template is not available in this save or is a container item."
        )
    _parse_item_stats(source[0])

    sequence = connection.execute(
        "SELECT rowid, next_id FROM items_id_sequencer ORDER BY rowid LIMIT 1"
    ).fetchone()
    if sequence is None:
        raise SaveDataError("The save is missing its item ID sequence.")
    next_id = max(
        int(sequence[1]),
        int(connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM items").fetchone()[0]),
    )
    position = connection.execute(
        "SELECT COALESCE(MAX(position_index), -1) + 1 FROM items WHERE inventory_id = ?",
        (inventory_id,),
    ).fetchone()[0]
    connection.execute(
        """
        INSERT INTO items (
            id, inventory_id, stack_size, position_index, template_id, is_new,
            acquisition_time, stats, quality_level, volume_override
        ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
        """,
        (
            next_id,
            inventory_id,
            quantity,
            position,
            template_id,
            int(time.time()),
            source[0],
            source[1],
            source[2],
        ),
    )
    connection.execute(
        "UPDATE items_id_sequencer SET next_id = ? WHERE rowid = ?",
        (next_id + 1, sequence[0]),
    )
    return next_id


def remove_inventory_item(
    connection: sqlite3.Connection,
    pawn_id: int,
    player_id: int | None,
    inventory_id: int,
    item_id: int,
) -> None:
    if inventory_id not in {
        row[0] for row in list_editable_inventories(connection, pawn_id, player_id)
    }:
        raise SaveDataError("Choose a character, owned base, or owned vehicle inventory.")

    item = connection.execute(
        "SELECT id FROM items WHERE id = ? AND inventory_id = ?",
        (item_id, inventory_id),
    ).fetchone()
    if item is None:
        raise SaveDataError("The selected item is not in this inventory.")
    if connection.execute(
        "SELECT 1 FROM inventories WHERE item_id = ? LIMIT 1",
        (item_id,),
    ).fetchone():
        raise SaveDataError("Container items cannot be removed by this prototype.")
    connection.execute("DELETE FROM items WHERE id = ?", (item_id,))


def _parse_item_stats(stats_text: str) -> dict:
    try:
        data = json.loads(stats_text)
    except (TypeError, json.JSONDecodeError) as error:
        raise SaveDataError(f"Item stats are not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise SaveDataError("Item stats must be a JSON object.")
    return data


def _as_finite_float(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise SaveDataError(f"{label} must be a number.")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise SaveDataError(f"{label} must be a number.") from error
    if not math.isfinite(result):
        raise SaveDataError(f"{label} must be finite.")
    return result
