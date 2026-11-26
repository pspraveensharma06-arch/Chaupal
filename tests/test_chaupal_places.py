import pytest

from chaupal import services
from chaupal.models import Member, Message, Room

from .conftest import make_user

pytestmark = pytest.mark.django_db


def test_city_panel_creates_famous_places():
    panel = services.city_panel("lucknow")
    assert panel["city"] == "Lucknow" and panel["main"].kind == Room.CITY
    names = {r.place for r in panel["places"]}
    assert {"Hazratganj", "Aminabad", "Chowk"} <= names
    assert all(r.city == "Lucknow" and r.kind == Room.PLACE for r in panel["places"])
    # calling again doesn't duplicate
    services.city_panel("Lucknow")
    assert Room.objects.filter(kind=Room.PLACE, city="Lucknow").count() == len(names)


def test_unknown_city_has_no_famous_places_but_main_room():
    panel = services.city_panel("sitapur")
    assert panel["city"] == "Sitapur" and panel["places"] == []


def test_pick_city_htmx(client):
    html = client.get("/chaupal/chuno/?shehar=Delhi").content.decode()
    assert "Delhi ki Chaupal" in html and "Chandni Chowk" in html


def test_add_own_place_joins_and_redirects(client, user):
    client.force_login(user)
    resp = client.post("/chaupal/shehar/Sitapur/jagah/", {"place": "Laharpur Bazaar"})
    room = Room.objects.get(kind=Room.PLACE, city="Sitapur")
    assert room.place == "Laharpur Bazaar" and room.created_by == user
    assert resp["HX-Redirect"] == room.get_absolute_url()
    assert Member.objects.filter(user=user, room=room).exists()


def test_add_place_rejects_bad_names(client, user):
    client.force_login(user)
    client.post("/chaupal/shehar/Patna/jagah/", {"place": "ab"})
    client.post("/chaupal/shehar/Patna/jagah/", {"place": "chutiya chowk"})
    assert not Room.objects.filter(kind=Room.PLACE, city="Patna", created_by=user).exists()


def test_join_toggle_and_my_rooms(client, user):
    room = services.place_room("Delhi", "India Gate")
    client.force_login(user)
    html = client.post(f"/chaupal/{room.slug}/judo/").content.decode()
    assert "Jude hain" in html and "1 sadasya" in html
    mine = services.my_rooms(user)
    assert mine[0].kind == Room.CITY and mine[0].city == "Delhi"   # own city first
    assert room in mine
    client.post(f"/chaupal/{room.slug}/judo/")
    assert not Member.objects.filter(user=user, room=room).exists()


def test_speaking_joins_room(user):
    room = services.place_room("Pune", "FC Road")
    services.post(room, user, Message.TEXT, "Vada pav kahan achha milta hai?")
    assert services.is_member(user, room)


def test_charcha_page_and_sidebar(client, user):
    room = services.place_room("Lucknow", "Aminabad")
    services.post(room, make_user("talker"), Message.TEXT, "Aminabad mein bheed")
    client.force_login(user)
    html = client.get("/chaupal/").content.decode()
    assert "Kis chaupal mein baithna hai?" in html and "Meri chaupalein" in html
    assert "Shehar ki chaupal" in html and "Shehron ki ladai" not in html
    services.city_panel("Lucknow")  # creates Lucknow's other famous places
    room_html = client.get(room.get_absolute_url()).content.decode()
    assert "Judiye" in room_html and "Paas ki chaupal" in room_html and "Hazratganj" in room_html
