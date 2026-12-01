from __future__ import annotations

from app.ai.base import AIProvider
from app.ai.claude_provider import ClaudeProvider
from app.ai.rules_provider import RulesProvider
from app.core.config import Settings


def build_ai_provider(settings: Settings) -> AIProvider:
    if settings.ai_live:
        return ClaudeProvider(
            settings.anthropic_api_key.get_secret_value(),
            settings.anthropic_model,
            use_fallbacks=settings.ai_server_side_fallbacks,
            max_turns=settings.agent_max_turns,
        )
    return RulesProvider()


def provider_label(provider: AIProvider) -> str:
    if provider.name == "claude":
        return f"Claude ({provider.model})"
    return "Rules-based fallback (no ANTHROPIC_API_KEY set)"
