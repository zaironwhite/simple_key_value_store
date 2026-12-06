import tempfile
import unittest
from pathlib import Path

from main import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "data.db"
        self.db = Database(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_cmd(self, command):
        return self.db.execute(command.split())

    def test_set_get_and_restart(self):
        self.assertEqual(self.run_cmd("SET color blue"), "OK")
        self.assertEqual(self.run_cmd("GET color"), "blue")
        self.assertEqual(Database(self.path).execute(["GET", "color"]), "blue")

    def test_last_write_wins_and_delete(self):
        self.run_cmd("SET a one")
        self.run_cmd("SET a two")
        self.assertEqual(self.run_cmd("GET a"), "two")
        self.assertEqual(self.run_cmd("DEL a"), "1")
        self.assertEqual(self.run_cmd("EXISTS a"), "0")

    def test_multi_and_counter(self):
        self.run_cmd("MSET a 1 b 2")
        self.assertEqual(self.run_cmd("MGET a b"), "1\n2")
        self.assertEqual(self.run_cmd("INCR a"), "2")
        self.assertEqual(self.run_cmd("DECR a"), "1")

    def test_transaction_abort_and_commit(self):
        self.run_cmd("BEGIN")
        self.run_cmd("SET temporary yes")
        self.run_cmd("ABORT")
        self.assertEqual(self.run_cmd("GET temporary"), "(nil)")
        self.run_cmd("BEGIN")
        self.run_cmd("SET saved yes")
        self.run_cmd("COMMIT")
        self.assertEqual(Database(self.path).execute(["GET", "saved"]), "yes")

    def test_hash_and_list(self):
        self.run_cmd("HSET profile name Zairon")
        self.assertEqual(self.run_cmd("HGET profile name"), "Zairon")
        self.run_cmd("LPUSH queue first")
        self.run_cmd("RPUSH queue second")
        self.assertEqual(self.run_cmd("LRANGE queue 0 -1"), "first\nsecond")


if __name__ == "__main__":
    unittest.main()
