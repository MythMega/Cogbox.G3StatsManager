#!/usr/bin/env python3
"""Éditeur de PlayerStorage.dat pour Gears of War 3.

Lit et écrit le fichier de profil qui contient les statistiques, rubans,
médailles, déblocages et réglages. Aucun fichier de jeu n'est inclus :
indique ton propre PlayerStorage.dat (ou une copie).

Fichier packagé :

    SHA-1 de 20 octets
    uint32 big-endian : taille décompressée
    bloc LZO1X

Le SHA-1 porte sur :

    uint64 big-endian XUID
    uint32 big-endian taille décompressée
    les octets LZO1X

Les données décompressées :

    uint32 big-endian : nombre d'entrées
    entrées, chacune :
        0x00 + 6 octets (bloc nul / remplissage), ou
        octet inconnu + uint32 ID + octet type, puis
        type 1 (int)   : int32 + octet unknown2
        type 5 (float) : float32 + octet unknown2
        type 0 (bool)  : un octet, et AUCUN unknown2 (7 octets au total)

Gears 3 écrit des entrées booléennes, mais l'éditeur Horizon les supprime
à l'enregistrement. Cet outil les conserve pour qu'un aller-retour normal
ne perde pas de données.

Format d'après le PlayerStorage.cs public de ReHorizon (domaine public).
Décompresseur et compresseur LZO1X niveau 1 : portage Python de
l'implémentation pure Go de WoozyMasta (MIT).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Union

try:
    from .gow3_i18n import tr
    from .gow3_playerstorage_ids import ID_NAMES, NAME_IDS
except ImportError:  # exécution directe : python src/gow3_playerstorage.py
    from gow3_i18n import tr
    from gow3_playerstorage_ids import ID_NAMES, NAME_IDS

VERSION = "1.0.0"
MAX_DECOMPRESSED = 64 * 1024 * 1024
TYPE_BOOL = 0
TYPE_INT = 1
TYPE_FLOAT = 5

_NAME_IDS_CI = {name.lower(): value for name, value in NAME_IDS.items()}


class StorageError(Exception):
    """Bad input, bad hash, or an unsupported value."""


class LzoError(StorageError):
    """Invalid or unsupported LZO1X data."""


class HashError(StorageError):
    """The packaged SHA-1 does not match the XUID/data."""


# ---------------------------------------------------------------------------
# LZO1X
# ---------------------------------------------------------------------------

_MAX_ZERO_CHUNKS = 100_000_000
_MAX_OFFSET_M2 = 0x0800
_MAX_OFFSET_M3 = 0x4000
_MAX_OFFSET_M4 = 0xBFFF


def _need(src: bytes, pos: int, count: int = 1) -> None:
    if pos < 0 or pos + count > len(src):
        raise LzoError(tr("eng.lzo_truncated_input"))


def _copy_literals(src: bytes, ip: int, dst: bytearray, op: int, count: int) -> tuple[int, int]:
    if count < 0:
        raise LzoError(tr("eng.lzo_negative_length"))
    _need(src, ip, count)
    if op + count > len(dst):
        raise LzoError(tr("eng.lzo_output_too_large"))
    dst[op : op + count] = src[ip : ip + count]
    return ip + count, op + count


def _zero_chunks(src: bytes, ip: int) -> tuple[int, int]:
    start = ip
    while ip < len(src) and src[ip] == 0:
        ip += 1
        if ip - start > _MAX_ZERO_CHUNKS:
            raise LzoError(tr("eng.lzo_excessive_length"))
    return ip - start, ip


def _copy_match(dst: bytearray, op: int, distance: int, length: int) -> int:
    if distance <= 0:
        raise LzoError(tr("eng.lzo_zero_distance"))
    match = op - distance
    if match < 0:
        raise LzoError(tr("eng.lzo_distance_before_start"))
    if op + length > len(dst):
        raise LzoError(tr("eng.lzo_output_too_large"))
    # Octet par octet volontairement : un match qui se chevauche recopie
    # ce qu'il vient d'écrire.
    for i in range(length):
        dst[op + i] = dst[match + i]
    return op + length


def lzo1x_decompress(src: bytes, output_size: int) -> bytes:
    """Decompress one LZO1X block into exactly output_size bytes."""
    if output_size < 0 or output_size > MAX_DECOMPRESSED:
        raise LzoError(tr("eng.lzo_output_size_refused"))
    if len(src) < 3:
        raise LzoError(tr("eng.lzo_input_too_short"))

    dst = bytearray(output_size)
    ip = 0
    op = 0
    state = 0

    # Premier jeton : long bloc littéral, bloc court, ou jeton de match normal.
    first = src[0]
    ip = 1
    have_token = False
    if first >= 22:
        count = first - 17
        ip, op = _copy_literals(src, ip, dst, op, count)
        state = 4
    elif first >= 18:
        count = first - 17
        ip, op = _copy_literals(src, ip, dst, op, count)
        state = count
    else:
        have_token = True
        token = first

    while True:
        if not have_token:
            _need(src, ip)
            token = src[ip]
            ip += 1
        have_token = False

        if token >= 64:  # M2: 3..8 bytes, distance <= 2048
            _need(src, ip)
            b = src[ip]
            ip += 1
            distance = (b << 3) + ((token >> 2) & 7) + 1
            length = (token >> 5) + 1
            next_state = token & 3

        elif token >= 32:  # M3: 3..33 bytes, distance <= 0x4000
            length = (token & 31) + 2
            if length == 2:
                ext, ip = _zero_chunks(src, ip)
                _need(src, ip)
                tail = src[ip]
                ip += 1
                length += ext * 255 + 31 + tail
            _need(src, ip, 2)
            v16 = src[ip] | (src[ip + 1] << 8)
            ip += 2
            distance = (v16 >> 2) + 1
            next_state = v16 & 3

        elif token >= 16:  # M4: 3..9+ bytes, distance <= 0xBFFF
            length = (token & 7) + 2
            if length == 2:
                ext, ip = _zero_chunks(src, ip)
                _need(src, ip)
                tail = src[ip]
                ip += 1
                length += ext * 255 + 7 + tail
            _need(src, ip, 2)
            v16 = src[ip] | (src[ip + 1] << 8)
            ip += 2
            base_distance = ((token & 8) << 11) + (v16 >> 2)
            if base_distance == 0:
                if length != 3:
                    raise LzoError(tr("eng.lzo_bad_end_marker"))
                break
            distance = base_distance + 0x4000
            next_state = v16 & 3

        else:  # literal run, or the special short-match form
            if state == 0:
                length = token + 3
                if length == 3:
                    ext, ip = _zero_chunks(src, ip)
                    _need(src, ip)
                    tail = src[ip]
                    ip += 1
                    length += ext * 255 + 15 + tail
                ip, op = _copy_literals(src, ip, dst, op, length)
                _need(src, ip)
                state = 4
                have_token = True
                token = src[ip]
                ip += 1
                continue

            _need(src, ip)
            tail = src[ip]
            ip += 1
            next_state = token & 3
            if state != 4:
                distance = (token >> 2) + (tail << 2) + 1
                length = 2
            else:
                distance = 0x800 + 1 + (token >> 2) + (tail << 2)
                length = 3

        op = _copy_match(dst, op, distance, length)
        if next_state:
            ip, op = _copy_literals(src, ip, dst, op, next_state)
        state = next_state

    if op != output_size:
        raise LzoError(tr("eng.lzo_size_mismatch", produced=op, expected=output_size))
    return bytes(dst)


def _opcode(value: int) -> int:
    return value & 0xFF


def _append_multiple(out: bytearray, count: int) -> None:
    while count > 255:
        out.append(0)
        count -= 255
    out.append(_opcode(count))


def _append_literal(out: bytearray, lit: bytes) -> None:
    count = len(lit)
    if not count:
        return
    if len(out) == 0 and count <= 238:
        out.append(_opcode(17 + count))
    elif count <= 3:
        out[-2] |= _opcode(count)
    elif count <= 18:
        out.append(_opcode(count - 3))
    else:
        out.append(0)
        _append_multiple(out, count - 18)
    out.extend(lit)


def _fast_match_len(data: bytes, left: int, right: int) -> int:
    start = right
    n = len(data)
    while left + 8 <= n and right + 8 <= n:
        lw = int.from_bytes(data[left : left + 8], "little")
        rw = int.from_bytes(data[right : right + 8], "little")
        diff = lw ^ rw
        if diff:
            return right - start + ((diff & -diff).bit_length() - 1) // 8
        left += 8
        right += 8
    while right < n and data[left] == data[right]:
        left += 1
        right += 1
    return right - start


def _find_candidate(table: list[int], data: bytes, pos: int, index: int) -> tuple[int, int]:
    match = table[index] - 1
    if match < 0:
        return -1, 0
    if pos == match or pos - match > _MAX_OFFSET_M4:
        return -1, 0
    distance = pos - match
    if distance <= _MAX_OFFSET_M2 or data[match + 3] == data[pos + 3]:
        return match, distance
    return -1, 0


def _compress_core(out: bytearray, data: bytes) -> int:
    n = len(data)
    limit = n - 8 - 5
    table = [-1] * (1 << 14)
    literal_start = 0
    pos = 4

    while True:
        key = data[pos + 3]
        key = (key << 6) ^ data[pos + 2]
        key = (key << 5) ^ data[pos + 1]
        key = (key << 5) ^ data[pos]
        index = ((0x21 * key) >> 5) & 0x3FFF

        matched = False
        for attempt in (0, 1):
            match, distance = _find_candidate(table, data, pos, index)
            if (
                match >= 0
                and data[match] == data[pos]
                and data[match + 1] == data[pos + 1]
                and data[match + 2] == data[pos + 2]
            ):
                table[index] = pos + 1
                if pos != literal_start:
                    _append_literal(out, data[literal_start:pos])
                    literal_start = pos

                pos += 3
                i = 3
                while i < 9:
                    pos += 1
                    if data[match + i] != data[pos - 1]:
                        break
                    i += 1

                if i < 9:
                    pos -= 1
                    match_len = pos - literal_start
                    if distance <= _MAX_OFFSET_M2:
                        distance -= 1
                        out.append(_opcode(((match_len - 1) << 5) | ((distance & 7) << 2)))
                        out.append(_opcode(distance >> 3))
                    elif distance <= _MAX_OFFSET_M3:
                        distance -= 1
                        out.append(_opcode(32 | (match_len - 2)))
                        out.append(_opcode((distance & 63) << 2))
                        out.append(_opcode(distance >> 6))
                    else:
                        distance -= 0x4000
                        out.append(
                            _opcode(16 | ((distance & 0x4000) >> 11) | (match_len - 2))
                        )
                        out.append(_opcode((distance & 63) << 2))
                        out.append(_opcode(distance >> 6))
                else:
                    pos += _fast_match_len(data, match + 9, pos)
                    match_len = pos - literal_start
                    if distance <= _MAX_OFFSET_M3:
                        distance -= 1
                        if match_len <= 33:
                            out.append(_opcode(32 | (match_len - 2)))
                        else:
                            out.append(32)
                            _append_multiple(out, match_len - 33)
                    else:
                        distance -= 0x4000
                        if match_len <= 9:
                            out.append(
                                _opcode(16 | ((distance & 0x4000) >> 11) | (match_len - 2))
                            )
                        else:
                            out.append(_opcode(16 | ((distance & 0x4000) >> 11)))
                            _append_multiple(out, match_len - 9)
                    out.append(_opcode((distance & 63) << 2))
                    out.append(_opcode(distance >> 6))

                literal_start = pos
                matched = True
                break

            if attempt == 0:
                index = (index & 0x7FF) ^ (0x201F)

        if matched:
            if pos >= limit:
                break
            continue

        table[index] = pos + 1
        pos += 1 + ((pos - literal_start) >> 5)
        if pos >= limit:
            break

    return n - literal_start


def lzo1x_compress(data: bytes) -> bytes:
    """Compress one block with the LZO1X-1 fast parser."""
    out = bytearray()
    tail_size = len(data)
    if tail_size <= 238:
        # Un premier bloc littéral peut contenir jusqu'à 238 octets ; cela évite
        # les cas limites des petites entrées et reste un bloc LZO1X valide.
        pass
    else:
        tail_size = _compress_core(out, data)

    if tail_size:
        _append_literal(out, data[len(data) - tail_size :])
    out.extend((0x11, 0x00, 0x00))
    return bytes(out)


# ---------------------------------------------------------------------------
# PlayerStorage
# ---------------------------------------------------------------------------


@dataclass
class NullItem:
    raw: bytes


@dataclass
class BoolItem:
    id: int
    unknown: int
    value: bool
    raw: bytes

    @property
    def dtype(self) -> int:
        return TYPE_BOOL


@dataclass
class Entry:
    id: int
    dtype: int
    value: Union[int, float]
    unknown: int
    unknown2: int


Item = Union[NullItem, BoolItem, Entry]


@dataclass
class Storage:
    items: list[Item] = field(default_factory=list)
    trailer: bytes = b""
    packaged: bool = False
    xuid: int | None = None
    compressed: bytes | None = None

    def entries(self) -> Iterable[Entry]:
        return (item for item in self.items if isinstance(item, Entry))

    def find(self, entry_id: int) -> Entry | None:
        for item in self.items:
            if isinstance(item, Entry) and item.id == entry_id:
                return item
        return None

    def find_all(self, entry_id: int) -> list[Entry]:
        return [item for item in self.items if isinstance(item, Entry) and item.id == entry_id]

    def to_raw(self) -> bytes:
        out = bytearray(len(self.items).to_bytes(4, "big"))
        for item in self.items:
            if isinstance(item, NullItem):
                out.extend(item.raw)
            elif isinstance(item, BoolItem):
                # Préserver les entrées booléennes exactement (7 octets, valeur comprise).
                out.extend(item.raw)
            elif item.dtype == TYPE_INT:
                out.append(item.unknown)
                out.extend(int(item.id).to_bytes(4, "big"))
                out.append(TYPE_INT)
                out.extend((int(item.value) & 0xFFFFFFFF).to_bytes(4, "big"))
                out.append(item.unknown2)
            elif item.dtype == TYPE_FLOAT:
                out.append(item.unknown)
                out.extend(int(item.id).to_bytes(4, "big"))
                out.append(TYPE_FLOAT)
                out.extend(struct.pack(">f", float(item.value)))
                out.append(item.unknown2)
            else:
                raise StorageError(tr("eng.unknown_type", dtype=item.dtype))
        out.extend(self.trailer)
        return bytes(out)

    def to_packaged(self, xuid: int | None = None) -> bytes:
        xuid = xuid if xuid is not None else self.xuid
        if xuid is None:
            raise StorageError(tr("eng.xuid_required"))
        xuid = int(xuid)
        if not 0 <= xuid <= 0xFFFFFFFFFFFFFFFF:
            raise StorageError(tr("eng.xuid_out_of_range"))
        raw = self.to_raw()
        compressed = lzo1x_compress(raw)
        digest = hashlib.sha1(
            int(xuid).to_bytes(8, "big")
            + len(raw).to_bytes(4, "big")
            + compressed
        ).digest()
        return digest + len(raw).to_bytes(4, "big") + compressed


def parse_raw(data: bytes) -> Storage:
    if len(data) < 4:
        raise StorageError(tr("eng.file_too_short"))
    count = int.from_bytes(data[:4], "big")
    if count > len(data) // 6 + 1 or count > 1_000_000:
        raise StorageError(tr("eng.implausible_count", count=count))

    items: list[Item] = []
    pos = 4
    for index in range(count):
        if pos >= len(data):
            raise StorageError(tr("eng.entry_truncated", index=index))
        unknown = data[pos]
        if unknown == 0:
            if pos + 7 > len(data):
                raise StorageError(tr("eng.null_block_truncated", index=index))
            items.append(NullItem(data[pos : pos + 7]))
            pos += 7
            continue
        if pos + 6 > len(data):
            raise StorageError(tr("eng.entry_truncated", index=index))
        entry_id = int.from_bytes(data[pos + 1 : pos + 5], "big")
        dtype = data[pos + 5]
        if dtype == TYPE_BOOL:
            if pos + 7 > len(data):
                raise StorageError(tr("eng.bool_truncated", id=entry_id))
            items.append(
                BoolItem(entry_id, unknown, bool(data[pos + 6]), data[pos : pos + 7])
            )
            pos += 7
            continue
        if pos + 11 > len(data):
            raise StorageError(tr("eng.entry_id_truncated", id=entry_id))
        if dtype == TYPE_INT:
            value = int.from_bytes(data[pos + 6 : pos + 10], "big", signed=True)
        elif dtype == TYPE_FLOAT:
            value = struct.unpack(">f", data[pos + 6 : pos + 10])[0]
        else:
            raise StorageError(
                tr("eng.unknown_type_for_id", dtype=dtype, id=entry_id)
            )
        items.append(Entry(entry_id, dtype, value, unknown, data[pos + 10]))
        pos += 11

    return Storage(items=items, trailer=data[pos:])


def parse_packaged(data: bytes, xuid: int | None) -> Storage:
    if len(data) < 0x18:
        raise StorageError(tr("eng.compressed_too_short"))
    digest = data[:20]
    size = int.from_bytes(data[20:24], "big")
    if size > MAX_DECOMPRESSED:
        raise StorageError(tr("eng.decompressed_size_refused", size=size))
    compressed = data[24:]
    # Décompresser et analyser avant de vérifier le hash : un fichier brut
    # (non packagé) est alors rejeté ici et peut encore être lu comme brut,
    # tandis qu'un vrai fichier packagé avec un mauvais XUID échoue sur le
    # hash au lieu d'être pris pour un fichier brut.
    raw = lzo1x_decompress(compressed, size)
    storage = parse_raw(raw)
    if xuid is not None:
        expected = hashlib.sha1(
            int(xuid).to_bytes(8, "big") + size.to_bytes(4, "big") + compressed
        ).digest()
        if digest != expected:
            raise HashError(tr("eng.hash_mismatch"))
    else:
        warn("SHA-1 non vérifié (ajoute --xuid pour le contrôler)")
    storage.packaged = True
    storage.xuid = xuid
    storage.compressed = compressed
    return storage


def load_storage(path: str, fmt: str, xuid: int | None) -> Storage:
    data = Path(path).read_bytes()
    if fmt == "raw":
        return parse_raw(data)
    if fmt == "packaged":
        return parse_packaged(data, xuid)

    packaged_error: Exception | None = None
    if len(data) >= 0x18:
        try:
            return parse_packaged(data, xuid)
        except HashError:
            raise
        except (StorageError, LzoError) as exc:
            packaged_error = exc
    try:
        return parse_raw(data)
    except StorageError:
        if packaged_error:
            raise packaged_error
        raise


def resolve_id(token: str) -> int:
    text = token.strip()
    try:
        return int(text, 0)
    except ValueError:
        pass
    found = _NAME_IDS_CI.get(text.lower())
    if found is None:
        raise StorageError(tr("eng.unknown_id", token=token))
    return found


def type_name(dtype: int) -> str:
    return {TYPE_BOOL: "bool", TYPE_INT: "int", TYPE_FLOAT: "float"}.get(dtype, f"?{dtype:02X}")


def names_for(entry_id: int) -> str:
    return " / ".join(ID_NAMES.get(entry_id, ())) or "?"


def warn(message: str) -> None:
    print(f"attention: {message}", file=sys.stderr)


def write_storage(storage: Storage, path: str, args: argparse.Namespace) -> Path:
    out = Path(args.out) if args.out else Path(path + ".edited")
    if args.in_place:
        out = Path(path)
    fmt = args.format
    if fmt == "auto":
        fmt = "packaged" if storage.packaged else "raw"

    if fmt == "packaged":
        data = storage.to_packaged(args.xuid if args.xuid is not None else storage.xuid)
    else:
        data = storage.to_raw()

    out.write_bytes(data)
    return out


def cmd_list(args: argparse.Namespace) -> None:
    storage = load_storage(args.file, args.format, args.xuid)
    if args.json:
        print(json.dumps(dump_data(storage), indent=2))
        return

    if not storage.packaged and storage.trailer:
        warn(f"{len(storage.trailer)} octet(s) de fin conservé(s) tel quel")
    print(f"{'ID':>8}  {'type':<5}  {'valeur':>12}  nom")
    print("-" * 78)
    shown = 0
    for item in sorted(
        (item for item in storage.items if not isinstance(item, NullItem)),
        key=lambda item: (item.id, item.dtype),
    ):
        if isinstance(item, BoolItem):
            value = "true" if item.value else "false"
        elif item.dtype == TYPE_FLOAT:
            value = f"{float(item.value):.6g}"
        else:
            value = str(int(item.value))
        print(f"0x{item.id:04X}  {type_name(item.dtype):<5}  {value:>12}  {names_for(item.id)}")
        shown += 1
        if args.limit and shown >= args.limit:
            break
    print(f"\n{shown} entrée(s) affichée(s), {len(storage.items)} bloc(s) au total.")


def cmd_get(args: argparse.Namespace) -> None:
    storage = load_storage(args.file, args.format, args.xuid)
    entry_id = resolve_id(args.key)
    entries = storage.find_all(entry_id)
    bools = [
        item
        for item in storage.items
        if isinstance(item, BoolItem) and item.id == entry_id
    ]
    if not entries and not bools:
        raise StorageError(f"Aucune entrée 0x{entry_id:04X} dans le fichier")
    for item in entries:
        if item.dtype == TYPE_FLOAT:
            value: object = float(item.value)
        else:
            value = int(item.value) if item.dtype == TYPE_INT else None
        print(
            json.dumps(
                {
                    "id": f"0x{entry_id:04X}",
                    "name": names_for(entry_id),
                    "type": type_name(item.dtype),
                    "value": value,
                    "unknown": item.unknown,
                    "unknown2": item.unknown2,
                }
            )
        )
    for item in bools:
        print(
            json.dumps(
                {
                    "id": f"0x{entry_id:04X}",
                    "name": names_for(entry_id),
                    "type": "bool",
                    "value": item.value,
                    "unknown": item.unknown,
                    "data": item.raw.hex(),
                }
            )
        )


def cmd_set(args: argparse.Namespace) -> None:
    storage = load_storage(args.file, args.format, args.xuid)
    entry_id = resolve_id(args.key)
    entry = storage.find(entry_id)

    if entry is None:
        if any(isinstance(item, BoolItem) and item.id == entry_id for item in storage.items):
            raise StorageError(
                f"0x{entry_id:04X} est une entrée booléenne; ce type n'est pas modifiable ici"
            )
        if not args.add:
            raise StorageError(
                f"Aucune entrée 0x{entry_id:04X}; utilise --add pour l'ajouter"
            )
        if args.type == "float" or ("." in args.value and args.type == "auto"):
            value = float(args.value)
            entry = Entry(entry_id, TYPE_FLOAT, value, 2, 0)
        else:
            entry = Entry(entry_id, TYPE_INT, int(args.value, 0), 2, 0)
        storage.items.append(entry)
        message = f"ajoutée: 0x{entry_id:04X} = {entry.value} ({type_name(entry.dtype)})"
    else:
        if entry.dtype == TYPE_FLOAT or args.type == "float":
            entry.value = float(args.value)
            entry.dtype = TYPE_FLOAT
        elif args.type == "int":
            entry.value = int(args.value, 0)
            entry.dtype = TYPE_INT
        else:
            entry.value = int(args.value, 0)
        message = f"0x{entry_id:04X} ({names_for(entry_id)}): {entry.value}"

    out = write_storage(storage, args.file, args)
    print(message)
    print(f"écrit: {out}")


def dump_data(storage: Storage) -> dict:
    items: list[dict] = []
    for item in storage.items:
        if isinstance(item, NullItem):
            items.append({"kind": "null", "data": item.raw.hex()})
        elif isinstance(item, BoolItem):
            items.append(
                {
                    "kind": "bool",
                    "id": f"0x{item.id:04X}",
                    "id_dec": item.id,
                    "names": list(ID_NAMES.get(item.id, ())),
                    "value": item.value,
                    "unknown": item.unknown,
                    "data": item.raw.hex(),
                }
            )
        else:
            items.append(
                {
                    "kind": "entry",
                    "id": f"0x{item.id:04X}",
                    "id_dec": item.id,
                    "names": list(ID_NAMES.get(item.id, ())),
                    "type": type_name(item.dtype),
                    "value": item.value,
                    "unknown": item.unknown,
                    "unknown2": item.unknown2,
                }
            )
    return {
        "format": "gow3-playerstorage-v1",
        "xuid": str(storage.xuid) if storage.xuid is not None else None,
        "packaged": storage.packaged,
        "decompressed_size": len(storage.to_raw()),
        "items": items,
    }


def cmd_dump(args: argparse.Namespace) -> None:
    storage = load_storage(args.file, args.format, args.xuid)
    data = dump_data(storage)
    text = json.dumps(data, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"écrit: {args.out}")
    else:
        print(text)


def cmd_patch(args: argparse.Namespace) -> None:
    storage = load_storage(args.file, args.format, args.xuid)
    doc = json.loads(Path(args.json).read_text(encoding="utf-8"))
    changed = 0
    for item in doc.get("items", []):
        if item.get("kind") != "entry":
            continue
        entry_id = resolve_id(str(item.get("id", item.get("id_dec", ""))))
        value = item.get("value")
        if value is None:
            continue
        entry = storage.find(entry_id)
        if entry is None:
            if any(isinstance(current, BoolItem) and current.id == entry_id for current in storage.items):
                raise StorageError(f"0x{entry_id:04X} est une entrée booléenne non modifiable")
            dtype = TYPE_FLOAT if isinstance(value, float) or item.get("type") == "float" else TYPE_INT
            storage.items.append(Entry(entry_id, dtype, value, 2, 0))
            changed += 1
            continue
        if entry.dtype == TYPE_FLOAT or item.get("type") == "float":
            dtype = TYPE_FLOAT
            new_value: Union[int, float] = float(value)
        else:
            dtype = TYPE_INT
            new_value = int(value)
        if entry.dtype == dtype and entry.value == new_value:
            continue
        entry.dtype = dtype
        entry.value = new_value
        changed += 1
    out = write_storage(storage, args.file, args)
    print(f"{changed} valeur(s) appliquée(s), écrit: {out}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gow3_playerstorage.py",
        description="Lire/écrire les stats Gears 3 dans PlayerStorage.dat.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Exemples :
  python tools/gow3_playerstorage.py list PlayerStorage.dat
  python tools/gow3_playerstorage.py list PlayerStorage.dat --json --out stats.json
  python tools/gow3_playerstorage.py get PlayerStorage.dat 0x020F
  python tools/gow3_playerstorage.py set PlayerStorage.dat 0x020F 420 --out copie.dat --xuid 2535...
  python tools/gow3_playerstorage.py dump PlayerStorage.dat --out stats.json
  python tools/gow3_playerstorage.py patch PlayerStorage.dat --json stats.json --out copie.dat --xuid 2535...

Ne réécris pas le fichier d'origine par défaut: sans --out, la sortie est
<fichier>.edited. Ajoute --in-place seulement après une sauvegarde.
""",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("file", help="PlayerStorage.dat (ou une copie)")
    common.add_argument(
        "--format",
        choices=("auto", "packaged", "raw"),
        default="auto",
        help="format d'entrée et de sortie (défaut: auto)",
    )
    common.add_argument(
        "--xuid",
        type=lambda text: int(text, 0),
        default=None,
        help="XUID Xbox Live (décimal ou 0x...) ; obligatoire pour écrire un fichier compressé",
    )

    subs = parser.add_subparsers(dest="command", required=True)

    p = subs.add_parser("list", parents=[common], help="afficher les valeurs")
    p.add_argument("--json", action="store_true", help="sortie JSON")
    p.add_argument("--limit", type=int, default=0, help="nombre maximum de lignes")
    p.set_defaults(func=cmd_list)

    p = subs.add_parser("get", parents=[common], help="lire une entrée")
    p.add_argument("key", help="ID (0x...) ou nom")
    p.set_defaults(func=cmd_get)

    p = subs.add_parser("set", parents=[common], help="modifier une entrée")
    p.add_argument("key", help="ID (0x...) ou nom")
    p.add_argument("value", help="nouvelle valeur (int ou float)")
    p.add_argument("--type", choices=("auto", "int", "float"), default="auto")
    p.add_argument("--add", action="store_true", help="ajouter l'entrée si elle manque")
    p.add_argument("--out", help="fichier de sortie (défaut: <fichier>.edited)")
    p.add_argument("--in-place", action="store_true", help="écrire dans le fichier d'origine")
    p.set_defaults(func=cmd_set)

    p = subs.add_parser("dump", parents=[common], help="exporter en JSON")
    p.add_argument("--out", help="écrire le JSON dans ce fichier")
    p.set_defaults(func=cmd_dump)

    p = subs.add_parser("patch", parents=[common], help="appliquer un dump JSON")
    p.add_argument("--json", required=True, help="fichier JSON issu de dump")
    p.add_argument("--out", help="fichier de sortie (défaut: <fichier>.edited)")
    p.add_argument("--in-place", action="store_true", help="écrire dans le fichier d'origine")
    p.set_defaults(func=cmd_patch)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Git Bash sous Windows est en UTF-8 ; évite le mojibake dans les messages français.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    if args.xuid is not None and not (0 <= args.xuid <= 0xFFFFFFFFFFFFFFFF):
        print("erreur: XUID hors de la plage 64 bits", file=sys.stderr)
        return 2
    try:
        args.func(args)
    except (StorageError, LzoError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"erreur: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
