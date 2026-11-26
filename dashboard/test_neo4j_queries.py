"""
Testet die Neo4j-Abfragen des Dashboards und vergleicht die Ergebnisse mit dem CSV-Backend.

Aufruf (aus dem Projektordner):
    .venv\\Scripts\\python dashboard\\test_neo4j_queries.py

Das Passwort wird aus der Umgebungsvariable NEO4J_PASSWORD (Prozess- oder
Benutzerebene) gelesen, sonst abgefragt. Es wird nirgends ausgegeben oder gespeichert.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import date
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from neo4j import GraphDatabase  # noqa: E402

from backends import RAW_DIR, CsvBackend, Neo4jBackend, load_csv  # noqa: E402
from query_builder import ANALYSES, Filters, RuleSettings  # noqa: E402


def get_password() -> str:
    pw = os.getenv("NEO4J_PASSWORD")
    if not pw and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                pw = winreg.QueryValueEx(k, "NEO4J_PASSWORD")[0]
        except OSError:
            pw = None
    return pw or getpass("Neo4j password: ")


def main() -> int:
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    database = os.getenv("NEO4J_DATABASE", "neo4j")

    driver = GraphDatabase.driver(uri, auth=(user, get_password()))
    driver.verify_connectivity()
    neo = Neo4jBackend(driver, database)
    csv = CsvBackend(load_csv(RAW_DIR / "transactions.csv", RAW_DIR / "entities.csv"))

    print(f"Verbunden: {uri} / {database}")
    counts = neo._run("MATCH (e:Entity) WITH count(e) AS n "
                      "MATCH ()-[t:TRANSFER]->() RETURN n, count(t) AS m")
    print(f"Entity: {counts.loc[0, 'n']:,}  TRANSFER: {counts.loc[0, 'm']:,}")
    print("Zeitraum:", neo.date_bounds(), " Verwendungszwecke:", neo.purposes())

    rs = RuleSettings()
    cases = [
        ("ganzes Jahr", Filters(date(2025, 1, 1), date(2025, 12, 31), limit=100000)),
        ("E00003, 400–900 €", Filters(date(2025, 1, 1), date(2025, 12, 31),
                                      amount_min=400, amount_max=900,
                                      account="E00003", limit=100000)),
        ("IBAN, ausgehend, Q2", Filters(date(2025, 4, 1), date(2025, 6, 30),
                                    account="DE60572680512491952849",
                                    direction="out", limit=100000)),
    ]

    failures = 0
    print(f"\n{'Analyse':<22}{'Fall':<20}{'Neo4j':>8}{'CSV':>8}{'Zeit':>8}  Ergebnis")
    for label, f in cases:
        print(f"--- {label}")
        for analysis in ANALYSES:
            if analysis == "account_summary" and not f.account:
                continue
            try:
                t0 = time.time()
                n_df, _ = neo.run(analysis, f, rs)
                dt = time.time() - t0
                c_df, _ = csv.run(analysis, f, rs)
            except Exception as err:  # noqa: BLE001
                failures += 1
                print(f"{analysis:<22}{label[:18]:<20}  FEHLER: {type(err).__name__}: {err}")
                continue

            if analysis == "account_summary":
                key = ["counterparty_id", "direction"]
                same = (set(map(tuple, n_df[key].values))
                        == set(map(tuple, c_df[key].values)))
            else:
                same = set(n_df["transaction_id"]) == set(c_df["transaction_id"])
            failures += not same
            print(f"{analysis:<22}{label[:18]:<20}{len(n_df):>8}{len(c_df):>8}"
                  f"{dt:>7.2f}s  {'OK' if same else 'ABWEICHUNG'}")

    driver.close()
    print("\nERGEBNIS:", "Alle Tests bestanden." if not failures else f"{failures} Probleme.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
