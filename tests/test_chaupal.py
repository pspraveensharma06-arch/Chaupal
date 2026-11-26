import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.gamification import points_for
from chaupal import services
from chaupal.models import Chai, HaathVote, Message, Room

from .conftest import make_user

pytestmark = pytest.mark.django_db


def test_rooms_created_once(poll, topic):
    assert services.city_room("Lucknow") == services.city_room("Lucknow")
    assert services.topic_room(topic).slug == "topic-cricket"
    r = services.poll_room(poll)
    assert r.kind == Room.POLL and services.mudda_for(r) == (poll.question, poll)


def test_say_text_and_profanity(client, user):
    room = services.city_room("Delhi")
    client.force_login(user)
    resp = client.post(f"/chaupal/{room.slug}/bolo/", {"text": "Aaj chai pe kya charcha?"})
    assert resp.status_code == 200 and "Aaj chai pe kya charcha?" in resp.content.decode()
    resp = client.post(f"/chaupal/{room.slug}/bolo/", {"text": "tu chutiya hai"})
    assert resp.status_code == 400
    assert Message.objects.count() == 1
    room.refresh_from_db()
    assert room.last_active is not None


def test_haath_uthao(client, user):
    room = services.city_room("Patna")
    client.force_login(user)
    client.post(f"/chaupal/{room.slug}/bolo/", {"kind": "haath", "text": "Mandi ke daam badhne chahiye?",
                                                 "opt1": "Haan", "opt2": "Nahi"})
    m = Message.objects.get(kind="haath")
    assert m.options == ["Haan", "Nahi"]
    client.post(f"/chaupal/m/{m.id}/haath/", {"choice": 1})
    client.post(f"/chaupal/m/{m.id}/haath/", {"choice": 0})  # only first one counts
    assert HaathVote.objects.get(message=m).choice == 1


def test_chai_rules_and_points(client, user):
    room = services.city_room("Jaipur")
    other = make_user("dost")
    m = services.post(room, user, Message.TEXT, "Badhiya point")
    client.force_login(user)
    client.post(f"/chaupal/m/{m.id}/chai/")       # can't chai yourself
    assert Chai.objects.count() == 0
    client.force_login(other)
    client.post(f"/chaupal/m/{m.id}/chai/")
    client.post(f"/chaupal/m/{m.id}/chai/")       # only once
    m.refresh_from_db()
    assert m.chai_count == 1
    assert services.sarpanch(room)["user"] == user
    assert points_for(user) == 2                  # 1 chai received


def test_presence():
    services.join(1, 10)
    services.join(1, 11)
    services.leave(1, 10)
    assert services.present_ids(1) == [11]


def test_voice_note(client, user):
    room = services.city_room("Kochi")
    client.force_login(user)
    audio = SimpleUploadedFile("a.webm", b"\x1aE\xdf\xa3fake", content_type="audio/webm")
    resp = client.post(f"/chaupal/{room.slug}/awaaz/", {"audio": audio, "seconds": "7"})
    assert resp.status_code == 200 and "<audio" in resp.content.decode()
    m = Message.objects.get(kind="voice")
    assert m.voice_seconds == 7
    bad = SimpleUploadedFile("a.txt", b"hello", content_type="text/plain")
    assert client.post(f"/chaupal/{room.slug}/awaaz/", {"audio": bad}).status_code == 400
    m.voice.delete()


def test_pages(client, user, poll):
    room = services.city_room("Lucknow")
    services.post(room, user, Message.TEXT, "Namaste chaupal")
    assert client.get("/chaupal/").status_code == 200
    html = client.get(room.get_absolute_url()).content.decode()
    assert "Namaste chaupal" in html and "login karein" in html
    assert client.get(f"/chaupal/sawaal/{poll.id}/").status_code == 302
    assert client.get("/chaupal/shehar/Indore/").status_code == 302


def test_report_message_hides_after_five(user):
    from moderation.services import report

    room = services.city_room("Surat")
    m = services.post(room, user, Message.TEXT, "Spam spam")
    for i in range(5):
        report(make_user(f"r{i}"), m, "spam")
    m.refresh_from_db()
    assert m.status == "hidden"
