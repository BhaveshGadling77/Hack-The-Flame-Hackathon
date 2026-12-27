"""Replies of the search services, kept on disk for a day. An agent that asks the same again waits for nothing, and it uses up no search credit."""
import contextlib
import json
import os
import time
from pathlib import Path

DAY = 24 * 3600


class Kept:
    def __init__(self, path: Path):
        self.path, self.rows = path, {}  # what was asked -> (when, reply)
        with contextlib.suppress(OSError):
            lines = path.read_text().splitlines()
            for line in lines:
                with contextlib.suppress(ValueError, TypeError, KeyError):  # a line cut off when the computer stopped
                    x = json.loads(line)
                    if time.time() - x["at"] < DAY:
                        self.rows[x["asked"]] = x["at"], [tuple(r) for r in x["reply"]]
            if len(lines) > 2 * len(self.rows) + 100:  # mostly old by now
                spare = path.with_suffix(".new")
                spare.write_text("".join(self._line(asked, at, reply) for asked, (at, reply) in self.rows.items()))
                os.replace(spare, path)

    @staticmethod
    def _line(asked, at, reply) -> str:
        return json.dumps({"at": round(at), "asked": asked, "reply": reply}, ensure_ascii=False) + "\n"

    def get(self, asked: str, days: int | None = None) -> list[tuple] | None:
        """days: how fresh the pages were to be. Who wants those of the last day gets no reply older than two hours."""
        at, reply = self.rows.get(asked, (0, None))
        return reply if time.time() - at < min(DAY, days * DAY / 12 if days else DAY) else None

    def put(self, asked: str, reply: list) -> None:
        if not reply:
            return  # it may only have been a bad moment
        self.rows[asked] = time.time(), [tuple(r) for r in reply]
        with contextlib.suppress(OSError):  # a full disk is no reason to fail
            self.path.parent.mkdir(exist_ok=True)
            with open(self.path, "a") as f:
                f.write(self._line(asked, time.time(), reply))
