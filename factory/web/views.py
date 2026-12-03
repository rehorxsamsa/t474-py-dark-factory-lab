"""Server-rendered pages of the dashboard."""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from core.git_hosting import CiStatus, GitHostingError, PullRequest
from core.run_machine import InvalidTransitionError, RunState
from web import services
from web.container import AVAILABLE_RUNNERS, build_git_hosting, recording_for
from web.forms import TicketForm
from web.models import AgentCall, Run, Ticket


def is_htmx(request: HttpRequest) -> bool:
    """HTMX polling asks only for the live fragment of a page."""
    return request.headers.get("HX-Request") == "true"


def home(request: HttpRequest) -> HttpResponse:
    runs = list(Run.objects.select_related("ticket")[:20])
    live = any(RunState(run.state).needs_agent for run in runs)
    if is_htmx(request):
        return render(request, "web/_runs.html", {"runs": runs, "live": live})
    context = {
        "tickets": Ticket.objects.all()[:20],
        "runs": runs,
        "live": live,
        "runner_choices": runner_choices(),
        "default_runner": settings.AGENT_RUNNER,
    }
    return render(request, "web/home.html", context)


@require_http_methods(["GET", "POST"])
def ticket_new(request: HttpRequest) -> HttpResponse:
    form = TicketForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = services.TicketInput(**form.cleaned_data)
        try:
            _, run = services.submit_ticket(data)
        except services.FactoryStoppedError:
            form.add_error(None, "Továrna je zastavená (kill switch). Nejdřív ji uvolni.")
            return render(request, "web/ticket_form.html", {"form": form}, status=409)
        return redirect("run_detail", run_id=run.id)
    return render(request, "web/ticket_form.html", {"form": form})


def run_detail(request: HttpRequest, run_id: int, error: str = "") -> HttpResponse:
    run = get_object_or_404(Run.objects.select_related("ticket"), pk=run_id)
    steps = list(run.steps.all())
    calls = {call.step_id: call for call in AgentCall.objects.filter(step__run=run)}
    timeline = [(step, calls.get(step.pk)) for step in steps]
    status = 409 if error else 200
    ci_status = ci_status_of(run)
    context = {
        "run": run,
        "timeline": timeline,
        "error": error,
        "runner_choices": runner_choices(),
        "ci_status": ci_status,
        "recording": recording_for(run.ticket.title) if run.agent_runner == "replay" else None,
        # keep refreshing while agents work and while CI of the open PR still runs
        "live": RunState(run.state).needs_agent or ci_status == CiStatus.PENDING.value,
    }
    template = "web/_run_live.html" if is_htmx(request) else "web/run_detail.html"
    return render(request, template, context, status=status)


@require_POST
def run_merge(request: HttpRequest, run_id: int) -> HttpResponse:
    get_object_or_404(Run, pk=run_id)
    try:
        services.approve_merge(run_id)
    except InvalidTransitionError:
        return run_detail(request, run_id, error="Mergnout jde jen běh s otevřeným PR.")
    except GitHostingError as exc:
        return run_detail(request, run_id, error=f"Git hosting selhal: {exc}")
    return redirect("run_detail", run_id=run_id)


@require_POST
def ticket_replay(request: HttpRequest, ticket_id: int) -> HttpResponse:
    ticket = get_object_or_404(Ticket, pk=ticket_id)
    try:
        run = services.replay_ticket(ticket, request.POST.get("runner") or None)
    except services.UnknownRunnerError:
        return HttpResponseBadRequest("Neznámá nebo nedostupná varianta agentů.")
    except services.FactoryStoppedError:
        return HttpResponse("Továrna je zastavená (kill switch).", status=409)
    except services.ActiveRunError:
        latest = ticket.runs.order_by("-id").first()
        target = latest.pk if latest else 0
        return run_detail(request, target, error="Ticket už má rozpracovaný běh.")
    return redirect("run_detail", run_id=run.id)


def runner_choices() -> list[tuple[str, str]]:
    """Variants offered for a replay (A/B comparison), labelled as in the model."""
    labels = dict(Run._meta.get_field("agent_runner").choices or [])
    return [(value, str(labels.get(value, value))) for value in AVAILABLE_RUNNERS]


def ci_status_of(run: Run) -> str | None:
    """CI state of an open pull request in Gitea, for the dashboard; None when not applicable."""
    if run.state != "pr_open" or run.pr_number is None or run.pr_url.startswith("fake://"):
        return None
    pr = PullRequest(number=run.pr_number, url=run.pr_url, branch=run.pr_branch)
    try:
        return build_git_hosting("gitea").ci_status(pr).value
    except (GitHostingError, ImproperlyConfigured):
        return "unknown"


@require_POST
def kill_switch(request: HttpRequest) -> HttpResponse:
    services.kill_switch()
    return redirect("home")


@require_POST
def release_kill_switch(request: HttpRequest) -> HttpResponse:
    services.release_kill_switch()
    return redirect("home")
