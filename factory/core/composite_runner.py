"""Route each agent role to its own runner – e.g. real agents for some roles, fakes for the rest."""

from collections.abc import Mapping

from core.agents import AgentResult, AgentRole, AgentRunner, RunContext


class CompositeRunner:
    def __init__(self, runners: Mapping[AgentRole, AgentRunner], default: AgentRunner) -> None:
        self._runners = dict(runners)
        self._default = default

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        return self.runner_for(role).run(role, ctx)

    def runner_for(self, role: AgentRole) -> AgentRunner:
        return self._runners.get(role, self._default)
