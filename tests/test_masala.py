import pytest

from comments.models import Comment
from polls import masala, services
from polls.models import Option, Poll

from .conftest import make_user

pytestmark = pytest.mark.django_db


def _vote_many(poll, option, n, prefix, **kw):
    users = [make_user(f"{prefix}{i}", **kw) for i in range(n)]
    for u in users:
        services.cast_vote(u, poll, option)
    return users


def test_heat_levels_and_score(poll, user):
    chai, coffee = poll.options.all()
    _vote_many(poll, chai, 5, "h")
    _vote_many(poll, coffee, 5, "k")
    [p] = services.decorate_polls([poll], user)
    # 50/50 split (40) + 10 votes this hour (14) -> "Garam"
    assert p.heat["score"] == 54 and p.heat["key"] == "garam"
    _vote_many(poll, chai, 15, "x")
    _vote_many(poll, coffee, 15, "y")
    for i in range(10):
        Comment.objects.create(poll=poll, author=user, text=f"Bahas {i}")
    p = Poll.objects.feed().get(pk=poll.pk)
    services.decorate_polls([p], user)
    assert p.heat["key"] == "aag"
    assert masala.heat_level(10)["label"] == "Thanda"


def test_cold_when_few_votes(poll, user):
    [p] = services.decorate_polls([poll], user)
    assert p.heat["score"] == 0


def test_aamne_saamne_picks_top_comment_per_side(poll, user):
    chai, coffee = poll.options.all()
    a, b, c = make_user("pa"), make_user("pb"), make_user("pc")
    services.cast_vote(a, poll, chai)
    services.cast_vote(b, poll, chai)
    services.cast_vote(c, poll, coffee)
    Comment.objects.create(poll=poll, author=a, text="Chai se dimaag chalta hai", likes=9)
    Comment.objects.create(poll=poll, author=b, text="Chai sasti hai", likes=2)
    Comment.objects.create(poll=poll, author=c, text="Coffee mein swag hai", likes=4)
    [p] = services.decorate_polls([poll], user)
    assert [s["comment"].text for s in p.face_off] == ["Chai se dimaag chalta hai", "Coffee mein swag hai"]


def test_no_face_off_with_one_side(poll, user):
    a = make_user("solo")
    services.cast_vote(a, poll, poll.options.first())
    Comment.objects.create(poll=poll, author=a, text="Sirf chai")
    [p] = services.decorate_polls([poll], user)
    assert p.face_off is None


def test_jung_gen_z_vs_45_plus(poll, user):
    chai, coffee = poll.options.all()
    _vote_many(poll, coffee, 3, "z", age_group="18-24")
    _vote_many(poll, chai, 3, "o", age_group="60+")
    [p] = services.decorate_polls([poll], user)
    assert p.jung["a_label"] == "Gen Z" and p.jung["a_text"] == "Coffee"
    assert p.jung["b_label"] == "45+ wale" and p.jung["b_text"] == "Chai"


def test_no_jung_when_groups_agree(poll, user):
    chai = poll.options.first()
    _vote_many(poll, chai, 3, "z", age_group="18-24")
    _vote_many(poll, chai, 3, "o", age_group="60+")
    [p] = services.decorate_polls([poll], user)
    assert p.jung is None


def _polls(author, topic, n):
    out = []
    for i in range(n):
        p = Poll.objects.create(author=author, question=f"Soch wala sawaal {i} kya hai?", topic=topic)
        out.append((p, Option.objects.create(poll=p, text="A", order=0), Option.objects.create(poll=p, text="B", order=1)))
    return out


def test_soch_milao(user, topic):
    me, twin, rival = make_user("me"), make_user("twin"), make_user("rival")
    polls = _polls(user, topic, 4)
    for i, (p, a, b) in enumerate(polls):
        services.cast_vote(me, p, a)
        services.cast_vote(twin, p, a if i < 3 else b)   # 3/4 same
        services.cast_vote(rival, p, b)                  # 0/4 same
    m = {x["user_id"]: x for x in masala.soch_matches(me)}
    assert m[twin.id]["pct"] == 75 and m[rival.id]["pct"] == 0
    between = masala.soch_between(me, rival)
    assert between["pct"] == 0 and len(between["fights"]) == 3


def test_soch_on_card_says_ulta(user, topic):
    me, twin = make_user("me2"), make_user("twin2")
    polls = _polls(user, topic, 4)
    for p, a, b in polls[:3]:
        services.cast_vote(me, p, a)
        services.cast_vote(twin, p, a)
    p, a, b = polls[3]
    services.cast_vote(me, p, a)
    services.cast_vote(twin, p, b)
    p = Poll.objects.feed().get(pk=p.pk)
    services.decorate_polls([p], me)
    assert p.soch["user"] == twin and p.soch["same"] is False and p.soch["their_text"] == "B"


def test_garam_tab_and_profile_render(client, poll, user):
    chai, coffee = poll.options.all()
    _vote_many(poll, chai, 3, "g")
    _vote_many(poll, coffee, 3, "c")
    html = client.get("/?tab=garam").content.decode()
    assert poll.question in html and "heat-chip" in html
    other = make_user("viewer")
    client.force_login(other)
    assert "Soch milao" in client.get(f"/u/{user.username}/").content.decode()
