import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import Follow, User
from accounts.gamification import award_trending
from accounts.models import DEMO_USER
from comments.models import REACTIONS, STICKERS, Comment, Reaction
from moderation.models import SiteConfig
from polls import services
from polls.models import Option, Poll, Topic, Vote

TOPICS = [("Rajneeti", True), ("Cricket", False), ("Bollywood", False), ("Shiksha", False),
          ("Tech", False), ("Shehar", False), ("Naukri", False), ("Khaana", False), ("Rishte", False)]

USERS = [
    ("aarav", "Aarav Sharma", "Delhi", "25-34"), ("priya", "Priya Iyer", "Chennai", "18-24"),
    ("rohan", "Rohan Patil", "Pune", "25-34"), ("fatima", "Fatima Khan", "Lucknow", "35-44"),
    ("arjun", "Arjun Reddy", "Hyderabad", "18-24"), ("meera", "Meera Das", "Kolkata", "45-59"),
    ("kabir", "Kabir Singh", "Chandigarh", "25-34"), ("ananya", "Ananya Gupta", "Bengaluru", "18-24"),
    ("vikram", "Vikram Joshi", "Jaipur", "35-44"), ("sana", "Sana Sheikh", "Mumbai", "25-34"),
    ("dev", "Dev Mishra", "Patna", "60+"), ("isha", "Isha Nair", "Kochi", "18-24"),
    ("ramesh", "Ramesh Yadav", "Sitapur", "35-44"), ("sunita", "Sunita Devi", "Barabanki", "25-34"),
    ("manoj", "Manoj Kumar", "Gaya", "45-59"), ("pooja", "Pooja Meena", "Alwar", "18-24"),
]
METROS = {"Delhi", "Mumbai", "Bengaluru", "Chennai", "Kolkata", "Hyderabad", "Pune"}
VILLAGES = {"Sitapur", "Barabanki"}
TOWNS = {"Gaya", "Alwar"}


def area_for(city):
    if city in METROS:
        return "metro"
    if city in VILLAGES:
        return "gaon"
    if city in TOWNS:
        return "kasba"
    return "shehar"

POLLS = [
    ("Kya office mein 4 din ka work week hona chahiye?", "Naukri", ["Haan, bilkul", "Nahi, 5 din theek hai", "Depend karta hai"]),
    ("World Cup 2027 mein India ka captain kaun hona chahiye?", "Cricket", ["Rohit Sharma", "Shubman Gill", "Hardik Pandya", "Koi naya chehra"]),
    ("Aapke shehar mein sabse badi problem kya hai?", "Shehar", ["Traffic", "Pollution", "Paani", "Mehngai"]),
    ("Kya schools mein coding compulsory honi chahiye?", "Shiksha", ["Haan, class 6 se", "Sirf optional", "Nahi"]),
    ("Theatre ya OTT: naya film kahan dekhna pasand hai?", "Bollywood", ["Theatre", "OTT", "Dono"]),
    ("AI se aapki naukri ko khatra lagta hai?", "Tech", ["Haan, bahut", "Thoda sa", "Bilkul nahi"]),
    ("Vote dene ki umar 16 kar deni chahiye?", "Rajneeti", ["Haan", "Nahi"]),
    ("Best street food kaunsa hai?", "Khaana", ["Pani puri", "Vada pav", "Momos", "Chole bhature"]),
    ("Arranged ya love marriage, aaj ke zamane mein kya behtar hai?", "Rishte", ["Arranged", "Love", "Dono mein koi farak nahi"]),
    ("Kya metro shehron mein ghar kharidna ab sahi faisla hai?", "Naukri", ["Haan, kharido", "Nahi, kiraye pe raho", "Pata nahi"]),
]

DAILY = ("Kya cricket ko Olympics mein India ka medal pakka hai?", "Cricket", ["Haan, gold pakka", "Medal milega, gold nahi", "Nahi"])

COMMENTS = [
    "Bilkul sahi sawaal hai, iss pe baat honi chahiye.",
    "Mere hisaab se dono taraf ke apne fayde hain.",
    "Hamare shehar mein toh ye roz ki baat hai.",
    "Data dekh ke hairani hui, socha nahi tha itne log agree karenge.",
    "Asli mudda toh kuch aur hai yaar.",
    "Main pehle kuch aur sochta tha, ab mann badal raha hai.",
]


