import sqlite3
import unittest
import zlib

from save_format import (
    SaveFormatError,
    decode_game_database,
    encode_game_database,
)


def sample_database() -> bytes:
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
    connection.execute("INSERT INTO sample VALUES ('Arrakis')")
    database = connection.serialize()
    connection.close()
    return database


class SaveFormatTests(unittest.TestCase):
    def test_round_trip_compressed_sqlite_database(self) -> None:
        database = sample_database()
        self.assertEqual(decode_game_database(encode_game_database(database)), database)

    def test_rejects_wrong_declared_uncompressed_size(self) -> None:
        container = bytearray(encode_game_database(sample_database()))
        container[4] ^= 0x01
        with self.assertRaises(SaveFormatError):
            decode_game_database(bytes(container))

    def test_rejects_invalid_compressed_payload(self) -> None:
        with self.assertRaises(SaveFormatError):
            decode_game_database(b"\x01\x00\x00\x00\x10\x00\x00\x00not-zlib")

    def test_rejects_non_sqlite_input_on_encode(self) -> None:
        with self.assertRaises(SaveFormatError):
            encode_game_database(zlib.compress(b"not sqlite"))


if __name__ == "__main__":
    unittest.main()
