"""PDFs too large to fetch whole in the time a call has.

They are read where they are, like a file on disk: only the parts that hold text are fetched, not the photos that make them
so large. A 51 MB book of proceedings needs about 5 MB this way.
"""
import asyncio
import io
import threading
import time

BLOCK = 128 * 1024
AHEAD = 3  # parts fetched beyond the one asked for, because the next page is usually next to it
PICTURE = 1_000_000  # one object this long is a picture. Text never is.
ONE_AT_A_TIME = threading.Lock()  # the PDF library can't be used by two threads at once


class Remote(io.RawIOBase):
    """A file on a web server. `piece(a, b)` is a coroutine that fetches bytes a to b."""

    def __init__(self, piece, total: int, loop, head: bytes = b""):
        self.piece, self.total, self.loop, self.at, self.until = piece, total, loop, 0, 0.0
        self.head, self.parts, self.failed = head, {}, False
        last = (total - 1) // BLOCK
        for i in (*range(4), *range(max(0, last - 3), last + 1)):  # a PDF is opened from both ends
            self._want(i)

    def _want(self, i: int):
        a, b = i * BLOCK, min(self.total, (i + 1) * BLOCK)
        old = self.parts.get(i)
        if a < self.total and b > len(self.head) and (old is None or old.done() and (old.cancelled() or old.exception())):
            self.parts[i] = asyncio.run_coroutine_threadsafe(self.piece(a, b), self.loop)

    def _block(self, i: int) -> bytes:
        a, b = i * BLOCK, min(self.total, (i + 1) * BLOCK)
        return self.head[a:b] if b <= len(self.head) else self.parts[i].result(max(0.1, self.until - time.monotonic()))

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.total)[whence]
        return self.at

    def readinto(self, buffer) -> int:
        n = max(0, min(len(buffer), self.total - self.at))
        if n > PICTURE:  # left blank: nobody reads words from it
            self.at += n
            return n
        first, last, done = self.at // BLOCK, (self.at + max(n, 1) - 1) // BLOCK, 0
        new = first not in self.parts
        for i in range(first, last + 1 + AHEAD * new):
            self._want(i)
        try:
            while done < n:
                i, skip = divmod(self.at, BLOCK)
                data = self._block(i)[skip:skip + n - done]
                buffer[done:done + len(data)] = data
                done += len(data)
                self.at += len(data)
        except Exception:  # raising inside the library's callback would only print, so remember it instead
            self.failed = True
            return 0
        return n


class LargePdf:
    def __init__(self, piece, total: int, head: bytes = b""):
        self.file = Remote(piece, total, asyncio.get_running_loop(), head)
        self.doc, self.count, self.texts, self.meta = None, 0, [], {}

    async def read(self, pages: int, seconds: float) -> bool:
        """Read on from where the last call stopped. True when the whole document has been read."""
        return await asyncio.to_thread(self._read, pages, time.monotonic() + seconds)

    def _read(self, pages: int, until: float) -> bool:
        import pypdfium2
        with ONE_AT_A_TIME:
            self.file.until, self.file.failed = until, False
            if self.doc is None:
                self.doc = pypdfium2.PdfDocument(self.file)
                self.count, self.meta = len(self.doc), self.doc.get_metadata_dict()
            while len(self.texts) < min(self.count, pages) and time.monotonic() < until:
                text = self.doc[len(self.texts)].get_textpage().get_text_bounded()
                if self.file.failed:  # ran out of time in the middle of a page
                    break
                self.texts.append(text)
        return len(self.texts) == self.count
