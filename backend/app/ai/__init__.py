"""AI features: Customer Insight Brief and the human-in-the-loop Follow-up Agent.

Providers are interchangeable: ClaudeProvider (Anthropic API) or RulesProvider (deterministic, used when
no ANTHROPIC_API_KEY is set). Output from the rules provider is always labelled as such and never presented
as Claude output.
"""
