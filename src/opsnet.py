"""Query and align public FAA OPSNET monthly delay tables on a fixed airport panel."""

import argparse
import hashlib
import json
import os
import shutil
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from playwright.sync_api import sync_playwright

from acquire import ROOT, write_json
from analyze import OUT

HOME = "https://www.aspm.faa.gov/"
QUERY_URL = "https://www.aspm.faa.gov/opsnet/sys/Delays.asp"
MANUAL = "https://aspmhelp.faa.gov/index/OPSNET_Manual.html"
START, END = (2024, 1), (2025, 12)
AIRPORTS = {"ATL", "DFW", "ORD", "DEN", "CLT", "LAX", "JFK", "EWR", "SFO", "MIA", "SEA", "LGA"}
RAW = ROOT / "data/raw/faa/opsnet-2024-2025.html"


def browser_executable():
    candidates = [os.environ.get("OPSNET_BROWSER"),
        str(Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"),
        "C:/Program Files/Google/Chrome/Application/chrome.exe"]
    for item in candidates:
        if item and Path(item).is_file():
            return item
    return None


def fetch_report():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    exe = browser_executable()
    with sync_playwright() as p:
        launch = {"headless": True}
        if exe:
            launch["executable_path"] = exe
        browser = p.chromium.launch(**launch)
        try:
            page = browser.new_page()
            page.set_default_timeout(25_000)
            page.goto(HOME, wait_until="domcontentloaded")  # establish FAA session cookies
            page.goto(QUERY_URL, wait_until="domcontentloaded")
            page.locator("form[name=mainForm]").wait_for()
            page.get_by_text("Facilities", exact=True).click()
            page.locator("[name=locMode]").check(force=True)
            page.locator("[name=locQuick_param]").fill(" ".join(sorted(AIRPORTS)))
            page.locator('[value="Go"]').click()
            page.wait_for_function("document.querySelectorAll('#selectedLocids li').length === 12")
            if set(page.locator("#selectedLocids li").evaluate_all("els=>els.map(e=>e.id.replace('picked_',''))")) != AIRPORTS:
                raise ValueError("FAA selected airport IDs do not match the declared panel")
            page.get_by_text("Dates", exact=True).click()
            page.locator('[name=dtype][value="m"]').check(force=True)
            for name, value in (("fm_m", "01"), ("fy_m", "2024"),
                                ("tm_m", "12"), ("ty_m", "2025")):
                page.locator(f"[name={name}]").select_option(value)
            page.get_by_text("Groupings", exact=True).click()
            page.wait_for_timeout(250)
            page.evaluate("addFld('DATE');addFld('LOCID')")
            with page.expect_popup(timeout=35_000) as popup:
                page.locator("#b_Submit a").click()
            output = popup.value
            output.set_default_timeout(90_000)
            output.wait_for_load_state("domcontentloaded", timeout=90_000)
            output.locator("table").first.wait_for(timeout=90_000)
            output.wait_for_timeout(700)
            html = output.content()
        finally:
            browser.close()
    if "OPSNET : Delays : Standard Report" not in html or "01/2024 To 12/2025" not in html:
        raise ValueError("OPSNET report title/date range not verified; refusing incomplete response")
    RAW.write_text(html, encoding="utf-8")
    return hashlib.sha256(RAW.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-report", action="store_true", help="reuse the exact locally cached OPSNET response")
    args = parser.parse_args()
    research = json.loads((OUT / "research.json").read_text(encoding="utf-8"))
    faa = json.loads((OUT / "faa.json").read_text(encoding="utf-8"))
    if research["snapshot"] != faa["snapshot"]:
        raise ValueError("OPSNET and BTS/FAA artifacts must share one snapshot")
    digest = hashlib.sha256(RAW.read_bytes()).hexdigest() if args.reuse_report and RAW.is_file() else fetch_report()
    table, = pd.read_html(StringIO(RAW.read_text(encoding="utf-8")))
    months = [f"{year}-{month:02d}" for year in (2024, 2025) for month in range(1, 13)]
    source_rows = []
    for _, row in table.iterrows():
        month, airport = str(row.iloc[0]).strip(), str(row.iloc[1]).strip().upper()
        if airport not in AIRPORTS:
            continue
        month = pd.to_datetime(month, format="%m/%Y").strftime("%Y-%m")
        vals = {}
        for name, idx in (("operations", 2), ("system_impact_delays", 3),
                          ("departure_system_impact", 5), ("occurred_at_delays", 9),
                          ("weather_system_impact", 16), ("volume_system_impact", 17),
                          ("equipment_system_impact", 18), ("runway_system_impact", 19),
                          ("other_system_impact", 20), ("mean_system_impact_minutes", 21),
                          ("total_system_impact_minutes", 22)):
            value = pd.to_numeric(row.iloc[idx], errors="coerce")
            vals[name] = None if pd.isna(value) else float(value)
        source_rows.append({"month": month, "airport": airport, **vals})
    panel = pd.DataFrame(source_rows)
    expected = {(month, airport) for month in months for airport in AIRPORTS}
    observed = set(zip(panel.month, panel.airport))
    if len(panel) != len(expected) or observed != expected:
        raise ValueError(f"OPSNET panel incomplete or duplicated: expected {len(expected)}, received {len(panel)}")
    if panel[list(panel.columns[2:])].isna().any().any():
        raise ValueError("OPSNET target airport panel contains missing numeric fields")

    flights = pd.DataFrame(research["q1"]["departures"])
    flights = flights[flights.airport.isin(AIRPORTS) & flights.month.isin(months)]
    joined = panel.merge(flights, on=["month", "airport"], how="left", validate="one_to_one")
    if len(joined) != 288 or joined.departures.isna().any() or (joined.departures <= 0).any():
        raise ValueError("BTS/OPSNET matched airport-month panel is incomplete")
    joined["bts_departure_late_rate"] = 100 * joined.departure_late / joined.departures
    joined["opsnet_occurrence_per_1000_operations"] = 1000 * joined.occurred_at_delays / joined.operations
    pooled = spearmanr(joined.bts_departure_late_rate,
                       joined.opsnet_occurrence_per_1000_operations).statistic
    within_x = joined.bts_departure_late_rate - joined.groupby("airport").bts_departure_late_rate.transform("mean")
    within_y = (joined.opsnet_occurrence_per_1000_operations -
                joined.groupby("airport").opsnet_occurrence_per_1000_operations.transform("mean"))
    within = float(np.corrcoef(within_x, within_y)[0, 1]) if within_x.std() and within_y.std() else None
    rng = np.random.default_rng(20261203)
    airports = sorted(AIRPORTS)
    boot = []
    for _ in range(2000):
        selected = rng.choice(airports, size=len(airports), replace=True)
        pieces = []
        for draw, airport in enumerate(selected):
            piece = joined[joined.airport == airport].copy()
            piece["_boot_cluster"] = draw
            pieces.append(piece)
        sample = pd.concat(pieces, ignore_index=True)
        x = sample.bts_departure_late_rate - sample.groupby("_boot_cluster").bts_departure_late_rate.transform("mean")
        y = sample.opsnet_occurrence_per_1000_operations - sample.groupby("_boot_cluster").opsnet_occurrence_per_1000_operations.transform("mean")
        if x.std() and y.std():
            boot.append(float(np.corrcoef(x, y)[0, 1]))
    joined["system_impact_minutes_per_1000_operations"] = 1000 * joined.total_system_impact_minutes / joined.operations
    metrics = {"airport_months": len(joined), "airports": len(AIRPORTS),
        "pooled_spearman_occurrence_rate_vs_bts_departure_late_rate": float(pooled),
        "within_airport_pearson_after_monthly_airport_demeaning": within,
        "within_airport_cluster_bootstrap_95_ci": list(map(float, np.quantile(boot, [0.025, 0.975]))) if boot else None,
        "annual": []}
    for year in ("2024", "2025"):
        frame = joined[joined.month.str.startswith(year)]
        avg = frame.groupby("airport")[["bts_departure_late_rate", "opsnet_occurrence_per_1000_operations",
                                            "system_impact_minutes_per_1000_operations"]].mean()
        metrics["annual"].append({"year": year, "airport_count": len(avg),
            "airport_mean_spearman": float(spearmanr(avg.bts_departure_late_rate,
                                  avg.opsnet_occurrence_per_1000_operations).statistic),
            "mean_bts_departure_late_rate_pct": float(avg.bts_departure_late_rate.mean()),
            "mean_opsnet_occurrence_per_1000_operations": float(avg.opsnet_occurrence_per_1000_operations.mean()),
            "mean_opsnet_system_impact_minutes_per_1000_operations": float(avg.system_impact_minutes_per_1000_operations.mean())})
    entry = {"snapshot": research["snapshot"], "status": "passed", "period": ["2024-01", "2025-12"],
        "grain": "airport-month", "sources": [{"url": QUERY_URL, "manual": MANUAL, "raw_sha256": digest,
        "raw_bytes": RAW.stat().st_size, "query": "Declared airport panel (12 airports); standard delays report; monthly January 2024–December 2025; grouped by report month and airport."}],
        "panel": joined.sort_values(["month", "airport"]).to_dict("records"), "metrics": metrics,
        "interpretation": "OPSNET facility-month pressure is contextual triangulation only. Reportable FAA delays, BTS scheduled departures, and denominators differ; this is not independent flight-level validation, causal identification, or proof of a common shock.",
        "definitions": {"occurred_at_delays": "FAA delays occurred at this airport; compare only as a facility-month pressure indicator.",
        "system_impact_delays": "FAA delays attributed to system impact at this facility; it is not the same event grain as occurred-at delays.",
        "system_impact_minutes": "FAA-reported total minutes for system-impact delays; not BTS passenger-delay minutes or financial cost."}}
    write_json(OUT / "opsnet.json", entry)
    write_json(ROOT / "data/manifest/opsnet.json", {"snapshot": entry["snapshot"], "status": entry["status"],
        "period": entry["period"], "sources": entry["sources"], "rows": len(joined), "metrics": metrics})
    print(f"OPSNET PASS: {len(joined)} airport-months; pooled rho={pooled:.3f}; within-airport r={within:.3f}")


if __name__ == "__main__":
    main()
