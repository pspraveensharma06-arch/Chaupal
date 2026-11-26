from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import Chitthi
from chaupal import services as chaupal
from chaupal.models import Message
from comments.models import Comment
from polls import services
from polls.models import Poll, SavedPoll

from .conftest import make_user

pytestmark = pytest.mark.django_db


def test_votes_fold_into_one_chitthi(poll, user):
    a, b, c = make_user("va"), make_user("vb"), make_user("vc")
    for u in (a, b, c):
        services.cast_vote(u, poll, poll.options.first())
    ch = Chitthi.objects.get(user=user, kind="vote")
    assert ch.count == 3 and ch.text == "Vc aur 2 log ne aapke sawaal pe raay di"


def test_own_vote_no_chitthi(poll, user):
    services.cast_vote(user, poll, poll.options.first())
    assert not Chitthi.objects.exists()


def test_milestone_at_10(poll, user):
    for i in range(10):
        services.cast_vote(make_user(f"m{i}"), poll, poll.options.first())
    assert Chitthi.objects.filter(user=user, kind="milestone", text__contains="10 raay").exists()


def test_reply_with_quote_and_audio_chitthi(client, poll, user):
    ravi, sana = make_user("ravi"), make_user("sana")
    top = Comment.objects.create(poll=poll, author=ravi, text="Chai hi best")
    child = Comment.objects.create(poll=poll, author=sana, text="Bilkul", parent=top, reply_to=top)
    client.force_login(user)
    audio = SimpleUploadedFile("a.webm", b"\x1aE\xdf\xa3fake", content_type="audio/webm")
    resp = client.post(f"/p/{poll.id}/comment/", {"parent": child.id, "audio": audio, "seconds": "9"})
    c = Comment.objects.get(audio__gt="")
    assert c.parent == top and c.reply_to == child and c.audio_seconds == 9  # thread stays 2 deep
    html = resp.content.decode()
    assert "<audio" in html and "reply-quote" in html
    ch = Chitthi.objects.get(user=sana, kind="reply")
    assert ch.is_audio and "awaaz mein" in ch.text
    c.audio.delete()


def test_comment_on_my_poll_and_reaction_and_follow(client, poll, user):
    ravi = make_user("ravi2")
    client.force_login(ravi)
    client.post(f"/p/{poll.id}/comment/", {"text": "Mast sawaal"})
    client.post(f"/react/poll/{poll.id}/", {"emoji": "wah"})
    client.post(f"/u/{user.username}/follow/")
    kinds = set(Chitthi.objects.filter(user=user).values_list("kind", flat=True))
    assert kinds == {"comment", "reaction", "follow"}


def test_chai_chitthi(user):
    room = chaupal.city_room("Agra")
    m = chaupal.post(room, user, Message.TEXT, "Taj ke paas traffic")
    chaupal.give_chai(m, make_user("dost"))
    assert Chitthi.objects.get(user=user, kind="chai").emoji == "☕"


def test_chitthi_page_marks_read_and_badge(client, poll, user):
    services.cast_vote(make_user("x1"), poll, poll.options.first())
    client.force_login(user)
    assert 'ghanti-badge' in client.get("/chitthi/ghanti/").content.decode()
    html = client.get("/chitthi/").content.decode()
    assert "aapke sawaal pe raay di" in html and "unread" in html
    assert not Chitthi.objects.filter(user=user, is_read=False).exists()


def test_closed_poll_rejects_votes(poll, user):
    poll.ends_at = timezone.now() - timedelta(minutes=1)
    poll.save()
    with pytest.raises(services.VoteError):
        services.cast_vote(make_user("late"), poll, poll.options.first())


def test_comments_off(client, poll, user):
    poll.allow_comments = False
    poll.save()
    client.force_login(user)
    client.post(f"/p/{poll.id}/comment/", {"text": "Kuch bolna hai"})
    assert not Comment.objects.exists()


def test_ask_with_image_duration_and_save(client, user, topic):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (2400, 1200), "orange").save(buf, "PNG")
    img = SimpleUploadedFile("p.png", buf.getvalue(), content_type="image/png")
    client.force_login(user)
    resp = client.post("/ask/", {"question": "Kya chai mein adrak zaroori hai?", "option1": "Haan", "option2": "Nahi",
                                 "topic": topic.id, "lang": "hinglish", "duration": "24h", "image": img})
    assert resp.status_code == 302
    p = Poll.objects.get()
    assert p.image and Image.open(p.image).width == 1200
    assert timedelta(hours=23) < p.ends_at - timezone.now() <= timedelta(hours=24)
    assert p.allow_comments is False   # checkbox not sent
    client.post(f"/p/{p.id}/save/")
    assert SavedPoll.objects.filter(user=user, poll=p).exists()
    client.post(f"/p/{p.id}/save/")
    assert not SavedPoll.objects.exists()
    p.image.delete()
