import pytest

from comments.models import Comment
from comments.services import stance_counts, thread_for
from polls import services

from .conftest import make_user

pytestmark = pytest.mark.django_db


def _rows(*pcts):
    return [{"pct": p} for p in pcts]


def test_result_badge():
    assert services.result_badge(_rows(52, 48), 100) == "close"
    assert services.result_badge(_rows(80, 20), 100) == "onesided"
    assert services.result_badge(_rows(60, 40), 100) is None
    assert services.result_badge(_rows(52, 48), 5) is None  # too few votes


def test_city_vs_country(poll):
    chai, coffee = poll.options.all()
    me = make_user("me", city="Pune")
    for i in range(3):
        services.cast_vote(make_user(f"pune{i}", city="Pune"), poll, coffee)
    for i in range(5):
        services.cast_vote(make_user(f"del{i}", city="Delhi"), poll, chai)
    services.cast_vote(me, poll, coffee)
    [p] = services.decorate_polls([poll], me)
    assert p.with_majority is False          # country: 5 chai vs 4 coffee
    assert p.my_row["pct"] == 44
    assert p.city_view["city"] == "Pune"
    assert p.city_view["lead_text"] == "Coffee" and p.city_view["lead_pct"] == 100


def test_city_view_needs_enough_votes(poll):
    me = make_user("solo", city="Goa")
    services.cast_vote(me, poll, poll.options.first())
    [p] = services.decorate_polls([poll], me)
    assert p.city_view is None


def test_live_count_and_letters(poll, user):
    services.cast_vote(user, poll, poll.options.first())
    [p] = services.decorate_polls([poll], user)
    assert p.recent == 1
    assert [r["letter"] for r in p.rows] == ["A", "B"]


def test_personality(poll, topic):
    from polls.models import Option, Poll

    me = make_user("thinker")
    others = [make_user(f"o{i}") for i in range(6)]
    for i in range(3):
        p = Poll.objects.create(author=me, question=f"Sawaal number {i} kya hai?", topic=topic)
        a = Option.objects.create(poll=p, text="A", order=0)
        b = Option.objects.create(poll=p, text="B", order=1)
        for o in others:
            services.cast_vote(o, p, a)
        services.cast_vote(me, p, a if i < 2 else b)
    info = services.raay_personality(me)
    assert info["pct"] == 67 and info["label"] == "Santulit soch"
    assert info["topics"][0] == ("Cricket", 3)


def test_comment_stance(poll, user):
    chai, coffee = poll.options.all()
    other = make_user("ravi")
    services.cast_vote(user, poll, chai)
    Comment.objects.create(poll=poll, author=user, text="Chai zindabad")
    Comment.objects.create(poll=poll, author=other, text="Main neutral hoon")
    roots = thread_for(poll, user)
    by_author = {c.author_id: c.stance for c in roots}
    assert by_author[user.id]["text"] == "Chai"
    assert by_author[other.id] is None
    assert [s[3] for s in stance_counts(roots, poll)] == [1, 0]


def test_gaon_vs_shehar(poll):
    chai, coffee = poll.options.all()
    me = make_user("me2", area="gaon")
    for i in range(2):
        services.cast_vote(make_user(f"g{i}", area="gaon"), poll, chai)
        services.cast_vote(make_user(f"m{i}", area="metro"), poll, coffee)
    services.cast_vote(me, poll, chai)
    [p] = services.decorate_polls([poll], me)
    assert p.area_view["rural"]["text"] == "Chai" and p.area_view["rural"]["pct"] == 100
    assert p.area_view["urban"]["text"] == "Coffee"


def test_points_levels_badges(poll, user):
    from accounts.gamification import level_for, profile_game

    assert level_for(0)["name"] == "Rookie"
    assert level_for(30)["name"] == "Raaybaaz" and level_for(30)["to_next"] == 70
    services.cast_vote(user, poll, poll.options.first())
    Comment.objects.create(poll=poll, author=user, text="Badhiya")
    game = profile_game(user, {"pct": None})
    # vote 1 + comment 2 + 1 poll asked (fixture) 5
    assert game["points"] == 8
    assert next(b for b in game["badges"] if b["name"] == "Pehli raay")["earned"]


def test_weekly_leaders(poll, user):
    from accounts.gamification import weekly_leaders

    services.cast_vote(user, poll, poll.options.first())
    Comment.objects.create(poll=poll, author=user, text="Badhiya")
    other = make_user("lazy")
    services.cast_vote(other, poll, poll.options.first())
    top = weekly_leaders()
    assert top[0]["user"] == user and top[0]["points"] == 3


def test_jhatpat_flow(client, poll, user, topic):
    from polls.models import Option, Poll

    p2 = Poll.objects.create(author=user, question="Doosra sawaal kya hai bhai?", topic=topic)
    Option.objects.create(poll=p2, text="Haan", order=0)
    Option.objects.create(poll=p2, text="Nahi", order=1)
    client.force_login(user)
    html = client.get("/jhatpat/").content.decode()
    assert p2.question in html  # newest first
    resp = client.post(f"/p/{p2.id}/vote/", {"option": p2.options.first().id, "mode": "jhatpat"})
    body = resp.content.decode()
    assert "Combo 1" in body and 'hx-get="/jhatpat/"' in body
    nxt = client.get("/jhatpat/", HTTP_HX_REQUEST="true").content.decode()
    assert poll.question in nxt
    done = client.get(f"/jhatpat/?skip={poll.id}", HTTP_HX_REQUEST="true").content.decode()
    assert "Sab sawaalon pe raay de di" in done


def test_story_image(client, poll):
    from io import BytesIO

    from PIL import Image

    resp = client.get(f"/p/{poll.id}/story.png")
    assert resp.status_code == 200
    assert Image.open(BytesIO(resp.content)).size == (1080, 1920)


def test_home_shows_mood_and_fights(client, poll, user):
    chai, coffee = poll.options.all()
    for i in range(6):
        services.cast_vote(make_user(f"a{i}"), poll, chai)
    for i in range(5):
        services.cast_vote(make_user(f"b{i}"), poll, coffee)
    from django.core.cache import cache

    cache.delete("sidebar")
    html = client.get("/").content.decode()
    assert "Kaante ki takkar" in html and "Trending Opinions" in html and "Chai Pe" in html
