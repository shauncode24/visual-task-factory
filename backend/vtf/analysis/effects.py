"""E2 factor effects: clean vs variant pairs sharing a `group_id` (spec §3.1)."""

from __future__ import annotations

import pandas as pd

from vtf.analysis.stats import holm, mcnemar_exact, paired_bootstrap_ci
from vtf.core.schemas import ResponseStatus


def factor_effects(frame: pd.DataFrame, *, seed: int = 0) -> pd.DataFrame:
    """Δ accuracy (variant − clean) per model × factor, with CI, McNemar p and Holm p.

    Strict scoring: unparseable and refused count as wrong; a pair with an
    `api_error` on either side is dropped. Holm runs across factors per model.
    """
    image = frame[(frame["condition"] == "image") & (frame["role"] == "main")]
    graded = image[image["status"] != ResponseStatus.API_ERROR.value]
    clean = graded[graded["factor_name"] == "clean"].set_index(["model", "group_id"])
    rows = []
    # Sorted by group so the seeded bootstrap does not depend on database row order.
    variants = graded[graded["factor_name"] != "clean"].sort_values(["group_id", "question_id"])
    for (model, factor, level), group in variants.groupby(["model", "factor_name", "factor_level"]):
        pairs = [
            (bool(clean.loc[(model, g), "is_correct"]), bool(v))
            for g, v in zip(group["group_id"], group["is_correct"])
            if (model, g) in clean.index
        ]
        if not pairs:
            continue
        before = [p[0] for p in pairs]
        after = [p[1] for p in pairs]
        b = sum(c and not v for c, v in pairs)  # broken by the factor
        c = sum(v and not c for c, v in pairs)  # fixed by the factor
        low, high = paired_bootstrap_ci(before, after, seed=seed)
        rows.append({
            "model": model,
            "factor": factor,
            "level": level,
            "n_pairs": len(pairs),
            "acc_clean": sum(before) / len(pairs),
            "acc_variant": sum(after) / len(pairs),
            "delta": (sum(after) - sum(before)) / len(pairs),
            "ci_low": low,
            "ci_high": high,
            "b_clean_only": b,
            "c_variant_only": c,
            "p_mcnemar": mcnemar_exact(b, c),
        })
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    result["p_holm"] = 0.0
    for model, idx in result.groupby("model").groups.items():
        result.loc[idx, "p_holm"] = holm(result.loc[idx, "p_mcnemar"].tolist())
    return result
