import json
import math
import sqlite3
import unittest

from save_data import (
    SaveDataError,
    add_inventory_item,
    get_item_durability,
    remove_inventory_item,
    set_structure_health,
    set_building_unlock,
    set_faction_reputation,
    update_item_durability,
)


class SaveDataTests(unittest.TestCase):
    def _create_inventory_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(":memory:")
        connection.executescript(
            """
            CREATE TABLE inventories (
                id INTEGER PRIMARY KEY, actor_id INTEGER, item_id INTEGER,
                vehicle_module_id INTEGER, inventory_type INTEGER,
                max_item_count INTEGER, max_item_volume REAL
            );
            CREATE TABLE items (
                id INTEGER PRIMARY KEY, inventory_id INTEGER, stack_size INTEGER,
                position_index INTEGER, template_id TEXT, is_new INTEGER,
                acquisition_time INTEGER, stats TEXT, quality_level INTEGER,
                volume_override REAL
            );
            CREATE TABLE items_id_sequencer (next_id INTEGER);
            CREATE TABLE actor_fgl_entities (actor_id INTEGER, entity_id INTEGER);
            CREATE TABLE permission_actor_rank (
                permission_actor_id INTEGER, player_id INTEGER, rank INTEGER
            );
            CREATE TABLE placeables (
                id INTEGER, owner_entity_id INTEGER, building_type TEXT, health REAL
            );
            CREATE TABLE building_instances (
                building_id INTEGER, instance_id INTEGER, building_type TEXT,
                owner_entity_id INTEGER, health REAL, sand_buildup REAL
            );
            CREATE TABLE vehicle_module_inventories (inventory_id INTEGER);
            CREATE TABLE vehicle_modules (
                id INTEGER, vehicle_id INTEGER, template_id TEXT, stats BLOB
            );
            CREATE TABLE vehicles (id INTEGER);
            CREATE TABLE actors (id INTEGER, class TEXT, map TEXT);
            CREATE TABLE recovered_vehicles (character_id INTEGER, vehicle_id INTEGER);
            CREATE TABLE backup_vehicles (character_id INTEGER, vehicle_id INTEGER);
            INSERT INTO inventories VALUES (1, 10, NULL, NULL, 0, 3, 100.0);
            INSERT INTO inventories VALUES (2, 20, NULL, NULL, 0, 3, 100.0);
            INSERT INTO items VALUES (
                11, 1, 1, 0, 'Example_Item', 0, 0, '{}', 0, NULL
            );
            INSERT INTO items_id_sequencer VALUES (20);
            """
        )
        return connection

    def test_updates_current_durability_without_changing_other_stats(self) -> None:
        original = {
            "FItemStackAndDurabilityStats": [
                [],
                {
                    "MaxDurability": 120.0,
                    "DecayedMaxDurability": 100.0,
                    "CurrentDurability": 40.0,
                    "LastDeteriorationCause": "TestCause",
                },
            ],
            "FWeaponStats": {"Damage": 12.5},
        }

        updated_text = update_item_durability(json.dumps(original), 95.5)
        updated = json.loads(updated_text)
        self.assertEqual(get_item_durability(updated_text), (95.5, 100.0))
        self.assertEqual(updated["FWeaponStats"], original["FWeaponStats"])
        self.assertEqual(
            updated["FItemStackAndDurabilityStats"][1]["LastDeteriorationCause"],
            "TestCause",
        )

    def test_rejects_durability_outside_decayed_maximum(self) -> None:
        stats = json.dumps(
            {
                "FItemStackAndDurabilityStats": [
                    [],
                    {"DecayedMaxDurability": 75.0, "CurrentDurability": 20.0},
                ]
            }
        )
        with self.assertRaises(SaveDataError):
            update_item_durability(stats, 76)
        with self.assertRaises(SaveDataError):
            update_item_durability(stats, math.nan)

    def test_sets_and_removes_supported_building_unlock(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE building_progression_learned_building_sets "
            "(character_id INTEGER, learned_building_set TEXT, "
            "PRIMARY KEY (character_id, learned_building_set))"
        )

        set_building_unlock(connection, 1, "building_set", "AtreidesSet", True)
        self.assertEqual(
            connection.execute(
                "SELECT learned_building_set FROM building_progression_learned_building_sets"
            ).fetchall(),
            [("AtreidesSet",)],
        )
        set_building_unlock(connection, 1, "building_set", "AtreidesSet", False)
        self.assertEqual(
            connection.execute(
                "SELECT COUNT(*) FROM building_progression_learned_building_sets"
            ).fetchone(),
            (0,),
        )
        set_building_unlock(
            connection, 1, "building_set", "MTX_Leto_Chair_&_Desk_pack_Patent", True
        )
        self.assertEqual(
            connection.execute(
                "SELECT learned_building_set FROM building_progression_learned_building_sets"
            ).fetchall(),
            [("MTX_Leto_Chair_&_Desk_pack_Patent",)],
        )
        with self.assertRaises(SaveDataError):
            set_building_unlock(connection, 1, "building_set", "invalid\nid", True)
        connection.close()

    def test_upserts_faction_reputation(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE player_faction_reputation "
            "(actor_id INTEGER, faction_id INTEGER, reputation_amount INTEGER, "
            "PRIMARY KEY (actor_id, faction_id))"
        )

        set_faction_reputation(connection, 1, 2, 5)
        set_faction_reputation(connection, 1, 2, 17)
        self.assertEqual(
            connection.execute(
                "SELECT reputation_amount FROM player_faction_reputation "
                "WHERE actor_id = 1 AND faction_id = 2"
            ).fetchone(),
            (17,),
        )
        connection.close()

    def test_adds_and_removes_item_only_from_editable_inventory(self) -> None:
        connection = self._create_inventory_connection()
        item_id = add_inventory_item(connection, 10, 1, 1, "Example_Item", 2)
        self.assertEqual(item_id, 20)
        self.assertEqual(
            connection.execute(
                "SELECT stack_size, inventory_id FROM items WHERE id = ?", (item_id,)
            ).fetchone(),
            (2, 1),
        )
        self.assertEqual(
            connection.execute("SELECT next_id FROM items_id_sequencer").fetchone(),
            (21,),
        )

        remove_inventory_item(connection, 10, 1, 1, item_id)
        self.assertIsNone(
            connection.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
        )
        with self.assertRaises(SaveDataError):
            remove_inventory_item(connection, 10, 1, 2, 11)
        connection.close()

    def test_structure_health_edit_requires_owned_structure(self) -> None:
        connection = self._create_inventory_connection()
        connection.execute(
            "INSERT INTO permission_actor_rank VALUES (100, 1, 1)"
        )
        connection.execute(
            "INSERT INTO actor_fgl_entities VALUES (100, 900)"
        )
        connection.execute(
            "INSERT INTO building_instances VALUES (8, 1, 'TestPiece', 900, 50.0, 0.0)"
        )
        connection.execute(
            "INSERT INTO building_instances VALUES (9, 1, 'OtherPiece', 901, 50.0, 0.0)"
        )

        set_structure_health(connection, 1, "Building piece", 8, 1, 80)
        self.assertEqual(
            connection.execute(
                "SELECT health FROM building_instances WHERE building_id = 8"
            ).fetchone(),
            (80.0,),
        )
        with self.assertRaises(SaveDataError):
            set_structure_health(connection, 1, "Building piece", 9, 1, 80)
        connection.close()


if __name__ == "__main__":
    unittest.main()
