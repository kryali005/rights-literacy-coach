"""Pre-filled search links open the official sites with the song filled in."""
from urllib.parse import parse_qs, urlparse

from rights_coach.health import Profile
from rights_coach.places import (copyright_search_url, first_writer, mlc_search_url, songview_search_url,
                                 surname)


def q(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def test_first_writer_and_surname():
    assert first_writer("Sam Rivera; Jo Park") == "Sam Rivera"
    assert first_writer("") == ""
    assert surname("Pharrell Williams") == "Williams"


def test_mlc_link_has_title_and_writer():
    url = mlc_search_url("Purple Rain", "Prince Rogers Nelson")
    assert url.startswith("https://portal.themlc.com/search?") and url.endswith("#work")
    assert q(url.split("#")[0]) == {"combinedTitles": "Purple Rain", "writerFullNames": "Prince Rogers Nelson"}
    assert "writerFullNames" not in mlc_search_url("Purple Rain")


def test_songview_link_uses_surname():
    p = q(songview_search_url("Happy", "Pharrell Williams"))
    assert p["Main_Search_Text"] == "Happy" and p["Main_Search"] == "Title"
    assert p["Sub_Search_Text"] == "Williams" and p["Sub_Search"] == "Writer/Composer"


def test_links_escape_odd_titles():
    for url in (mlc_search_url('Rock & "Roll" #1', "A&B"), songview_search_url("Ek & Do", "X"),
                copyright_search_url('Say "Hi" & Go')):
        assert " " not in url and "&B" not in url
    assert "%22Say%20Hi%20%26%20Go%22" in copyright_search_url('Say "Hi" & Go')


def test_hindi_title_is_encoded():
    assert "%E0%A4" in mlc_search_url("तुम ही हो")


def test_artist_name_round_trips():
    p = Profile.from_dict({"artist_name": "  DJ Kavi  "})
    assert p.artist_name == "DJ Kavi"
    assert Profile.from_dict({"artist_name": 5}).artist_name == ""
