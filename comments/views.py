from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from accounts import chitthi
from moderation.profanity import contains_profanity
from polls.models import Poll

from . import reactions
from .models import REACTION_MAP, STICKER_MAP, Comment
from .services import stance_counts, thread_for


@login_required
@require_POST
@ratelimit(key="user", rate="20/m", method="POST", block=True)
def add_comment(request, pk):
    poll = get_object_or_404(Poll.objects.visible(), pk=pk)
    text = " ".join((request.POST.get("text") or "").split())[:500]
    sticker = request.POST.get("sticker", "")
    if sticker not in STICKER_MAP:
        sticker = ""
    audio = request.FILES.get("audio")
    error = None
    if not poll.allow_comments:
        error = "Is sawaal pe charcha band hai."
    elif audio and (not (audio.content_type or "").startswith("audio/") or audio.size > MAX_AUDIO_BYTES):
        error = "Awaaz record nahi hui ya bahut lambi hai (1 minute tak)."
    elif not sticker and not audio and len(text) < 2:
        error = "Kuch toh likhiye, bolkar bhejiye, ya sticker bhejiye."
    elif text and contains_profanity(text):
        error = "Comment mein apshabd hain. Kripya bhasha saaf rakhein."
    else:
        parent = reply_to = None
        if request.POST.get("parent"):
            reply_to = get_object_or_404(Comment, pk=request.POST["parent"], poll=poll, status=Comment.ACTIVE)
            parent = reply_to.parent or reply_to  # keep threads two levels deep, but remember who we answer
        try:
            seconds = max(1, min(60, int(float(request.POST.get("seconds", 0) or 0)))) if audio else 0
        except ValueError:
            seconds = 1
        c = Comment.objects.create(poll=poll, author=request.user, parent=parent, reply_to=reply_to, text=text,
                                   sticker=sticker, audio=audio or "", audio_seconds=seconds, lang=request.user.lang)
        chitthi.on_comment(c)
    comments = thread_for(poll, request.user)
    return render(request, "comments/_thread.html", {
        "poll": poll, "comments": comments, "sides": stance_counts(comments, poll), "comment_error": error,
    })


TARGETS = {"poll": (Poll, "poll"), "comment": (Comment, "comment")}
MAX_AUDIO_BYTES = 2 * 1024 * 1024


@login_required
@require_POST
@ratelimit(key="user", rate="60/m", method="POST", block=True)
def react(request, kind, pk):
    if kind not in TARGETS:
        raise Http404
    model, field = TARGETS[kind]
    obj = get_object_or_404(model, pk=pk, status="active")
    emoji = request.POST.get("emoji")
    if emoji in REACTION_MAP:
        reactions.toggle(request.user, obj, field, emoji)
    reactions.summarize([obj], field, request.user)
    return render(request, "comments/_reactions.html", {"obj": obj, "kind": kind})
