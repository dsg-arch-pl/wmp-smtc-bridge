"""Tags, duration and cover art of audio files (mutagen). Shared by all players."""
import hashlib
from functools import lru_cache
from pathlib import Path

from mutagen import File as MutagenFile
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.mp4 import MP4

from wmp_common import DATA_DIR

COVER_DIR = DATA_DIR / "_covers"
AUDIO_EXTS = {".mp3", ".flac", ".m4a", ".mp4", ".wma", ".ogg", ".opus", ".wav", ".aac", ".mp2", ".mpc"}
COVER_NAMES = ("cover.jpg", "folder.jpg", "album.jpg", "front.jpg", "cover.png", "folder.png")


@lru_cache(maxsize=256)
def read_tags(path: Path) -> dict:
    """{'title', 'artist', 'album', 'duration'}; title falls back to the file name."""
    info = {"title": path.stem, "artist": "", "album": "", "duration": 0.0, "tagged": False}
    try:
        audio = MutagenFile(path, easy=True)
        if audio is not None:
            if audio.tags:
                for key in ("title", "artist", "album"):
                    vals = audio.tags.get(key)
                    if vals:
                        info[key] = str(vals[0])
                        info["tagged"] = info["tagged"] or key == "title"
            if getattr(audio, "info", None) and getattr(audio.info, "length", 0):
                info["duration"] = float(audio.info.length)
    except Exception:  # noqa: BLE001
        pass
    return info


def extract_cover(path: Path) -> Path | None:
    """Embedded cover art (cached as a file), else cover.jpg / folder.jpg next to the track."""
    COVER_DIR.mkdir(exist_ok=True)
    # blake2b is built into Python (md5 may need the OpenSSL DLL, which the exe leaves out)
    out = COVER_DIR / (hashlib.blake2b(str(path).encode("utf-8"), digest_size=16).hexdigest() + ".jpg")
    if out.exists():
        return out

    data = None
    try:
        audio = MutagenFile(path)
        if isinstance(audio, MP4) and audio.tags and "covr" in audio.tags:
            data = bytes(audio.tags["covr"][0])
        elif isinstance(audio, FLAC) and audio.pictures:
            data = audio.pictures[0].data
        else:
            try:
                for tag in ID3(path).values():
                    if getattr(tag, "FrameID", "") == "APIC":
                        data = bytes(tag.data)
                        break
            except Exception:  # noqa: BLE001
                pass
        if data:
            out.write_bytes(data)
            return out
    except Exception:  # noqa: BLE001
        pass

    for name in COVER_NAMES:
        cand = path.parent / name
        if cand.exists():
            return cand
    return None


def split_title(text: str) -> tuple[str, str]:
    """'Artist - Title' -> (artist, title); anything else -> ('', text)."""
    text = (text or "").strip()
    if " - " in text:
        artist, _, title = text.partition(" - ")
        if artist.strip() and title.strip():
            return artist.strip(), title.strip()
    return "", text
