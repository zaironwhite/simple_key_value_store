
"""A small append-only key-value database. Uses a linear-list index (no dict index)."""

import copy
import json
import shlex
import sys
import time
from pathlib import Path

DB_FILE = Path(__file__).with_name("data.db")


class Database:
    def __init__(self, filename=DB_FILE):
        self.filename = Path(filename)
        self.entries = []  # Each entry: [key, value, expiry_timestamp_or_None]
        self.transaction = None
        self._replay()

    def _find(self, key):
        for index, entry in enumerate(self.entries):
            if entry[0] == key:
                return index
        return -1

    def _get_entry(self, key):
        index = self._find(key)
        if index < 0:
            return None
        entry = self.entries[index]
        if entry[2] is not None and entry[2] <= time.time():
            self.entries.pop(index)
            return None
        return entry

    def _put(self, key, value, expiry=None):
        index = self._find(key)
        entry = [key, value, expiry]
        if index < 0:
            self.entries.append(entry)
        else:
            self.entries[index] = entry

    def _delete(self, key):
        index = self._find(key)
        if index < 0:
            return 0
        self.entries.pop(index)
        return 1

    def _append_record(self, operations):
        self.filename.parent.mkdir(parents=True, exist_ok=True)
        with self.filename.open("a", encoding="utf-8") as file:
            file.write(json.dumps(["BATCH", operations], separators=(",", ":")) + "\n")
            file.flush()
            import os
            os.fsync(file.fileno())

    def _replay(self):
        if not self.filename.exists():
            return
        with self.filename.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    record = json.loads(line)
                    if isinstance(record, list) and len(record) == 2 and record[0] == "BATCH":
                        for operation in record[1]:
                            self._apply(operation)
                    elif isinstance(record, list) and record:
                        self._apply(record)  # Accept a single-operation record too.
                except (ValueError, TypeError, IndexError):
                    # Ignore an incomplete/corrupt final log line.
                    continue

    def _apply(self, operation):
        command = operation[0]
        args = operation[1:]
        if command == "SET":
            self._put(args[0], args[1])
        elif command == "DEL":
            self._delete(args[0])
        elif command == "EXPIRE":
            entry = self._get_entry(args[0])
            if entry is not None:
                entry[2] = float(args[2]) if len(args) > 2 else time.time() + int(args[1])
        elif command == "HSET":
            entry = self._get_entry(args[0])
            if entry is None or not (isinstance(entry[1], list) and entry[1] and entry[1][0] == "HASH"):
                value = ["HASH", []]
                self._put(args[0], value)
                entry = self._get_entry(args[0])
            fields = entry[1][1]
            for pair in fields:
                if pair[0] == args[1]:
                    pair[1] = args[2]
                    return
            fields.append([args[1], args[2]])
        elif command in ("LPUSH", "RPUSH"):
            entry = self._get_entry(args[0])
            if entry is None or not (isinstance(entry[1], list) and entry[1] and entry[1][0] == "LIST"):
                self._put(args[0], ["LIST", []])
                entry = self._get_entry(args[0])
            if command == "LPUSH":
                entry[1][1].insert(0, args[1])
            else:
                entry[1][1].append(args[1])

        elif command == "LPOP":
            entry = self._get_entry(args[0])
            if entry is not None and isinstance(entry[1], list) and entry[1] and entry[1][0] == "LIST":
                if entry[1][1]:
                    entry[1][1].pop(0)

        elif command in ("INCR", "DECR"):
            entry = self._get_entry(args[0])
            number = 0 if entry is None else int(entry[1])
            number += 1 if command == "INCR" else -1
            self._put(args[0], str(number))
        elif command == "FLUSHDB":
            self.entries = []

    def _write(self, operation):
        if self.transaction is not None:
            self.transaction.append(operation)
            self._apply(operation)
        else:
            self._append_record([operation])
            self._apply(operation)

    def execute(self, parts):
        if not parts:
            return None
        command = parts[0].upper()
        args = parts[1:]

        try:
            if command == "EXIT":
                return "EXIT"
            if command == "BEGIN":
                if self.transaction is not None:
                    return "ERR transaction already active"
                self.transaction = []
                self._snapshot = copy.deepcopy(self.entries)
                return "OK"
            if command == "COMMIT":
                if self.transaction is None:
                    return "ERR no active transaction"
                if self.transaction:
                    self._append_record(self.transaction)
                self.transaction = None
                self._snapshot = None
                return "OK"
            if command == "ABORT":
                if self.transaction is None:
                    return "ERR no active transaction"
                self.entries = self._snapshot
                self.transaction = None
                self._snapshot = None
                return "OK"
            if command == "SET" and len(args) == 2:
                self._write(["SET", args[0], args[1]])
                return "OK"

            if command == "GET" and len(args) == 1:
                entry = self._get_entry(args[0])
                if entry is None:
                    return ""
                if isinstance(entry[1], list):
                    return "(nil)"
                return str(entry[1])

            if command == "DEL" and len(args) == 1:
                existed = self._get_entry(args[0]) is not None
                self._write(["DEL", args[0]])
                return "1" if existed else "0"
            if command == "EXISTS" and len(args) == 1:
                return "1" if self._get_entry(args[0]) is not None else "0"
            if command == "MSET" and len(args) >= 2 and len(args) % 2 == 0:
                operations = []
                for i in range(0, len(args), 2):
                    operations.append(["SET", args[i], args[i + 1]])
                for operation in operations:
                    self._write(operation)
                return "OK"
            if command == "MGET" and len(args) >= 1:
                results = []
                for key in args:
                    entry = self._get_entry(key)
                    results.append("(nil)" if entry is None or isinstance(entry[1], list) else str(entry[1]))
                return "\n".join(results)
            if command == "EXPIRE" and len(args) == 2:
                seconds = int(args[1])
                if seconds < 0:
                    return "ERR seconds must be non-negative"
                exists = self._get_entry(args[0]) is not None
                if exists:
                    self._write(["EXPIRE", args[0], str(seconds), str(time.time() + seconds)])
                return "1" if exists else "0"
            if command == "TTL" and len(args) == 1:
                entry = self._get_entry(args[0])
                if entry is None:
                    return "-2"
                if entry[2] is None:
                    return "-1"
                return str(max(0, int(entry[2] - time.time())))
            if command == "RANGE" and len(args) == 2:
                keys = []
                for entry in self.entries:
                    if entry[2] is None or entry[2] > time.time():
                        if (not args[0] or args[0] <= entry[0]) and (not args[1] or entry[0] <= args[1]) and not isinstance(entry[1], list):
                            keys.append(entry)
                keys.sort(key=lambda item: item[0])
                return "\n".join([item[0] for item in keys] + ["END"]) if keys else "(empty)"
            if command == "HSET" and len(args) == 3:
                old = self._get_entry(args[0])
                is_new = 1
                if old is not None and isinstance(old[1], list) and old[1] and old[1][0] == "HASH":
                    for pair in old[1][1]:
                        if pair[0] == args[1]:
                            is_new = 0
                            break
                self._write(["HSET", args[0], args[1], args[2]])
                return str(is_new)
            if command == "HGET" and len(args) == 2:
                entry = self._get_entry(args[0])
                if entry is not None and isinstance(entry[1], list) and entry[1] and entry[1][0] == "HASH":
                    for pair in entry[1][1]:
                        if pair[0] == args[1]:
                            return str(pair[1])
                return "(nil)"
            if command == "HGETALL" and len(args) == 1:
                entry = self._get_entry(args[0])
                if entry is None or not (isinstance(entry[1], list) and entry[1] and entry[1][0] == "HASH"):
                    return "(empty)"
                return "\n".join(f"{pair[0]} {pair[1]}" for pair in entry[1][1]) or "(empty)"
            if command in ("LPUSH", "RPUSH") and len(args) == 2:
                self._write([command, args[0], args[1]])
                entry = self._get_entry(args[0])
                return str(len(entry[1][1]))

            if command == "LPOP" and len(args) == 1:
                entry = self._get_entry(args[0])
                if entry is None or not (isinstance(entry[1], list) and entry[1] and entry[1][0] == "LIST"):
                    return "(nil)"
                if not entry[1][1]:
                    return "(nil)"
                value = entry[1][1][0]
                self._write(["LPOP", args[0]])
                return str(value)

            if command == "LRANGE" and len(args) == 3:
                entry = self._get_entry(args[0])
                if entry is None or not (isinstance(entry[1], list) and entry[1] and entry[1][0] == "LIST"):
                    return "(empty)"
                values = entry[1][1]
                start, stop = int(args[1]), int(args[2])
                if start < 0:
                    start = max(0, len(values) + start)
                if stop < 0:
                    stop = len(values) + stop
                selected = values[start:stop + 1]
                return "\n".join(selected) if selected else "(empty)"
            if command in ("INCR", "DECR") and len(args) == 1:
                entry = self._get_entry(args[0])
                if entry is not None and isinstance(entry[1], list):
                    return "ERR value is not an integer"
                try:
                    number = 0 if entry is None else int(entry[1])
                except ValueError:
                    return "ERR value is not an integer"
                number += 1 if command == "INCR" else -1
                self._write([command, args[0]])
                return str(number)
            if command == "FLUSHDB" and not args:
                self._write(["FLUSHDB"])
                return "OK"
            return "ERR invalid command or wrong number of arguments"
        except (ValueError, IndexError):
            return "ERR invalid arguments"


def main():
    database = Database()
    for line in sys.stdin:
        try:
            parts = shlex.split(line)
        except ValueError:
            print("ERR invalid quoting", flush=True)
            continue
        result = database.execute(parts)
        if result == "EXIT":
            break
        if result is not None:
            print(result, flush=True)


if __name__ == "__main__":
    main()
