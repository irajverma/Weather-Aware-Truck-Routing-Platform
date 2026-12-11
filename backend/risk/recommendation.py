"""Lexicographical route ranking and recommendation engine."""

from typing import Any


def _ranking_key(route: dict[str, Any]) -> tuple:
    dist = route['risk_distribution']
    avg_score = route['average_risk_score']
    # Unverified routes (None avg risk) sort after verified routes on average score
    avg_key = avg_score if avg_score is not None else float('inf')
    return (
        1 if route['has_no_travel'] else 0,
        dist['no_travel_miles'],
        dist['severe_miles'],
        dist['high_miles'],
        1 if route['reduced_confidence'] else 0,
        avg_key,
        route['duration_seconds'],
    )


def _explain_recommendation(winner: dict[str, Any], runners_up: list[dict[str, Any]]) -> str:
    dist = winner['risk_distribution']
    base = (
        f'{dist["severe_miles"]:.1f} Severe mi, {dist["high_miles"]:.1f} High-risk mi, '
        f'avg risk {winner["average_risk_score"]:.2f}'
        if winner['average_risk_score'] is not None
        else f'{dist["severe_miles"]:.1f} Severe mi, {dist["high_miles"]:.1f} High-risk mi (weather unavailable)'
    )
    if winner['reduced_confidence']:
        base += f' (reduced confidence: {winner["weather_coverage_pct"]:.0f}% weather coverage)'

    if not runners_up:
        return f'Only viable route returned ({base}).'

    next_best = runners_up[0]
    if next_best['has_no_travel'] and not winner['has_no_travel']:
        return f'Avoids No-Travel conditions present on alternative(s) ({base}).'
    if dist['severe_miles'] < next_best['risk_distribution']['severe_miles']:
        return f'Fewest Severe-risk miles ({base}).'
    if dist['high_miles'] < next_best['risk_distribution']['high_miles']:
        return f'Tied on Severe miles; fewest High-risk miles ({base}).'
    w_avg = winner['average_risk_score']
    n_avg = next_best['average_risk_score']
    if w_avg is not None and n_avg is not None and w_avg < n_avg:
        return f'Tied on Severe/High miles; lowest average risk ({base}).'
    return f'Tied on weather risk; shortest travel duration ({winner["duration_display"]}).'


def rank_and_recommend_routes(routes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Rank routes lexicographically and emit safety warnings for No-Travel routes."""
    if not routes:
        return [], {
            'all_routes_no_travel': False,
            'recommended_route_id': None,
            'summary': 'No routes available to evaluate.',
        }

    ranked = sorted(routes, key=_ranking_key)
    all_no_travel = all(rt['has_no_travel'] for rt in ranked)

    for idx, rt in enumerate(ranked):
        rt['rank'] = idx + 1
        if rt['has_no_travel']:
            rt['is_recommended'] = False
            rt['recommendation_status'] = 'not_suitable_no_travel'
            no_trv_mi = rt['risk_distribution']['no_travel_miles']
            rt['recommendation_reason'] = (
                f'Not suitable for travel: {no_trv_mi:.1f} mi exceed No-Travel weather or wind-load thresholds.'
            )
        elif idx == 0 and not all_no_travel:
            rt['is_recommended'] = True
            rt['recommendation_status'] = 'recommended'
            rt['recommendation_reason'] = _explain_recommendation(rt, ranked[1:])
        else:
            rt['is_recommended'] = False
            rt['recommendation_status'] = 'alternative'
            dist = rt['risk_distribution']
            rt['recommendation_reason'] = (
                f'Ranked #{idx + 1}: {dist["severe_miles"]:.1f} Severe mi, '
                f'{dist["high_miles"]:.1f} High mi, duration {rt["duration_display"]}.'
            )

    if all_no_travel:
        overall = {
            'all_routes_no_travel': True,
            'recommended_route_id': None,
            'summary': (
                'Warning: All available route alternatives contain No-Travel weather or wind-load conditions. '
                'No route is currently suitable under the defined safety rules.'
            ),
        }
    else:
        winner = ranked[0]
        summary = f'Recommended: {winner["name"]} — {winner["recommendation_reason"]}'
        if winner['reduced_confidence']:
            summary += ' Note: Partial weather coverage reduces forecast confidence.'
        overall = {
            'all_routes_no_travel': False,
            'recommended_route_id': winner['route_id'],
            'summary': summary,
        }

    return ranked, overall
