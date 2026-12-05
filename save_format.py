import struct
import zlib


SQLITE_HEADER = b"SQLite format 3\x00"
FORMAT_VERSION = 1
HEADER_SIZE = 8
MAX_DATABASE_SIZE = 256 * 1024 * 1024


class SaveFormatError(ValueError):
    pass


def decode_game_database(container: bytes) -> bytes:
    if len(container) < HEADER_SIZE:
        raise SaveFormatError("The save database header is incomplete.")

    version, expected_size = struct.unpack("<II", container[:HEADER_SIZE])
    if version != FORMAT_VERSION:
        raise SaveFormatError(f"Unsupported save database version: {version}.")
    if expected_size == 0 or expected_size > MAX_DATABASE_SIZE:
        raise SaveFormatError("The database size in the save header is invalid.")

    try:
        decompressor = zlib.decompressobj()
        database = decompressor.decompress(container[HEADER_SIZE:], expected_size + 1)
    except zlib.error as error:
        raise SaveFormatError(f"Could not decompress the save database: {error}") from error

    if len(database) > expected_size or decompressor.unconsumed_tail:
        raise SaveFormatError("The decompressed database is larger than its declared size.")
    if not decompressor.eof or decompressor.unused_data:
        raise SaveFormatError("The compressed save database is incomplete or has trailing data.")
    if len(database) != expected_size:
        raise SaveFormatError(
            f"The save header declares {expected_size} bytes, but the database contains "
            f"{len(database)}."
        )
    if not database.startswith(SQLITE_HEADER):
        raise SaveFormatError("The decompressed save does not contain a SQLite database.")
    return database


def encode_game_database(database: bytes) -> bytes:
    if not database.startswith(SQLITE_HEADER):
        raise SaveFormatError("Cannot write a save because the data is not a SQLite database.")
    if len(database) > MAX_DATABASE_SIZE:
        raise SaveFormatError("The database exceeds the supported size limit.")
    return struct.pack("<II", FORMAT_VERSION, len(database)) + zlib.compress(database)
