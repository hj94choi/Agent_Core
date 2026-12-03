"""Plan optional backend selection from caller-observed capabilities; never invoke."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    backend: str
    reason: str


def choose(*, requested, needs_model, ollama_reachable, ollama_suitable, budget_available, codex_approved=False, codex_reachable=False):
    if not all(type(x) is bool for x in (needs_model, ollama_reachable, ollama_suitable, budget_available, codex_approved, codex_reachable)):
        return Route('none', 'INVALID_CAPABILITY')
    if not isinstance(requested, str) or requested not in ('auto', 'codex'):
        return Route('none', 'UNKNOWN_BACKEND')
    if not needs_model:
        return Route('none', 'DETERMINISTIC_TASK')
    if requested == 'codex':
        return Route('codex', 'EXPLICIT_SELECTION') if codex_approved and codex_reachable and budget_available else Route('none', 'CODEX_NOT_AVAILABLE_OR_APPROVED')
    if ollama_reachable and ollama_suitable and budget_available:
        return Route('ollama', 'LOCAL_OPTIONAL')
    return Route('none', 'CONTINUE_CURRENT_EXECUTOR')
