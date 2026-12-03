"""Variant A: our own tool-use loop over the Claude Messages API.

This is how an agent works under the hood: send the conversation, and while the
model asks for tools, run them (in the sandbox) and send the results back. When
the model stops asking, its last answer is a JSON object in the role's schema.
"""

import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal, Protocol

import anthropic
from anthropic.types.beta import BetaMessage, BetaMessageParam, BetaToolParam
from pydantic import ValidationError

from core.agents import (
    AgentConfigurationError,
    AgentOutcome,
    AgentResult,
    AgentRole,
    RunContext,
    Usage,
)
from runners.pricing import TokenCounts, cost_usd, price_for
from runners.roles import OUTPUTS, Audit, output_schema, task_message
from runners.tools import ToolExecutor, tools_for

Effort = Literal["low", "medium", "high", "xhigh", "max"]
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class MessageSender(Protocol):
    """One Messages API request; the seam that tests replace with scripted replies."""

    def send(
        self,
        *,
        system: str,
        tools: Sequence[BetaToolParam],
        messages: list[BetaMessageParam],
        schema: dict[str, Any],
    ) -> BetaMessage: ...


class AnthropicSender:
    """Thin adapter over the official SDK (`anthropic`)."""

    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str,
        effort: Effort,
        max_tokens: int = 16_000,
        fallbacks: bool = True,
    ) -> None:
        self._client = client
        self._model = model
        self._effort: Effort = effort
        self._max_tokens = max_tokens
        self._fallbacks = fallbacks

    def send(
        self,
        *,
        system: str,
        tools: Sequence[BetaToolParam],
        messages: list[BetaMessageParam],
        schema: dict[str, Any],
    ) -> BetaMessage:
        try:
            return self._client.beta.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                # Stable prefix (tools + system) is cached; the top-level breakpoint
                # moves with the growing conversation, so each turn re-reads the last one.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                cache_control={"type": "ephemeral"},
                tools=list(tools),
                messages=messages,
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": schema},
                },
                # On a policy refusal the API retries on a server-chosen fallback model.
                betas=[FALLBACK_BETA] if self._fallbacks else anthropic.omit,
                fallbacks="default" if self._fallbacks else anthropic.omit,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise AgentConfigurationError(f"API odmítlo klíč ({exc.status_code}).") from exc
        except anthropic.NotFoundError as exc:
            raise AgentConfigurationError(f"Model {self._model} není dostupný (404).") from exc


class ApiAgentRunner:
    def __init__(
        self,
        sender: MessageSender,
        tools: ToolExecutor,
        prompts_dir: Path,
        model: str,
        max_turns: int = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sender = sender
        self._tools = tools
        self._prompts_dir = prompts_dir
        self._model = model
        self._max_turns = max_turns
        self._clock = clock

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        output_model = OUTPUTS[role]  # KeyError: this role has no API agent yet
        system = (self._prompts_dir / f"{role.value}.md").read_text(encoding="utf-8")
        task = task_message(role, ctx)
        tools = tools_for(role)
        schema = output_schema(output_model)
        messages: list[BetaMessageParam] = [{"role": "user", "content": task}]
        log: list[str] = []
        used: list[str] = []
        tokens = TokenCounts(0, 0, 0, 0)
        cost = cost_usd(tokens, price_for(self._model, self._model))
        answered = self._model
        started = self._clock()

        def finish(result: Callable[[Audit], AgentResult]) -> AgentResult:
            usage = Usage(
                input_tokens=tokens.total_input, output_tokens=tokens.output, cost_usd=cost
            )
            log.append(
                f"[tokeny] vstup {tokens.input}, zápis do cache {tokens.cache_write}, "
                f"čtení z cache {tokens.cache_read}, výstup {tokens.output}; {cost} USD"
            )
            audit = Audit(
                usage=usage,
                duration_ms=int((self._clock() - started) * 1000),
                prompt=f"{system}\n\n---\n\n{task}",
                tools=tuple(dict.fromkeys(used)),
                output="\n".join(log),
                model=answered,
            )
            return result(audit)

        def failed(reason: str) -> AgentResult:
            log.append(f"[konec] {reason}")
            return finish(
                lambda a: AgentResult(outcome=AgentOutcome.FAILED, summary=reason, **a.fields())
            )

        for turn in range(1, self._max_turns + 1):
            response = self._sender.send(
                system=system, tools=tools, messages=messages, schema=schema
            )
            spent = _token_counts(response)
            tokens = tokens + spent
            cost += cost_usd(spent, price_for(response.model, self._model))
            answered = response.model

            if response.stop_reason == "refusal":
                category = response.stop_details.category if response.stop_details else None
                return failed(f"Model odmítl požadavek (kategorie: {category or 'neuvedena'}).")
            if response.stop_reason in {"max_tokens", "model_context_window_exceeded"}:
                return failed(f"Odpověď byla useknuta ({response.stop_reason}).")

            # The whole content goes back unchanged (thinking and fallback blocks included).
            messages.append({"role": "assistant", "content": response.content})
            calls = [block for block in response.content if block.type == "tool_use"]
            if calls:
                results: list[Any] = []
                for call in calls:
                    used.append(call.name)
                    outcome = self._tools.execute(ctx.run_id, role, call.name, call.input)
                    log.append(
                        f"[{turn}] {call.name} {_short(json.dumps(call.input, ensure_ascii=False))}"
                    )
                    log.append(f"    {'ok' if outcome.ok else 'CHYBA'}: {_short(outcome.output)}")
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "content": outcome.output or "(prázdný výstup)",
                            "is_error": not outcome.ok,
                        }
                    )
                messages.append({"role": "user", "content": results})
                continue
            if response.stop_reason == "pause_turn":
                continue

            text = "".join(block.text for block in response.content if block.type == "text")
            log.append(f"[{turn}] odpověď: {text}")
            try:
                parsed = output_model.model_validate_json(text)
            except ValidationError as exc:
                return failed(f"Neplatný strukturovaný výstup: {exc.error_count()} chyb.")
            return finish(parsed.to_result)

        return failed(f"Překročen limit {self._max_turns} kol smyčky.")


def _token_counts(response: BetaMessage) -> TokenCounts:
    usage = response.usage
    return TokenCounts(
        input=usage.input_tokens,
        cache_write=usage.cache_creation_input_tokens or 0,
        cache_read=usage.cache_read_input_tokens or 0,
        output=usage.output_tokens,
    )


def _short(text: str, limit: int = 400) -> str:
    flat = text.replace("\n", "⏎ ")
    return flat if len(flat) <= limit else flat[:limit] + f"… (+{len(flat) - limit} znaků)"
