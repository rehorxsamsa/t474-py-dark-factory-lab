"""Ticket lifecycle states shared by the domain and the persistence layer."""

from enum import StrEnum


class TicketStatus(StrEnum):
    """States of a ticket run (zadání, funkční požadavek 2)."""

    NEW = "new"
    TRIAGE = "triage"
    REPRODUCING = "reproducing"
    FIXING = "fixing"
    REVIEWING = "reviewing"
    VALIDATING = "validating"
    PR_OPEN = "pr_open"
    MERGED = "merged"
    REJECTED = "rejected"
    ESCALATED = "escalated"

    @property
    def is_terminal(self) -> bool:
        return self in {TicketStatus.MERGED, TicketStatus.REJECTED, TicketStatus.ESCALATED}
