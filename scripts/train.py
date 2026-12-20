"""Benchmark: validation tuning (lambda_km, CW thermal beta) on validation
seeds, then held-out test episodes for baselines, adapted CW, JALID and its
ablations; day-ahead temperature-forecast benchmark; load numbers.
Writes docs/evaluation.json and src/jalid/model.json (forecast coefficients).
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from jalid.forecast import HarmonicForecaster, mae
from jalid.jalid import JalidConfig, plan_jalid
from jalid.network import network_summary, parse_overpass
from jalid.routing import clarke_wright, nearest_neighbour
from jalid.simulator import HUBS, evaluate, make_episode

ROOT = Path(__file__).resolve().parent.parent


def load_days(work: Path, hub: str) -> list[list[float]]:
    t = json.loads((work / f"temp_{hub.lower()}.json").read_text())[
        "hourly"]["temperature_2m"]
    return [t[i:i + 24] for i in range(0, len(t) - 23, 24)]


def run_policy(name, ep, beta=15.0, cfg=None):
    if name == "nn_fefo":
        return nearest_neighbour(ep.depot, ep.hub, ep.facilities, ep.lots, ep.vehicles)
    if name == "cw_plain":
        return clarke_wright(ep.depot, ep.hub, ep.facilities, ep.lots,
                             ep.vehicles, ep.ambient_at, 0.0)
    if name == "cw_thermal":
        return clarke_wright(ep.depot, ep.hub, ep.facilities, ep.lots,
                             ep.vehicles, ep.ambient_at, beta)
    return plan_jalid(ep.depot, ep.hub, ep.facilities, ep.lots, ep.vehicles,
                      ep.ambient_at, cfg)


def score_episodes(facilities, days, seeds, name, beta=15.0, cfg=None,
                   draws=3):
    agg, n = {}, 0
    for hub in HUBS:
        for seed in seeds:
            ep = make_episode(hub, facilities, days[hub], seed=seed)
            plan = run_policy(name, ep, beta, cfg)
            for d in range(draws):
                r = evaluate(plan, ep, random.Random(10_000 + seed * 10 + d))
                for k in ("usable_rate", "worst_band_coverage", "km",
                          "spoiled_thermal", "expired_in_transit", "unassigned"):
                    agg[k] = agg.get(k, 0.0) + r[k]
                n += 1
    return {k: round(v / n, 4) for k, v in agg.items()} | {"episodes_x_draws": n}


def forecast_benchmark(work: Path):
    out, model = {}, {}
    for hub in HUBS:
        series = json.loads((work / f"temp_{hub.lower()}.json").read_text())[
            "hourly"]["temperature_2m"]
        train, test = series[:365 * 24], series[365 * 24:365 * 24 + 366 * 24]
        # tune rho on last 90 days of train year with a model fit before them
        fc_val = HarmonicForecaster().fit(train[:-90 * 24])
        rho_scores = {}
        for rho in (0.0, 0.3, 0.5, 0.65, 0.8, 1.0):
            errs_r, prev_v = [], train[-91 * 24:-90 * 24]
            base = len(train) - 90 * 24
            for day in range(90):
                actual = train[base + day * 24:base + (day + 1) * 24]
                errs_r.append(mae(fc_val.predict_day_hybrid(
                    275 + day + 1, prev_v, rho), actual))
                prev_v = actual
            rho_scores[rho] = sum(errs_r) / len(errs_r)
        best_rho = min(rho_scores, key=rho_scores.get)
        fc = HarmonicForecaster().fit(train)
        model[hub] = {"coef": fc.coef, "ar1": fc.ar1,
                      "resid_std": fc.resid_std, "hybrid_rho": best_rho}
        errs = {"harmonic_ar": [], "harmonic_hybrid": [],
                "persistence": [], "climatology": []}
        clim = [sum(train[h::24]) / len(train[h::24]) for h in range(24)]
        prev = train[-24:]
        for day in range(366):
            actual = test[day * 24:(day + 1) * 24]
            if len(actual) < 24:
                break
            last_resid = fc.residual_of(day, 23, prev[23])
            errs["harmonic_ar"].append(mae(fc.predict_day(day + 1, last_resid), actual))
            errs["harmonic_hybrid"].append(mae(
                fc.predict_day_hybrid(day + 1, prev, best_rho), actual))
            errs["persistence"].append(mae(prev, actual))
            errs["climatology"].append(mae(clim, actual))
            prev = actual
        out[hub] = {k: round(sum(v) / len(v), 3) for k, v in errs.items()}
    (ROOT / "src/jalid/model.json").write_text(json.dumps(model, indent=1))
    keys = ("harmonic_ar", "harmonic_hybrid", "persistence", "climatology")
    out["mean"] = {k: round(sum(out[h][k] for h in HUBS) / len(HUBS), 3)
                   for k in keys}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(ROOT.parent / "jalid-work"))
    args = ap.parse_args()
    work = Path(args.workdir)
    facilities = parse_overpass(work / "facilities.json")
    days = {h: load_days(work, h) for h in HUBS}
    result = {"network": network_summary(facilities),
              "data": {"facilities_source": "OpenStreetMap via Overpass (ODbL)",
                       "temperature_source": "Open-Meteo archive hourly "
                       "temperature_2m 2023-2024, Asia/Aden",
                       "modeled": "demand, lots, fleet, road factor/speed, "
                       "closure delays, cold-box parameters"}}

    # --- validation tuning (seeds 100-103), test seeds 200-207 held out ---
    val_seeds = [100, 101, 102, 103]
    tuning = {}
    for beta in (5.0, 15.0, 40.0):
        tuning[f"cw_beta_{beta}"] = score_episodes(
            facilities, days, val_seeds, "cw_thermal", beta=beta, draws=2)
        print("val", f"cw_beta_{beta}", tuning[f"cw_beta_{beta}"]["usable_rate"])
    best_beta = max((5.0, 15.0, 40.0),
                    key=lambda b: tuning[f"cw_beta_{b}"]["usable_rate"])
    for lam in (0.35, 1.0, 2.5):
        tuning[f"jalid_lambda_{lam}"] = score_episodes(
            facilities, days, val_seeds, "jalid",
            cfg=JalidConfig(lambda_km=lam), draws=2)
        print("val", f"jalid_lambda_{lam}",
              tuning[f"jalid_lambda_{lam}"]["usable_rate"],
              tuning[f"jalid_lambda_{lam}"]["km"])
    best_lambda = max((0.35, 1.0, 2.5),
                      key=lambda l: tuning[f"jalid_lambda_{l}"]["usable_rate"]
                      - 0.00002 * tuning[f"jalid_lambda_{l}"]["km"])
    result["validation_tuning"] = tuning
    result["chosen"] = {"cw_thermal_beta": best_beta, "jalid_lambda_km": best_lambda}

    test_seeds = list(range(200, 208))
    policies = {
        "nn_fefo": {}, "cw_plain": {},
        "cw_thermal_adapted": {"name": "cw_thermal", "beta": best_beta},
        "jalid": {"cfg": JalidConfig(lambda_km=best_lambda)},
        "jalid_no_equity": {"cfg": JalidConfig(lambda_km=best_lambda,
                                               use_equity=False)},
        "jalid_no_uncertainty": {"cfg": JalidConfig(lambda_km=best_lambda,
                                                    use_uncertainty=False)},
        "jalid_no_departure_opt": {"cfg": JalidConfig(
            lambda_km=best_lambda, optimise_departure=False)},
        "jalid_survival_lots": {"cfg": JalidConfig(
            lambda_km=best_lambda, survival_lots=True, reassign_lots=True)},
    }
    result["test"] = {}
    for label, kw in policies.items():
        t0 = time.time()
        name = kw.pop("name", "jalid" if label.startswith("jalid") else label)
        result["test"][label] = score_episodes(
            facilities, days, test_seeds, name, **kw)
        result["test"][label]["seconds_per_episode"] = round(
            (time.time() - t0) / (len(HUBS) * len(test_seeds)), 2)
        print("test", label, result["test"][label])

    result["forecast_day_ahead_mae_c"] = forecast_benchmark(work)
    print("forecast", result["forecast_day_ahead_mae_c"]["mean"])
    (ROOT / "docs/evaluation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1))
    print("wrote docs/evaluation.json")


if __name__ == "__main__":
    main()
