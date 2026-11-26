from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.test import override_settings
from django.utils import timezone

from accounts import otp
from comments.models import Comment
from moderation.models import Report, SiteConfig
from moderation.profanity import contains_profanity
from moderation.services import report
from polls import counters, services
from polls.models import Option, Poll, Topic, Vote

from .conftest import make_user

pytestmark = pytest.mark.django_db


# ---------- voting ----------

def test_one_vote_per_user_db_constraint(poll, user):
    opt = poll.options.first()
    Vote.objects.create(user=user, poll=poll, option=opt)
    with pytest.raises(IntegrityError):
        Vote.objects.create(user=user, poll=poll, option=opt)


def test_cast_vote_counts_and_is_idempotent(poll, user):
    chai, coffee = poll.options.all()
    services.cast_vote(user, poll, chai)
    services.cast_vote(user, poll, chai)
    rows, total = services.results(poll)
    assert total == 1
    assert rows[0]["pct"] == 100 and rows[1]["pct"] == 0


def test_change_vote_within_window(poll, user):
    chai, coffee = poll.options.all()
    services.cast_vote(user, poll, chai)
    services.cast_vote(user, poll, coffee)
    chai.refresh_from_db(); coffee.refresh_from_db()
    assert (chai.vote_count, coffee.vote_count) == (0, 1)
    assert Vote.objects.get(user=user, poll=poll).option == coffee


def test_change_vote_after_window_rejected(poll, user):
    chai, coffee = poll.options.all()
    services.cast_vote(user, poll, chai)
    Vote.objects.filter(user=user).update(created_at=timezone.now() - timedelta(minutes=6))
    with pytest.raises(services.VoteError):
        services.cast_vote(user, poll, coffee)


def test_cannot_vote_on_hidden_poll(poll, user):
    poll.status = Poll.HIDDEN
    poll.save()
    with pytest.raises(services.VoteError):
        services.cast_vote(user, poll, poll.options.first())


@override_settings(VOTE_COUNTER_BACKEND="redis")
def test_redis_style_counters_flush(poll, user, django_capture_on_commit_callbacks):
    chai = poll.options.first()
    with django_capture_on_commit_callbacks(execute=True):
        services.cast_vote(user, poll, chai)
    chai.refresh_from_db()
    assert chai.vote_count == 0                      # not yet synced
    assert counters.counts_for([chai])[chai.id] == 1  # but displayed correctly
    counters.flush([chai.id])
    chai.refresh_from_db()
    assert chai.vote_count == 1
    assert counters.pending([chai.id]) == {chai.id: 0}


def test_vote_view_requires_login(client, poll):
    resp = client.post(f"/p/{poll.id}/vote/", {"option": poll.options.first().id})
    assert resp.status_code == 302 and "/login/" in resp["Location"]


