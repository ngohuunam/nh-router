"""L2_domain/routing_selector public exports."""
from __future__ import annotations

from app.atoms.L2_domain.routing_candidate_picker import select_candidate_legs, select_client_route
from app.atoms.L2_domain.routing_overlay_view import (
    CandidateLegDecision,
    RouteSelection,
    RoutingSelectorError,
    SelectorNotFoundError,
    SelectorValidationError,
    SimResult,
    SimulationTargetNotFoundError,
    build_live_routing_view,
    format_path_summary,
    iter_usable_credentials,
    overlay_draft_state,
    resolve_client,
    resolve_template,
)

from .atom import simulate, simulate_routing

__all__ = [
    "RoutingSelectorError",
    "SelectorValidationError",
    "SelectorNotFoundError",
    "SimulationTargetNotFoundError",
    "CandidateLegDecision",
    "RouteSelection",
    "SimResult",
    "resolve_client",
    "resolve_template",
    "overlay_draft_state",
    "build_live_routing_view",
    "iter_usable_credentials",
    "format_path_summary",
    "select_candidate_legs",
    "select_client_route",
    "simulate",
    "simulate_routing",
]
