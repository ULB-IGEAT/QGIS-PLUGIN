"""NumPy port of gravitr 0.9, R/gravity.R and R/distance_matrix.R.

Reference: ULB-IGEAT/gravitr commit 6ec9bfc0d884ce139594f6807d17c1ea66e30479.
Original authors: Hugo Perilleux and Pierre Marissal (IGEAT-ULB).
Original license: CC BY-NC 4.0. See NOTICE.
"""
from dataclasses import dataclass
import numpy as np


class Cancelled(Exception):
    pass


def check_cancel(cancel):
    if cancel is not None and cancel():
        raise Cancelled("Calcul annulé.")


MAX_PAIRS = 5_000_000


def validate_size(n, m):
    if not n or not m:
        raise ValueError("Il faut une offre et une demande strictement positives.")
    if n * m > MAX_PAIRS:
        raise ValueError(f"{n*m:,} couples : limite de {MAX_PAIRS:,} couples actifs dépassée. "
                         "Réduisez les données ou agrégez les points.")


def distance_matrix(supply_xy, demand_xy, min_distance=400.0, cancel=None, progress=None):
    supply_xy = np.asarray(supply_xy, dtype=np.float64)
    demand_xy = np.asarray(demand_xy, dtype=np.float64)
    if supply_xy.ndim != 2 or demand_xy.ndim != 2 or supply_xy.shape[1] != 2 or demand_xy.shape[1] != 2:
        raise ValueError("Deux coordonnées (X, Y) sont requises pour chaque point.")
    if not np.all(np.isfinite(supply_xy)) or not np.all(np.isfinite(demand_xy)):
        raise ValueError("Coordonnées non finies.")
    if not np.isfinite(min_distance) or min_distance <= 0:
        raise ValueError("La distance minimale doit être strictement positive.")
    n, m = len(supply_xy), len(demand_xy)
    validate_size(n, m)
    distances = np.empty((n, m), dtype=np.float64)
    block = max(1, min(n, 200_000 // m))
    for i in range(0, n, block):
        check_cancel(cancel)
        j = min(i + block, n)
        dx = supply_xy[i:j, None, 0] - demand_xy[None, :, 0]
        dy = supply_xy[i:j, None, 1] - demand_xy[None, :, 1]
        distances[i:j] = np.hypot(dx, dy)
        if progress:
            progress(j / n)
    np.maximum(distances, min_distance, out=distances)
    if not np.all(np.isfinite(distances)):
        raise ValueError("Distances non finies.")
    return distances


@dataclass
class Allocation:
    flows: np.ndarray
    supply_mean: np.ndarray
    demand_mean: np.ndarray
    supply_allocated: np.ndarray
    demand_allocated: np.ndarray
    supply_actual_mean: np.ndarray
    demand_actual_mean: np.ndarray
    supply_target: np.ndarray
    demand_target: np.ndarray
    iterations: int
    delta_row: float
    converged: bool
    stop_reason: str


def gravity(supply, demand, distances, distance_power=2.0, max_iter=100,
            delta=0.001, min_improvement=0.0001, balance_supply=False,
            cancel=None, on_iteration=None):
    """Match the R operations and stopping rule for positive inputs.

    By default demand is enforced at the end of each iteration, exactly as R.
    Optional proportional rescaling of supply is a separate QGIS extension.
    """
    s = np.asarray(supply, dtype=np.float64).copy()
    d = np.asarray(demand, dtype=np.float64).copy()
    dist = np.asarray(distances, dtype=np.float64)
    if s.ndim != 1 or d.ndim != 1 or dist.shape != (s.size, d.size):
        raise ValueError("Matrice attendue : lignes = offre, colonnes = demande.")
    validate_size(s.size, d.size)
    for values in (s, d, dist):
        if not np.all(np.isfinite(values)) or np.any(values <= 0):
            raise ValueError("Le moteur requiert des valeurs et distances strictement positives et finies.")
    ssum, dsum = float(s.sum()), float(d.sum())
    if not np.isfinite(ssum) or not np.isfinite(dsum):
        raise ValueError("Totaux non finis.")
    if not np.isfinite(distance_power) or distance_power < 0:
        raise ValueError("La puissance doit être positive ou nulle et finie.")
    if not isinstance(max_iter, (int, np.integer)) or max_iter < 1:
        raise ValueError("Le nombre d'itérations doit être entier et >= 1.")
    if not np.isfinite(delta) or delta < 0 or not np.isfinite(min_improvement) or min_improvement < 0:
        raise ValueError("Les seuils doivent être positifs ou nuls et finis.")
    if balance_supply:
        s *= dsum / ssum
    check_cancel(cancel)
    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            flows = np.multiply.outer(s, d) / np.power(dist, distance_power)
            previous = np.inf
            residual = np.inf
            reason = "max_iter"
            for n in range(1, max_iter + 1):
                check_cancel(cancel)
                sums = flows.sum(axis=1)
                if np.any(sums <= 0):
                    raise ValueError("Flux initial nul sur une ligne : vérifier les distances et la puissance.")
                flows *= s[:, None]
                flows /= sums[:, None]
                sums = flows.sum(axis=0)
                if np.any(sums <= 0):
                    raise ValueError("Flux nul sur une colonne : vérifier les distances et la puissance.")
                flows *= d[None, :]
                flows /= sums[None, :]
                residual = float(np.abs(flows.sum(axis=1) - s).sum())
                if on_iteration:
                    on_iteration(n, residual)
                if residual <= delta:
                    reason = "delta"
                    break
                if n > 1 and np.isfinite(previous) and (previous - residual) / previous < min_improvement:
                    reason = "min_improvement"
                    break
                previous = residual
            check_cancel(cancel)
            weighted = flows * dist
            row_weighted = weighted.sum(axis=1)
            col_weighted = weighted.sum(axis=0)
            row_flow = flows.sum(axis=1)
            col_flow = flows.sum(axis=0)
            return Allocation(flows, row_weighted / s, col_weighted / d,
                              row_flow, col_flow, row_weighted / row_flow,
                              col_weighted / col_flow, s, d, n, residual,
                              residual <= delta, reason)
    except FloatingPointError as exc:
        raise ValueError("Instabilité numérique. Vérifiez les valeurs, les distances et la puissance.") from exc
