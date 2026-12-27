"""Read a long CSV distance matrix with explicit supply and demand IDs."""
import csv
import numpy as np
from .engine import check_cancel, validate_size


def read_matrix(path, supply_ids, demand_ids, min_distance, cancel=None, progress=None):
    validate_size(len(supply_ids), len(demand_ids))
    if not np.isfinite(min_distance) or min_distance <= 0:
        raise ValueError("La distance minimale doit être strictement positive.")
    rows = {v: i for i, v in enumerate(supply_ids)}
    cols = {v: j for j, v in enumerate(demand_ids)}
    if len(rows) != len(supply_ids) or len(cols) != len(demand_ids):
        raise ValueError("Identifiants non uniques.")
    matrix = np.full((len(rows), len(cols)), np.nan, dtype=np.float64)
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not {"supply_id", "demand_id", "distance_m"}.issubset(reader.fieldnames):
            raise ValueError("CSV attendu : supply_id,demand_id,distance_m (virgules, mètres).")
        for line, row in enumerate(reader, 2):
            if line % 4096 == 0:
                check_cancel(cancel)
                if progress:
                    progress(count / matrix.size)
            a, b = row["supply_id"], row["demand_id"]
            if a not in rows or b not in cols:
                # The input may contain zero-weight points (or unselected points).
                continue
            i, j = rows[a], cols[b]
            if not np.isnan(matrix[i, j]):
                raise ValueError(f"CSV, ligne {line} : couple d'identifiants dupliqué.")
            try:
                value = float(row["distance_m"])
            except (TypeError, ValueError):
                raise ValueError(f"CSV, ligne {line} : distance invalide.") from None
            if not np.isfinite(value) or value < 0:
                raise ValueError(f"CSV, ligne {line} : distance négative ou non finie.")
            matrix[i, j] = max(min_distance, value)
            count += 1
    if count != matrix.size:
        raise ValueError(f"Matrice incomplète : {matrix.size-count} couple(s) actif(s) manquant(s).")
    check_cancel(cancel)
    if progress:
        progress(1)
    return matrix
