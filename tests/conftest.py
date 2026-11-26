import pytest
from django.core.cache import cache

from accounts.models import User
from polls.models import Option, Poll, Topic


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def topic(db):
    return Topic.objects.create(name="Cricket", slug="cricket")


def make_user(username, **kw):
    defaults = {"first_name": username.title(), "city": "Delhi", "age_group": "25-34"}
    defaults.update(kw)
    return User.objects.create(username=username, **defaults)


@pytest.fixture
def user(db):
    return make_user("asha")


@pytest.fixture
def poll(db, user, topic):
    p = Poll.objects.create(author=user, question="Kya chai coffee se behtar hai?", topic=topic)
    Option.objects.create(poll=p, text="Chai", order=0)
    Option.objects.create(poll=p, text="Coffee", order=1)
    return p
