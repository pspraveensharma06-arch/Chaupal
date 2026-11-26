from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from chaupal.models import Message as ChaupalMessage
from comments.models import Comment
from polls.models import Poll

from .models import REASONS
from .services import report

TARGETS = {"poll": Poll, "comment": Comment, "message": ChaupalMessage}


@login_required
@require_POST
@ratelimit(key="user", rate="30/h", method="POST", block=True)
def report_view(request, kind, pk):
    model = TARGETS.get(kind)
    if model is None:
        raise Http404
    obj = get_object_or_404(model, pk=pk)
    reason = request.POST.get("reason", "other")
    if reason not in dict(REASONS):
        reason = "other"
    with transaction.atomic():
        created, _ = report(request.user, obj, reason)
    return render(request, "moderation/_reported.html", {"created": created})
