# Simple Key-Value Store

Author: Zairon White  
EUID: **REPLACE_WITH_YOUR_EUID**

A small persistent command-line key-value database written in Python. It uses a linear list as its in-memory index and an append-only `data.db` log for persistence.

## Requirements

- Python 3 (already available on most Macs; install from https://www.python.org/downloads/ if needed)
- Git

## Run

```bash
python3 main.py
```

Commands are entered one per line. Use `EXIT` to close the database.

```text
SET color blue
GET color
SET color green
GET color
EXIT
```

The database creates `data.db` in the same folder as `main.py`.

## Supported commands

`SET`, `GET`, `DEL`, `EXISTS`, `MSET`, `MGET`, `EXPIRE`, `TTL`, `RANGE`, `BEGIN`, `COMMIT`, `ABORT`, `HSET`, `HGET`, `HGETALL`, `LPUSH`, `RPUSH`, `LRANGE`, `INCR`, `DECR`, `FLUSHDB`, `EXIT`.

Values containing spaces can be quoted, for example: `SET greeting "hello there"`.

## Test

```bash
python3 -m unittest discover -s tests -v
```

## Lint

```bash
python3 -m pip install ruff
ruff check .
```

GitHub Actions runs linting and tests on pushes and pull requests.

## Gradebot

Open Gradebot and choose the `project` test suite. Set the working directory to this project's folder and the run command to:

```bash
python3 main.py
```

The program reads commands from standard input, prints results to standard output, and does not prompt for manual input.

After running Gradebot, save a screenshot of the rubric output as `gradebot_screenshot.png` in the project root. Include your EUID in the screenshot if the tester output does not show it.
