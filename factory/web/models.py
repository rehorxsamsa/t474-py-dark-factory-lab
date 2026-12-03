"""Persistence models. They only store state; the lifecycle rules live in `core`."""

from django.db import models

from core.git_hosting import CiStatus
from core.run_machine import RunState
from core.tickets import TicketStatus


class Ticket(models.Model):
    title = models.CharField("název", max_length=200)
    description = models.TextField("popis")
    steps_to_reproduce = models.TextField("kroky k reprodukci")
    expected_behavior = models.TextField("očekávané chování")
    status = models.CharField(
        "stav",
        max_length=20,
        choices=[(status.value, status.value) for status in TicketStatus],
        default=TicketStatus.NEW.value,
    )
    created_at = models.DateTimeField("vytvořeno", auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = "ticket"
        verbose_name_plural = "tickety"

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"


class Run(models.Model):
    """One pass of a ticket through the factory; replay creates another run."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="runs")
    state = models.CharField("stav", max_length=20, choices=[(s.value, s.value) for s in RunState])
    agent_runner = models.CharField(
        "varianta agentů",
        max_length=10,
        choices=[
            ("fake", "fake – bez modelu"),
            ("api", "A – Messages API"),
            ("sdk", "B – Agent SDK"),
            ("replay", "záznam – bez modelu"),
        ],
        default="fake",
    )
    spec = models.TextField("specifikace", blank=True)
    test_file = models.CharField("reprodukční test", max_length=300, blank=True)
    diff = models.TextField("diff", blank=True)
    feedback = models.TextField("připomínky pro další pokus", blank=True)
    failed_attempts = models.PositiveIntegerField("neúspěšné pokusy v kroku", default=0)
    review_rounds = models.PositiveIntegerField("kola review", default=0)
    holdout_failures = models.PositiveIntegerField("selhání holdoutů", default=0)
    tokens = models.PositiveBigIntegerField("tokeny", default=0)
    cost_usd = models.DecimalField("cena (USD)", max_digits=12, decimal_places=6, default=0)
    pr_number = models.PositiveIntegerField("číslo PR", null=True, blank=True)
    pr_url = models.CharField("URL PR", max_length=500, blank=True)
    pr_branch = models.CharField("větev PR", max_length=200, blank=True)
    end_reason = models.TextField("důvod ukončení", blank=True)
    started_at = models.DateTimeField("začátek")
    finished_at = models.DateTimeField("konec", null=True, blank=True)
    post_merge_ci = models.CharField(
        "CI na main po merge",
        max_length=10,
        blank=True,
        choices=[(s.value, s.value) for s in CiStatus],
    )

    class Meta:
        ordering = ("-started_at", "-id")
        verbose_name = "běh"
        verbose_name_plural = "běhy"

    def __str__(self) -> str:
        return f"běh #{self.pk} ({self.state})"


class Step(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="steps")
    role = models.CharField("role agenta", max_length=20, blank=True)
    actor = models.CharField("kdo krok provedl", max_length=20)
    attempt = models.PositiveIntegerField("pokus")
    state_before = models.CharField("stav před", max_length=20)
    state_after = models.CharField("stav po", max_length=20)
    outcome = models.CharField("výsledek", max_length=30, blank=True)
    note = models.TextField("poznámka", blank=True)
    started_at = models.DateTimeField("začátek")
    finished_at = models.DateTimeField("konec")

    class Meta:
        ordering = ("id",)
        verbose_name = "krok"
        verbose_name_plural = "kroky"

    def __str__(self) -> str:
        return f"{self.actor}: {self.state_before} → {self.state_after}"


class AgentCall(models.Model):
    """Audit of one agent call (zadání, funkční požadavek 9)."""

    step = models.OneToOneField(Step, on_delete=models.CASCADE, related_name="agent_call")
    role = models.CharField("role", max_length=20)
    prompt = models.TextField("prompt", blank=True)
    tools = models.JSONField("nástroje", default=list)
    output = models.TextField("výstup", blank=True)
    summary = models.TextField("shrnutí", blank=True)
    result = models.JSONField("strukturovaný výsledek", default=dict)
    input_tokens = models.PositiveIntegerField("vstupní tokeny", default=0)
    output_tokens = models.PositiveIntegerField("výstupní tokeny", default=0)
    cost_usd = models.DecimalField("cena (USD)", max_digits=12, decimal_places=6, default=0)
    duration_ms = models.PositiveIntegerField("doba (ms)", default=0)
    model = models.CharField("model", max_length=100, blank=True)

    class Meta:
        verbose_name = "volání agenta"
        verbose_name_plural = "volání agentů"

    def __str__(self) -> str:
        return f"{self.role} ({self.input_tokens + self.output_tokens} tokenů)"
