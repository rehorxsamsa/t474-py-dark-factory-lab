"""Persistence models. They only store state; the lifecycle rules live in `core`."""

from django.db import models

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
