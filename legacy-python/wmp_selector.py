"""
Track selection shared by the Windows Media Player and the generic drivers.

Pure logic (no Windows calls): the candidates are the audio files a player has open,
the evidence is the text the player displays. Unit-tested in tests/.
"""
import re
from pathlib import Path

from wmp_media import read_tags


class TrackSelector:
    """
    Works out which file is really playing.

    WMP keeps handles open to many files (old ones, the queue, prefetch), so the
    handles are only a set of candidates. The decision is made from the text WMP
    shows in its UI (the 'metadata' field rotates: title / artist / album).

      * no current track: collect the texts seen during the last ~20 s and pick
        the file whose title unambiguously explains them; if only one file is
        open, take it;
      * current track set: change it only when the displayed TITLE matches exactly
        one other file and does not match the current one at all (2 polls in a row);
      * current file vanished from the handles (3 polls) or position > duration:
        start identifying from scratch.
    """

    OBS_TTL = 20.0     # s: how long observed texts are remembered
    CONFIRM = 2        # consecutive polls confirming a track change
    LOST_POLLS = 3     # consecutive polls without the file before it counts as lost
    SMALL_SET = 5      # with this many open files or fewer, "newest handle" is allowed
    SMALL_WAIT = 10    # ...but only after this many polls without identification

    def __init__(self) -> None:
        self.cache: dict[Path, dict] = {}
        self.first_seen: dict[Path, float] = {}
        self.current: Path | None = None
        self.reason = ""
        self.prev_pos: float | None = None
        self.obs: dict[str, float] = {}
        self.missing = 0
        self.cand: Path | None = None
        self.cand_n = 0
        self.unid_polls = 0
        self.last_report = -1e9

    @staticmethod
    def _n(x) -> str:
        return (x or "").strip().lower()

    def _tags(self, f: Path) -> dict:
        if f not in self.cache:
            self.cache[f] = read_tags(f)
        return self.cache[f]

    def _weight(self, f: Path, o: str) -> int:
        """3 = text is the file's title, 1 = artist or album, 0 = no match."""
        t = self._tags(f)
        if o in (self._n(t["title"]), self._n(f.stem),
                 self._n(f"{t['artist']} - {t['title']}")):
            return 3
        if o in (self._n(t["album"]), self._n(t["artist"])):
            return 1
        return 0

    def _identify(self, files, now) -> Path | None:
        for o, ts in list(self.obs.items()):
            if now - ts > self.OBS_TTL:
                del self.obs[o]
        if not self.obs:
            return None
        scores = sorted(
            ((sum(self._weight(f, o) for o in self.obs), f) for f in files),
            key=lambda x: x[0], reverse=True,
        )
        best = scores[0]
        if best[0] < 3:
            return None  # no title matches
        if len(scores) > 1 and scores[1][0] == best[0]:
            return None  # ambiguous
        return best[1]

    def _switch(self, f: Path, why: str) -> Path:
        self._tags(f)  # make sure there is a cache entry
        self.current = f
        self.reason = why
        self.cand, self.cand_n = None, 0
        self.unid_polls = 0
        self.missing = 0
        return f

    def update(self, files, meta, pos, now, extra=()) -> Path | None:
        m = self._n(meta)
        if m:
            self.obs[m] = now
        for t in extra:  # texts scanned from the window (no 'metadata' box in this view)
            t = self._n(t)
            if t:
                self.obs[t] = now

        # position reset = new track (or restart): forget old observations
        if pos is not None and self.prev_pos is not None and pos < 5 and self.prev_pos > pos + 3:
            self.obs = {k: now for k in ([m] if m else []) + [self._n(t) for t in extra if t]}
        if pos is not None:
            self.prev_pos = pos

        for f in list(self.first_seen):
            if f not in files:
                del self.first_seen[f]
        for f in files:
            self.first_seen.setdefault(f, now)

        if not files:
            self.missing += 1
            if self.missing >= self.LOST_POLLS:
                self.current = None
            return self.current

        cur = self.current
        if cur is not None and cur not in files:
            self.missing += 1
            if self.missing < self.LOST_POLLS:
                return cur  # handle briefly missing
            cur = self.current = None
        elif cur is not None:
            self.missing = 0
            dur = self._tags(cur)["duration"]
            if pos is not None and dur > 0 and pos > dur + 2:
                cur = self.current = None  # impossible: position greater than duration

        # --- no current track: identify it ---
        if cur is None:
            cand = self._identify(files, now)
            if cand:
                return self._switch(cand, "title from UI")
            if len(files) == 1:
                return self._switch(files[0], "only open file")
            self.unid_polls += 1
            if len(files) <= self.SMALL_SET and self.unid_polls >= self.SMALL_WAIT:
                return self._switch(max(files, key=lambda x: self.first_seen[x]),
                                    "newest handle (few files)")
            if self.obs and now - self.last_report > 30:
                self.last_report = now
                print(f"Track not identified. Texts seen in the player: {sorted(self.obs)}; "
                      f"open files: {len(files)}")
            return None

        # --- there is a current track: change only on hard evidence ---
        if m:
            hits = [f for f in files if self._weight(f, m) == 3]
            if len(hits) == 1 and hits[0] != cur and self._weight(cur, m) == 0:
                if hits[0] == self.cand:
                    self.cand_n += 1
                else:
                    self.cand, self.cand_n = hits[0], 1
                if self.cand_n >= self.CONFIRM:
                    return self._switch(hits[0], f"player shows title '{m}'")
                return cur
        self.cand, self.cand_n = None, 0
        return cur


def parse_title(regex, paused_regex, title: str) -> dict | None:
    """Applies the player's title patterns. None = the window shows no track (stopped / idle)."""
    m = regex.search(title)
    if not m:
        return None
    groups = m.groupdict()
    text = (groups.get("text") or "").strip()
    if not text and groups.get("title"):
        text = f"{(groups.get('artist') or '').strip()} - {groups['title'].strip()}".strip(" -")
    paused = bool(paused_regex and paused_regex.search(title))
    if paused:
        # the pause marker is not part of the track: keep the text stable between play and pause
        text = paused_regex.sub("", text)
        text = re.sub(r"\s*[\[(]\s*[\])]", "", text)   # leftover "[]" / "()"
        text = re.sub(r"\s{2,}", " ", text).strip(" -")
    if not text:
        return None
    return {"text": text, "artist": (groups.get("artist") or "").strip(),
            "title": (groups.get("title") or "").strip(),
            "paused": paused}
