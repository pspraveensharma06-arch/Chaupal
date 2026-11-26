from datetime import datetime, time, timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from accounts.gamification import PRIZES, award_trending, points_for, trending_race
from accounts.models import Reward, User
from polls import services
from polls.models import Option, Poll, Vote

from .conftest import make_user

pytestmark = pytest.mark.django_db


def _poll(author, topic, q):
    p = Poll.objects.create(author=author, question=q, topic=topic)
    Option.objects.create(poll=p, text="Haan", order=0)
    Option.objects.create(poll=p, text="Nahi", order=1)
    return p


def _votes(poll, n, prefix):
    for i in range(n):
        services.cast_vote(make_user(f"{prefix}{i}"), poll, poll.options.first())


def test_trending_race_and_awards(topic):
    a, b, c = make_user("ana"), make_user("bob"), make_user("chu")
    pa = _poll(a, topic, "Pehla sawaal kya hai yaar?")
    pb = _poll(b, topic, "Doosra sawaal kya hai yaar?")
    pc = _poll(c, topic, "Teesra sawaal kya hai yaar?")
    _votes(pa, 8, "va")
    _votes(pb, 6, "vb")
    _votes(pc, 3, "vc")          # below the 5-vote minimum
    race = trending_race()
    assert [r["poll"] for r in race] == [pa, pb, pc]
    assert race[2]["eligible"] is False

    won = award_trending()
    assert [(r.rank, r.user, r.points) for r in won] == [(1, a, PRIZES[1]), (2, b, PRIZES[2])]
    assert award_trending() == []  # idempotent
    assert points_for(a) == 5 + PRIZES[1]   # 1 question asked + prize


def test_old_votes_do_not_count_today(topic):
    a = make_user("old")
    p = _poll(a, topic, "Purana sawaal kya hai yaar?")
    _votes(p, 6, "o")
    yesterday = timezone.localdate() - timedelta(days=1)
    Vote.objects.update(created_at=timezone.make_aware(datetime.combine(yesterday, time(12))))
    assert trending_race() == []
    assert award_trending(yesterday)[0].poll == p


def test_daily_poll_not_in_race(topic):
    p = _poll(make_user("adm"), topic, "Aaj ka sawaal kya hai yaar?")
    p.is_daily, p.daily_date = True, timezone.localdate()
    p.save()
    _votes(p, 6, "d")
    assert trending_race() == []


def test_reward_shows_on_card_and_banner(client, topic):
    a = make_user("winner")
    p = _poll(a, topic, "Jeetne wala sawaal kya hai?")
    _votes(p, 5, "w")
    award_trending()
    client.force_login(a)
    html = client.get("/").content.decode()
    assert "#1 Trending" in html and "Badhai ho!" in html


def test_demo_login(client):
    resp = client.post("/login/demo/", {"next": "/trending/"})
    assert resp.status_code == 302 and resp["Location"] == "/trending/"
    u = User.objects.get(username="demo")
    assert u.is_onboarded and not u.is_staff
    assert client.get("/").status_code == 200   # no onboarding redirect


@override_settings(DEMO_LOGIN=False)
def test_demo_login_off(client):
    assert client.post("/login/demo/").status_code == 404
    assert "Demo login" not in client.get("/login/").content.decode()
