import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from chaupal import services
from chaupal.models import Chai, HaathVote, Message, Room
from polls.models import Poll, Topic

TALK = {
    "Lucknow": [
        "Bhai aaj Hazratganj mein itna jam tha, metro hi sahi hai ab",
        "Metro sahi hai par last mile ka kya? Auto wale manmaani karte hain",
        "Sahi baat hai, e-rickshaw wale bhi 20 ki jagah 40 maang rahe",
        "Ek chai aur ho jaye ☕ phir baat karte hain mehngai pe",
        "Mehngai ka toh pucho mat, tamatar phir 80 pe pahunch gaya",
        "Gaon mein toh 30 ka mil raha hai, mandi tak pahunchte pahunchte daam double",
        "Wahi toh! Kisan ko kuch nahi milta, beech wale kha jaate hain",
    ],
    "Delhi": [
        "AQI 400 paar, school phir band honge kya?",
        "Har saal yahi drama, permanent solution kab aayega",
        "Parali ka bahana har baar, gaadiyon ka dhuan bhi toh hai",
        "Main toh cycle se office jaane laga hoon, sach mein farak padta hai",
    ],
    "Hazratganj": [
        "Ganj mein shaam ko ghoomne ka maza hi alag hai",
        "Parking ki dikkat badh gayi hai, gaadi lekar aana mushkil",
        "Royal Cafe ki basket chaat abhi bhi best hai",
        "Metro se aao, sabse aasaan",
    ],
    "Cricket": [
        "Kal ka match dekha? Last over mein kya chhakka tha!",
        "Bowling abhi bhi weak hai yaar, death overs mein run lut gaye",
        "Naye ladke achha khel rahe hain, chance milna chahiye",
        "World Cup se pehle team settle honi chahiye, roz experiment theek nahi",
    ],
}
HAATH = {
    "Lucknow": ("Kya shehar mein e-rickshaw ka kiraya fix hona chahiye?", ["Haan", "Nahi", "Pata nahi"]),
    "Cricket": ("World Cup mein opener kaun?", ["Rohit", "Gill", "Jaiswal"]),
}


class Command(BaseCommand):
    help = "Add sample chaupal talk (Lucknow, Delhi, Cricket adda, and the hottest question's baithak)."

    @transaction.atomic
    def handle(self, *args, **opts):
        random.seed(7)
        people = list(User.objects.filter(is_active=True, is_staff=False).exclude(username="demo")
                      .exclude(first_name="").exclude(username__startswith="livetest"))
        if len(people) < 4:
            self.stdout.write(self.style.WARNING("Pehle `python manage.py seed` chalayein."))
            return
        rooms = {
            "Lucknow": services.city_room("Lucknow"),
            "Delhi": services.city_room("Delhi"),
            "Hazratganj": services.place_room("Lucknow", "Hazratganj"),
        }
        cricket = Topic.objects.filter(slug="cricket").first()
        if cricket:
            rooms["Cricket"] = services.topic_room(cricket)
        rooms["Lucknow"].mudda = "Shehar mein auto aur e-rickshaw ka kiraya: manmaani ya majboori?"
        rooms["Lucknow"].save(update_fields=["mudda"])

        start = timezone.now() - timedelta(minutes=50)
        made = 0
        for key, lines in TALK.items():
            room = rooms.get(key)
            if not room or room.messages.exists():
                continue
            t = start
            msgs = []
            for line in lines:
                m = Message.objects.create(room=room, author=random.choice(people), text=line)
                services.join_room(m.author, room)
                t += timedelta(minutes=random.randint(2, 6))
                Message.objects.filter(pk=m.pk).update(created_at=t)
                msgs.append(m)
            if key in HAATH:
                q, opts_ = HAATH[key]
                h = Message.objects.create(room=room, author=random.choice(people), kind=Message.HAATH,
                                           text=q, options=opts_)
                for u in random.sample(people, min(9, len(people))):
                    HaathVote.objects.get_or_create(message=h, user=u, defaults={"choice": random.randrange(len(opts_))})
            for m in random.sample(msgs, k=min(4, len(msgs))):
                for u in random.sample(people, random.randint(1, 5)):
                    if u.id != m.author_id:
                        Chai.objects.get_or_create(message=m, giver=u, defaults={"receiver_id": m.author_id})
                Message.objects.filter(pk=m.pk).update(chai_count=m.chais.count())
            Room.objects.filter(pk=room.pk).update(last_active=timezone.now())
            made += len(msgs)

        hot = Poll.objects.visible().filter(is_daily=False).order_by("-created_at").first()
        if hot:
            room = services.poll_room(hot)
            if not room.messages.exists():
                for line in ["Ye sawaal toh ghar ghar ki kahani hai", "Mere ghar mein bhi yahi bahas chalti hai roz",
                             "Dono taraf ke apne point hain, beech ka raasta nikalo"]:
                    Message.objects.create(room=room, author=random.choice(people), text=line)
                    made += 1
                Room.objects.filter(pk=room.pk).update(last_active=timezone.now())
        self.stdout.write(self.style.SUCCESS(f"Chaupal mein {made} baatein daali."))
