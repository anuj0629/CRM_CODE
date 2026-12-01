"""Claude provider (official Anthropic Python SDK).

- Insight Brief: one call to `beta.messages.parse` with a Pydantic `output_format`. The API enforces the
  schema and the SDK validates it again.
- Follow-up Agent: a manual tool-use loop over our own strict tools, capped by `agent_max_turns`. We
  control the loop so we can enforce budgets and log every call.
- Server-side refusal fallbacks are enabled by default (`fallbacks="default"`); `stop_reason` is always
  checked before reading content.
- Adaptive thinking is the model default. Effort is set explicitly per call.
"""

from __future__ import annotations

import json
import logging

import anthropic
from pydantic import ValidationError

from app.ai.base import AgentOutcome, AIProviderError, ProviderResult
from app.ai.schemas import InsightBrief
from app.ai.tools import AgentToolbox

logger = logging.getLogger("app.ai.claude")
FALLBACK_BETA = "server-side-fallback-2026-07-01"

INSIGHT_SYSTEM = """You are a CRM analyst for a small e-commerce store that sells outdoor gear.
You receive one customer's data as JSON. Write a short, practical brief for the store team.
Rules:
- Use only facts present in the JSON. Never invent orders, conversations or numbers.
- Money values are already formatted with their currency; quote them as given.
- suggested_tags must be names from allowed_tags only, and must not repeat existing_tags.
- Recommend at most 3 next best actions, each concrete and specific to this customer."""

AGENT_SYSTEM = """You are the follow-up assistant inside StoreLink CRM, used by a small e-commerce team.
Goal: find customers who need attention and PROPOSE concrete next steps for a human to approve.

How to work:
1. Call find_customers, starting with segment "at_risk", then "lapsed", then "loyal_no_recent_contact".
2. Skip customers that already have open follow-ups or pending proposals.
3. Inspect a customer with get_customer_profile before proposing anything for them.
4. Propose at most two actions per customer, using propose_follow_up, propose_tag or propose_draft_message,
   and only when the data justifies it. Each rationale must cite facts from the tool results.

Rules:
- You cannot send messages or change records. Every proposal waits for human approval.
- Never invent facts. Drafts must be friendly, under 120 words, and offer no discount above 10%.
- Review at most {max_customers} customers, then stop.
- Finish with a 2-3 sentence plain-text summary of what you proposed and why."""


class ClaudeProvider:
    name = "claude"

    def __init__(self, api_key: str, model: str, *, use_fallbacks: bool = True, max_turns: int = 25,
                 client: anthropic.Anthropic | None = None):
        self.model = model
        self.max_turns = max_turns
        self.use_fallbacks = use_fallbacks
        self.client = client or anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120.0)

    def _extra(self) -> dict:
        return {"betas": [FALLBACK_BETA], "fallbacks": "default"} if self.use_fallbacks else {}

    @staticmethod
    def _translate(exc: Exception) -> AIProviderError:
        if isinstance(exc, anthropic.AuthenticationError):
            return AIProviderError("Claude rejected the API key (check ANTHROPIC_API_KEY).")
        if isinstance(exc, anthropic.RateLimitError):
            return AIProviderError("Claude rate limit reached; try again shortly.")
        if isinstance(exc, anthropic.APIStatusError):
            return AIProviderError(f"Claude API error (HTTP {exc.status_code}).")
        if isinstance(exc, anthropic.APIConnectionError):
            return AIProviderError("Could not reach the Claude API (network).")
        return AIProviderError(f"Claude call failed: {type(exc).__name__}")

    # ---------------------------------------------------------------- insight
    def generate_insight(self, context: dict) -> ProviderResult[InsightBrief]:
        user = "Customer data (JSON):\n" + json.dumps(context, default=str)
        for attempt in range(2):  # one retry if the output fails validation
            try:
                resp = self.client.beta.messages.parse(
                    model=self.model,
                    max_tokens=16000,
                    system=INSIGHT_SYSTEM,
                    messages=[{"role": "user", "content": user}],
                    output_format=InsightBrief,
                    output_config={"effort": "medium"},
                    **self._extra(),
                )
            except ValidationError as exc:
                if attempt == 0:
                    continue
                raise AIProviderError("Claude returned output that did not match the insight schema.") from exc
            except anthropic.AnthropicError as exc:
                raise self._translate(exc) from exc
            if resp.stop_reason == "refusal":
                raise AIProviderError("Claude declined to analyse this customer.")
            if resp.parsed_output is None:
                if attempt == 0:
                    continue
                raise AIProviderError("Claude returned no structured output.")
            return ProviderResult(value=resp.parsed_output, model=resp.model,
                                  input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens)
        raise AIProviderError("Claude did not return a valid insight.")  # pragma: no cover

    # ---------------------------------------------------------------- agent
    def run_follow_up_agent(self, toolbox: AgentToolbox, max_customers: int) -> AgentOutcome:
        messages: list[dict] = [{"role": "user", "content":
                                 f"Run today's follow-up sweep. Review up to {max_customers} customers."}]
        system = AGENT_SYSTEM.format(max_customers=max_customers)
        tokens_in = tokens_out = 0
        model_used = self.model
        for turn in range(1, self.max_turns + 1):
            try:
                resp = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=system,
                    tools=toolbox.definitions,
                    messages=messages,
                    output_config={"effort": "medium"},
                    **self._extra(),
                )
            except anthropic.AnthropicError as exc:
                raise self._translate(exc) from exc
            tokens_in += resp.usage.input_tokens
            tokens_out += resp.usage.output_tokens
            model_used = resp.model or model_used
            if resp.stop_reason == "refusal":
                raise AIProviderError("Claude declined to run the follow-up sweep.")
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                text = " ".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
                return AgentOutcome(summary=text or "Agent finished.", model=model_used, turns=turn,
                                    stopped_reason=str(resp.stop_reason), input_tokens=tokens_in,
                                    output_tokens=tokens_out)
            results = []
            for block in resp.content:
                if getattr(block, "type", "") != "tool_use":
                    continue
                output, is_error = toolbox.execute(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(output, default=str), "is_error": is_error})
            messages.append({"role": "user", "content": results})  # all results in ONE user message
        return AgentOutcome(summary=f"Stopped after the {self.max_turns}-turn safety limit.", model=model_used,
                            turns=self.max_turns, stopped_reason="turn_limit", input_tokens=tokens_in,
                            output_tokens=tokens_out)