class Command(BaseCommand):
    help = "Create sample topics, users, 10 polls with votes and comments, and an Aaj Ka Sawaal."

    def add_arguments(self, parser):
        parser.add_argument("--fresh", action="store_true", help="Delete existing polls first")

    @transaction.atomic
    def handle(self, *args, fresh=False, **opts):
        random.seed(42)
        if fresh:
            Poll.objects.all().delete()

        topics = {}
        for name, election in TOPICS:
            topics[name], _ = Topic.objects.get_or_create(
                slug=slugify(name), defaults={"name": name, "is_election": election})
        SiteConfig.get()

        users = []
        for username, name, city, age in USERS:
            u, created = User.objects.get_or_create(username=username, defaults={
                "first_name": name.split()[0], "last_name": name.split()[1], "city": city, "age_group": age})
            if created:
                u.set_unusable_password()
            u.area = u.area or area_for(city)
            u.save()
            users.append(u)
        for u in users:
            for other in random.sample(users, 4):
                if other != u:
                    Follow.objects.get_or_create(follower=u, following=other)

        demo, created = User.objects.get_or_create(username=DEMO_USER["username"], defaults=DEMO_USER)
        if created:
            demo.set_unusable_password()
            demo.save()

        now = timezone.now()
        created_polls = []
        for i, (q, topic, opts_) in enumerate(POLLS):
            if Poll.objects.filter(question=q).exists():
                continue
            # the first question belongs to the demo account so it can show a Trending inaam
            author = demo if i == 0 else users[i % len(users)]
            poll = Poll.objects.create(author=author, question=q, topic=topics[topic],
                                       city=author.city if topic == "Shehar" else "")
            hours_ago = 48 if i < 3 else random.randint(1, 72)
            Poll.objects.filter(pk=poll.pk).update(created_at=now - timedelta(hours=hours_ago))
            for j, t in enumerate(opts_):
                Option.objects.create(poll=poll, text=t, order=j)
            created_polls.append(poll)

        if not Poll.objects.filter(is_daily=True).exists():
            q, topic, opts_ = DAILY
            daily = Poll.objects.create(author=users[0], question=q, topic=topics[topic], is_daily=True,
                                        daily_date=timezone.localdate())
            for j, t in enumerate(opts_):
                Option.objects.create(poll=daily, text=t, order=j)
            created_polls.append(daily)

        # Votes: weighted so results look realistic; villages lean differently from cities
        reaction_keys = [k for k, _, _ in REACTIONS]
        for poll in created_polls:
            options = list(poll.options.all())
            urban_w = [random.randint(1, 6) for _ in options]
            rural_w = list(reversed(urban_w))
            for u in users:
                if random.random() < 0.85:
                    weights = rural_w if u.area in ("gaon", "kasba") else urban_w
                    Vote.objects.create(user=u, poll=poll, option=random.choices(options, weights)[0])
            for o in options:
                Option.objects.filter(pk=o.pk).update(vote_count=Vote.objects.filter(option=o).count())

            for u in random.sample(users, random.randint(3, 9)):
                Reaction.objects.create(user=u, poll=poll, kind=random.choice(reaction_keys))

            for _ in range(random.randint(1, 4)):
                if random.random() < 0.3:
                    c = Comment.objects.create(poll=poll, author=random.choice(users), sticker=random.choice(STICKERS)[0])
                else:
                    c = Comment.objects.create(poll=poll, author=random.choice(users), text=random.choice(COMMENTS))
                for u in random.sample(users, random.randint(0, 6)):
                    Reaction.objects.create(user=u, comment=c, kind=random.choice(reaction_keys))
                Comment.objects.filter(pk=c.pk).update(likes=c.reactions.count())
                if random.random() < 0.5:
                    Comment.objects.create(poll=poll, author=random.choice(users), parent=c,
                                           text=random.choice(COMMENTS))

        # Yesterday's Trending inaam: move most votes of the first 3 questions to yesterday and award it
        yesterday = timezone.localdate() - timedelta(days=1)
        y_time = timezone.make_aware(datetime.combine(yesterday, time(18, 0)))
        for share, poll in zip((1.0, 0.8, 0.6), created_polls[:3]):
            ids = list(Vote.objects.filter(poll=poll).values_list("id", flat=True))
            Vote.objects.filter(id__in=ids[: max(1, int(len(ids) * share))]).update(created_at=y_time)
        won = award_trending(yesterday)

        services.publish_due_daily()
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(created_polls)} polls, {len(users)} users, {len(topics)} topics, "
            f"{len(won)} trending inaam for {yesterday}. Demo login: '{demo.username}'."))