def test_vote_view_returns_results(client, poll, user):
    client.force_login(user)
    resp = client.post(f"/p/{poll.id}/vote/", {"option": poll.options.first().id}, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert "Aapki raay" in resp.content.decode()


# ---------- asking ----------

def _ask_data(topic, q="Kya cricket ko school mein compulsory karna chahiye?"):
    return {"question": q, "option1": "Haan", "option2": "Nahi", "topic": topic.id, "lang": "hinglish"}


def test_ask_creates_poll(client, user, topic):
    client.force_login(user)
    resp = client.post("/ask/", _ask_data(topic))
    assert resp.status_code == 302
    p = Poll.objects.get()
    assert p.options.count() == 2


def test_ask_limit_10_per_day(client, user, topic):
    client.force_login(user)
    for i in range(10):
        Poll.objects.create(author=user, question=f"Sawaal number {i} kya hai?", topic=topic)
    resp = client.post("/ask/", _ask_data(topic))
    assert resp.status_code == 200
    assert "Aaj ke 10 sawaal ho gaye" in resp.content.decode()
    assert Poll.objects.count() == 10


def test_ask_rejects_profanity(client, user, topic):
    client.force_login(user)
    resp = client.post("/ask/", _ask_data(topic, "Ye sab chutiya log kaun hain bhai?"))
    assert resp.status_code == 200
    assert not Poll.objects.exists()


def test_election_switch_blocks_rajneeti(client, user):
    client.force_login(user)
    raj = Topic.objects.create(name="Rajneeti", slug="rajneeti", is_election=True)
    cfg = SiteConfig.get()
    cfg.election_polls_disabled = True
    cfg.save()
    client.post("/ask/", _ask_data(raj, "Agla PM kaun hona chahiye is baar?"))
    assert not Poll.objects.exists()


# ---------- moderation ----------

@pytest.mark.parametrize("text", ["fuuuck this", "F.U.C.K", "madarchod", "bh0sdike", "ये चूतिया है", "BC kya hai ye"])
def test_profanity_detected(text):
    assert contains_profanity(text)


@pytest.mark.parametrize("text", ["Chai ya coffee?", "Chhod do yaar", "Assam ki chai", "London trip", "Kamaal ka match"])
def test_profanity_clean(text):
    assert not contains_profanity(text)


def test_auto_hide_after_5_reports(poll):
    for i in range(4):
        report(make_user(f"r{i}"), poll, "spam")
    poll.refresh_from_db()
    assert poll.status == Poll.ACTIVE
    report(make_user("r5"), poll, "spam")
    poll.refresh_from_db()
    assert poll.status == Poll.HIDDEN


def test_duplicate_report_not_counted(poll, user):
    report(user, poll, "spam")
    created, _ = report(user, poll, "spam")
    assert not created
    assert Report.objects.count() == 1


# ---------- comments ----------

def test_comment_and_reply(client, poll, user):
    client.force_login(user)
    client.post(f"/p/{poll.id}/comment/", {"text": "Chai hi asli cheez hai"})
    parent = Comment.objects.get()
    client.post(f"/p/{poll.id}/comment/", {"text": "Sahi baat", "parent": parent.id})
    assert Comment.objects.filter(parent=parent).count() == 1


def test_comment_reaction_toggle_and_switch(client, poll, user):
    from comments.models import Reaction

    c = Comment.objects.create(poll=poll, author=user, text="hello")
    client.force_login(user)
    client.post(f"/react/comment/{c.id}/", {"emoji": "wah"})
    c.refresh_from_db(); assert c.likes == 1
    client.post(f"/react/comment/{c.id}/", {"emoji": "haha"})  # switch, still one reaction
    c.refresh_from_db(); assert c.likes == 1
    assert Reaction.objects.get(comment=c).kind == "haha"
    client.post(f"/react/comment/{c.id}/", {"emoji": "haha"})  # same again removes
    c.refresh_from_db(); assert c.likes == 0


def test_poll_reaction_and_bad_emoji(client, poll, user):
    from comments.models import Reaction

    client.force_login(user)
    resp = client.post(f"/react/poll/{poll.id}/", {"emoji": "dil"})
    assert resp.status_code == 200 and "❤️" in resp.content.decode()
    client.post(f"/react/poll/{poll.id}/", {"emoji": "nope"})
    assert Reaction.objects.filter(poll=poll).count() == 1


def test_sticker_comment(client, poll, user):
    client.force_login(user)
    resp = client.post(f"/p/{poll.id}/comment/", {"text": "", "sticker": "chai"})
    c = Comment.objects.get()
    assert c.sticker == "chai" and c.text == ""
    assert "Chai pe charcha?" in resp.content.decode()


def test_empty_comment_without_sticker_rejected(client, poll, user):
    client.force_login(user)
    client.post(f"/p/{poll.id}/comment/", {"text": " ", "sticker": "fake"})
    assert not Comment.objects.exists()


# ---------- Aaj Ka Sawaal ----------

def test_streak(poll, user):
    poll.is_daily = True
    poll.daily_date = timezone.localdate()
    poll.save()
    user.last_daily_vote = poll.daily_date - timedelta(days=1)
    user.streak = 3
    user.save()
    services.cast_vote(user, poll, poll.options.first())
    user.refresh_from_db()
    assert user.streak == 4 and user.current_streak == 4


def test_streak_resets_after_gap(poll, user):
    poll.is_daily, poll.daily_date = True, timezone.localdate()
    poll.save()
    user.last_daily_vote, user.streak = poll.daily_date - timedelta(days=3), 7
    user.save()
    services.cast_vote(user, poll, poll.options.first())
    user.refresh_from_db()
    assert user.streak == 1


def test_daily_insight_friends(poll, user):
    from accounts.models import Follow

    friend = make_user("ravi")
    Follow.objects.create(follower=user, following=friend)
    chai = poll.options.first()
    services.cast_vote(friend, poll, chai)
    services.cast_vote(user, poll, chai)
    info = services.daily_insight(poll, user)
    assert info["pct"] == 100 and info["friends_same"] == 1


def test_scheduled_daily_publishes_after_8pm(user, topic):
    yesterday = timezone.localdate() - timedelta(days=1)
    p = Poll.objects.create(author=user, question="Kal ka sawaal kya tha?", topic=topic,
                            is_daily=True, daily_date=yesterday, status=Poll.SCHEDULED)
    services.publish_due_daily()
    p.refresh_from_db()
    assert p.status == Poll.ACTIVE


# ---------- pages ----------

def test_pages_render(client, poll):
    for url in ["/", "/?tab=new", "/trending/", f"/t/{poll.topic.slug}/", f"/p/{poll.id}/", "/aaj/",
                "/login/", "/terms/", "/privacy/", "/grievance/", f"/u/{poll.author.username}/"]:
        assert client.get(url).status_code == 200, url


def test_logged_out_cannot_see_results(client, poll, user):
    services.cast_vote(user, poll, poll.options.first())
    html = client.get(f"/p/{poll.id}/").content.decode()
    assert "login karein" in html and "data-fill" not in html


def test_og_image(client, poll):
    resp = client.get(f"/p/{poll.id}/og.png")
    assert resp.status_code == 200 and resp["Content-Type"] == "image/png"
    assert resp.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_onboarding_redirect(client):
    u = make_user("newbie", city="", age_group="")
    client.force_login(u)
    resp = client.get("/")
    assert resp.status_code == 302 and resp["Location"].startswith("/onboarding/")


# ---------- OTP ----------

def test_phone_normalize():
    assert otp.normalize_phone("98765 43210") == "+919876543210"
    assert otp.normalize_phone("+91-98765-43210") == "+919876543210"
    assert otp.normalize_phone("12345") is None


def test_otp_flow(client, monkeypatch):
    sent = {}
    monkeypatch.setattr("accounts.sms.ConsoleSMS.send_otp", lambda self, p, c: sent.update(code=c))
    client.post("/login/otp/send/", {"phone": "9876543210"})
    resp = client.post("/login/otp/verify/", {"phone": "9876543210", "code": "000000" if sent["code"] != "000000" else "111111"})
    assert "galat" in resp.content.decode()
    resp = client.post("/login/otp/verify/", {"phone": "9876543210", "code": sent["code"]})
    assert resp.status_code == 200 and resp["HX-Redirect"].startswith("/onboarding/")
