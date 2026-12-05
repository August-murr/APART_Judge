"""API list prices, used to put a dollar figure on subscription usage ("API-equivalent cost").

Per million tokens. Cache writes cost 1.25x input (5-minute) or 2x input (1-hour); cache reads cost
a model-specific share of input. Checked 2026-12-03 against platform.claude.com pricing; Claude Code's
own `modelUsage[*].costUSD` (costBasis "list") agrees to the cent for current models and is kept as a
cross-check. Known difference: for a refusal-fallback model (Opus 4.8) Claude Code 2.1.332 prices 1-hour
cache writes at the 5-minute rate; this table applies the API rule (2x input) to every model.
"""

# model: (input $/MTok, output $/MTok, cache-read share of input)
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 0.025),
    "claude-fable-5-1": (10.00, 50.00, 0.025),
    "claude-opus-5-5": (4.00, 20.00, 0.05),
    "claude-opus-5": (5.00, 25.00, 0.10),
    "claude-opus-4-8": (5.00, 25.00, 0.10),  # server-side fallback when Opus 5.5 declines
    "claude-opus-4-7": (5.00, 25.00, 0.10),
    "claude-opus-4-6": (5.00, 25.00, 0.10),
    "claude-sonnet-5-5": (2.00, 10.00, 0.05),
    "claude-sonnet-5": (2.00, 10.00, 0.10),
    "claude-sonnet-4-6": (3.00, 15.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.10),  # prompts up to 100K tokens; $0.50/$2.50 beyond
    "claude-haiku-4-5": (1.00, 5.00, 0.10),
}
CACHE_WRITE_5M = 1.25
CACHE_WRITE_1H = 2.0


def model_cost(model, u):
    """Dollar cost of one model's usage, from a Claude Code `modelUsage` entry. None if unpriced."""
    p = PRICES.get(model) or PRICES.get(u.get("canonicalModel", ""))
    if not p:
        return None
    inp, out, read = p[0] / 1e6, p[1] / 1e6, p[2]
    w5 = u.get("cacheCreationEphemeral5mInputTokens")
    w1 = u.get("cacheCreationEphemeral1hInputTokens")
    # Writes not covered by the reported split are priced at the API's 5-minute default.
    # Known difference: on Opus 4.8 (refusal fallback) Claude Code prices 1-hour writes at the 5-minute
    # rate in its costUSD; we follow the published 2x, so our figure is higher there.
    w5, w1 = w5 or 0, w1 or 0
    w5 += max(0, u.get("cacheCreationInputTokens", 0) - w5 - w1)
    return (u.get("inputTokens", 0) * inp
            + w5 * inp * CACHE_WRITE_5M + w1 * inp * CACHE_WRITE_1H
            + u.get("cacheReadInputTokens", 0) * inp * read
            + u.get("outputTokens", 0) * out)
