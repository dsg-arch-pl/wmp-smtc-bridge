"""Tests of the pure logic (no Windows calls). Run: python -m pytest -q"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

import wmp_common  # noqa: E402
import wmp_selector  # noqa: E402
import wmp_update  # noqa: E402
from wmp_media import split_title  # noqa: E402
from wmp_selector import TrackSelector, parse_title  # noqa: E402


# ---------------------------------------------------------------- versions / updates
@pytest.mark.parametrize("latest,current,expected", [
    ("1.3.0", "1.2.0", True), ("v1.3.0", "1.3.0", False), ("1.2.9", "1.3.0", False),
    ("1.10.0", "1.9.9", True), ("1.3", "1.3.0", False), ("1.3.1", "1.3", True),
    ("", "1.3.0", False), ("garbage", "1.3.0", False),
])
def test_is_newer(latest, current, expected):
    assert wmp_update.is_newer(latest, current) is expected


def test_parse_release_accepts_own_repo_only():
    ok = '{"tag_name": "v1.4.0", "html_url": "https://github.com/%s/releases/tag/v1.4.0"}' % wmp_common.REPO
    assert wmp_update.parse_release(ok) == {
        "version": "1.4.0", "url": f"https://github.com/{wmp_common.REPO}/releases/tag/v1.4.0"}
    assert wmp_update.parse_release('{"tag_name": "v1.4.0", "html_url": "https://evil.example/x"}') is None
    assert wmp_update.parse_release('{"tag_name": "v1.4.0", "draft": true, "html_url": ""}') is None
    assert wmp_update.parse_release("not json") is None
    assert wmp_update.parse_release('{"tag_name": "nightly", "html_url": ""}') is None


# ---------------------------------------------------------------- texts and players
def test_texts_have_the_same_keys_in_every_language():
    assert set(wmp_common.TEXTS["en"]) == set(wmp_common.TEXTS["pl"])


def test_texts_format_without_errors():
    for lang in wmp_common.TEXTS:
        for key in wmp_common.TEXTS[lang]:
            text = wmp_common.TEXTS[lang][key]
            text.format(app="A", ver="1", lnk="l", data="d", names="n", removed="r", shortcuts=0,
                        killed=0, path="p", err="e", log="l", player="p", new="2")


def test_builtin_players_are_complete():
    for key, meta in wmp_common.BUILTIN_PLAYERS.items():
        assert meta["exe"] and meta["name"] and meta["app_id"] and " " not in meta["app_id"], key
        assert meta["driver"] in ("wmp", "winamp", "generic"), key
        if meta["driver"] == "generic":
            re.compile(meta["title_regex"])
            re.compile(meta["paused_regex"])


def test_custom_players_are_merged(monkeypatch):
    cfg = {"custom_players": {
        "My Player!": {"exe": "MyPlayer.exe", "name": "My Player", "title_regex": "^(?P<text>.+)$"},
        "foobar2000": {"paused_regex": "PAUSE"},     # tweak of a preset
        "broken": {"name": "no exe"},                # ignored
    }}
    monkeypatch.setattr(wmp_common, "load_config", lambda: cfg)
    players = wmp_common._build_players()
    assert "myplayer" in players and players["myplayer"]["exe"] == ["myplayer.exe"]
    assert players["myplayer"]["driver"] == "generic" and players["myplayer"]["app_id"] == "MyPlayer"
    assert players["foobar2000"]["paused_regex"] == "PAUSE"
    assert players["foobar2000"]["exe"] == ["foobar2000.exe"]  # the rest of the preset is kept
    assert "broken" not in players


# ---------------------------------------------------------------- window titles (generic driver)
def _parse(player, title):
    meta = wmp_common.BUILTIN_PLAYERS[player]
    paused = re.compile(meta["paused_regex"]) if meta.get("paused_regex") else None
    return parse_title(re.compile(meta["title_regex"]), paused, title)


@pytest.mark.parametrize("player,title,text,paused", [
    ("foobar2000", "Artist - Song [foobar2000]", "Artist - Song", False),
    ("foobar2000", "Artist - Song [paused] [foobar2000]", "Artist - Song", True),
    ("foobar2000", "Artist - Song (paused) [foobar2000]", "Artist - Song", True),
    ("foobar2000", "foobar2000", None, None),
    ("foobar2000", "foobar2000 v2.1.5", None, None),
    ("musicbee", "Song - Artist - MusicBee", "Song - Artist", False),
    ("musicbee", "MusicBee", None, None),
    ("xmplay", "Some Track - XMPlay", "Some Track", False),
    ("xmplay", "XMPlay", None, None),
])
def test_preset_titles(player, title, text, paused):
    got = _parse(player, title)
    if text is None:
        assert got is None
    else:
        assert got["text"] == text and got["paused"] is paused


def test_parse_title_builds_text_from_groups():
    rx = re.compile(r"^(?P<artist>.+?) :: (?P<title>.+)$")
    got = parse_title(rx, None, "Band :: Song")
    assert got["text"] == "Band - Song" and got["artist"] == "Band" and got["title"] == "Song"
    assert parse_title(rx, None, "no separator") is None


def test_split_title():
    assert split_title("Artist - Song") == ("Artist", "Song")
    assert split_title("Just a title") == ("", "Just a title")
    assert split_title(" - Song") == ("", "- Song")


# ---------------------------------------------------------------- track selector
TAGS = {
    "a.mp3": {"title": "Alpha", "artist": "Band", "album": "First", "duration": 200.0},
    "b.mp3": {"title": "Beta", "artist": "Band", "album": "First", "duration": 180.0},
    "c.mp3": {"title": "Gamma", "artist": "Other", "album": "Second", "duration": 150.0},
}


@pytest.fixture
def selector(monkeypatch):
    monkeypatch.setattr(wmp_selector, "read_tags", lambda f: TAGS[f.name])
    return TrackSelector()


def files(*names):
    return [Path("/music") / n for n in names]


def test_single_open_file_is_taken(selector):
    assert selector.update(files("a.mp3"), "", None, 0.0).name == "a.mp3"


def test_title_text_picks_the_right_file(selector):
    got = selector.update(files("a.mp3", "b.mp3", "c.mp3"), "Beta", None, 0.0)
    assert got.name == "b.mp3"


def test_artist_text_alone_is_ambiguous(selector):
    assert selector.update(files("a.mp3", "b.mp3"), "Band", None, 0.0) is None


def test_extra_texts_identify_without_metadata_box(selector):
    # Now Playing view of WMP: only scanned texts, no 'metadata' field
    got = selector.update(files("a.mp3", "c.mp3"), "", None, 0.0, extra=["First", "Alpha", "Save list"])
    assert got.name == "a.mp3"


def test_track_change_needs_two_confirmations(selector):
    f = files("a.mp3", "b.mp3")
    assert selector.update(f, "Alpha", None, 0.0).name == "a.mp3"
    assert selector.update(f, "Beta", None, 1.0).name == "a.mp3"  # first sighting
    assert selector.update(f, "Beta", None, 2.0).name == "b.mp3"  # confirmed


def test_lost_file_resets_after_three_polls(selector):
    assert selector.update(files("a.mp3", "b.mp3"), "Alpha", None, 0.0).name == "a.mp3"
    only_b = files("b.mp3", "c.mp3")
    assert selector.update(only_b, "", None, 1.0).name == "a.mp3"
    assert selector.update(only_b, "", None, 2.0).name == "a.mp3"
    assert selector.update(only_b, "Beta", None, 3.0).name == "b.mp3"


def test_position_beyond_duration_forgets_the_track(selector):
    f = files("a.mp3", "b.mp3")
    selector.update(f, "Alpha", 10.0, 0.0)
    # 100 s later the remembered texts have expired, so nothing can re-identify the track
    assert selector.update(f, "", 999.0, 100.0) is None
