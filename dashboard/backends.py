"""
Datenquellen (Backends).

- CsvBackend:   fragt data/raw/*.csv mit pandas ab
- Neo4jBackend: fragt die Graphdatenbank unter bolt://localhost:7687 ab

Beide liefern DataFrames im gleichen Format; das Dashboard muss nicht
wissen, welche Quelle gewählt ist.
"""

from __future__ import annotations

import inspect
import os
from pathlib import Path

import pandas as pd

from query_builder import (
    Filters, RuleSettings, build_cypher, pandas_query,
)

BASE_DIR = Path(__file__).resolve().parent.parent
# In der Desktop-Version setzt der Launcher (launcher.py) den Datenordner über diese Variable
RAW_DIR = Path(os.getenv("FINFORENSICS_DATA_DIR", BASE_DIR / "data" / "raw"))

TX_COLUMNS = [
    "transaction_id", "date", "sender_id", "sender_name",
    "receiver_id", "receiver_name", "amount_eur", "purpose",
    "sender_iban", "receiver_iban",
]


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------

def load_csv(transactions_path: Path, entities_path: Path) -> pd.DataFrame:
    tx = pd.read_csv(transactions_path, encoding="utf-8-sig", dtype=str)
    tx["amount_eur"] = pd.to_numeric(tx["amount_eur"], errors="coerce")
    # Das Testlabel wird in der Analyse nicht verwendet (wie in analyze_transactions.py)
    tx = tx.drop(columns=["scenario_label"], errors="ignore")

    if entities_path.exists():
        ent = pd.read_csv(entities_path, encoding="utf-8-sig", dtype=str)
        names = ent.set_index("entity_id")["name"]
        tx["sender_name"] = tx["sender_id"].map(names)
        tx["receiver_name"] = tx["receiver_id"].map(names)
    else:
        tx["sender_name"] = None
        tx["receiver_name"] = None

    # Die Spalte "date" bleibt ISO-Text und wird per Textvergleich gefiltert
    return tx[TX_COLUMNS]


# ---- Musterregeln (pandas) -----------------------------------------------
# Jede Funktion erhält das zeitlich gefilterte DataFrame und liefert die markierten Zeilen.

def rule_high_value(df: pd.DataFrame, rs: RuleSettings) -> pd.DataFrame:
    return df[df["amount_eur"] >= rs.high_value_min]


def rule_repeated_payment(df: pd.DataFrame, rs: RuleSettings) -> pd.DataFrame:
    keys = ["sender_id", "receiver_id", "amount_eur"]
    counts = df.groupby(keys)["transaction_id"].transform("count")
    return df[counts >= rs.repeat_min_count]


def rule_many_to_one(df: pd.DataFrame, rs: RuleSettings) -> pd.DataFrame:
    cand = df[df["amount_eur"].between(rs.mto_amount_min, rs.mto_amount_max)]
    g = cand.groupby("receiver_id").agg(
        payment_count=("transaction_id", "count"),
        unique_senders=("sender_id", "nunique"),
    )
    targets = g[(g["payment_count"] >= rs.mto_min_count)
                & (g["unique_senders"] >= rs.mto_min_senders)].index
    return cand[cand["receiver_id"].isin(targets)]


def rule_many_small_payments(df: pd.DataFrame, rs: RuleSettings) -> pd.DataFrame:
    cand = df[df["amount_eur"] <= rs.small_amount_max]
    g = cand.groupby("receiver_id").agg(
        payment_count=("transaction_id", "count"),
        unique_senders=("sender_id", "nunique"),
    )
    targets = g[(g["payment_count"] >= rs.small_min_count)
                & (g["unique_senders"] >= rs.small_min_senders)].index
    return cand[cand["receiver_id"].isin(targets)]


def rule_chain_transfer(df: pd.DataFrame, rs: RuleSettings) -> pd.DataFrame:
    d = df.assign(ts=pd.to_datetime(df["date"], errors="coerce"))
    first = d[["transaction_id", "receiver_id", "ts", "amount_eur"]]
    second = d[["transaction_id", "sender_id", "ts", "amount_eur"]]
    links = first.merge(
        second,
        left_on=["receiver_id", "amount_eur"],
        right_on=["sender_id", "amount_eur"],
        suffixes=("_first", "_next"),
    )
    hours = (links["ts_next"] - links["ts_first"]).dt.total_seconds() / 3600
    valid = links[
        (links["transaction_id_first"] != links["transaction_id_next"])
        & (hours >= 0) & (hours <= rs.chain_max_hours)
    ]
    ids = set(valid["transaction_id_first"]) | set(valid["transaction_id_next"])
    return df[df["transaction_id"].isin(ids)]


PANDAS_RULES = {
    "HIGH_VALUE": rule_high_value,
    "REPEATED_PAYMENT": rule_repeated_payment,
    "MANY_TO_ONE": rule_many_to_one,
    "MANY_SMALL_PAYMENTS": rule_many_small_payments,
    "CHAIN_TRANSFER": rule_chain_transfer,
}


class CsvBackend:
    name = "CSV (pandas)"
    language = "python"

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def purposes(self) -> list[str]:
        return sorted(self.df["purpose"].dropna().unique().tolist())

    def date_bounds(self) -> tuple[str, str]:
        return self.df["date"].min()[:10], self.df["date"].max()[:10]

    def run(self, analysis: str, f: Filters, rs: RuleSettings
            ) -> tuple[pd.DataFrame, str]:
        if analysis == "transactions":
            expr, local = pandas_query(f)
            result = self.df.query(expr, local_dict=local)
            result = result.sort_values("date").head(f.limit)
            code = (
                f"params = {local!r}\n\n"
                f"result = df.query(\n    {expr!r},\n    local_dict=params,\n)"
                f".sort_values('date').head({f.limit})"
            )
            return result, code

        if analysis == "account_summary":
            if not f.account:
                raise ValueError(
                    "Für das Kontoprofil bitte ein Konto (entity_id oder IBAN) angeben.")
            expr, local = pandas_query(f)
            sub = self.df.query(expr, local_dict=local)
            result = account_summary(sub, f.account, f.direction).head(f.limit)
            code = (
                f"params = {local!r}\n\n"
                f"sub = df.query(\n    {expr!r},\n    local_dict=params,\n)\n"
                f"result = account_summary(sub, {f.account!r}, {f.direction!r})\n\n"
                + inspect.getsource(account_summary)
            )
            return result, code

        # Musterregel: Erkennung auf zeitlich gefilterten Daten, Kontofilter danach
        fn = PANDAS_RULES[analysis]
        expr, local = pandas_query(
            f, include_amount=False, include_account=False, include_purpose=False)
        base = self.df.query(expr, local_dict=local)
        flagged = fn(base, rs)

        code = (
            f"params = {local!r}\n"
            f"base = df.query({expr!r}, local_dict=params)\n"
            f"flagged = {fn.__name__}(base, rs)\n"
        )
        if f.account:
            acc_expr, acc_local = pandas_query(
                f, include_amount=False, include_purpose=False)
            flagged = flagged.query(acc_expr, local_dict=acc_local)
            code += (f"flagged = flagged.query({acc_expr!r}, "
                     f"local_dict={acc_local!r})\n")
        code += f"\n# rs = {rs!r}\n\n" + inspect.getsource(fn)

        result = flagged.sort_values("date").head(f.limit)
        return result.assign(finding=analysis), code


def account_summary(df: pd.DataFrame, account: str, direction: str) -> pd.DataFrame:
    is_out = (df["sender_id"] == account) | (df["sender_iban"] == account)
    d = df.assign(
        direction=is_out.map({True: "out", False: "in"}),
        counterparty_id=df["receiver_id"].where(is_out, df["sender_id"]),
        counterparty_name=df["receiver_name"].where(is_out, df["sender_name"]),
        account_id=df["sender_id"].where(is_out, df["receiver_id"]),
    )
    if direction != "both":
        d = d[d["direction"] == direction]
    out = (
        d.groupby(["account_id", "counterparty_id", "counterparty_name", "direction"],
                  dropna=False)
        .agg(tx_count=("transaction_id", "count"),
             total_eur=("amount_eur", "sum"),
             first_date=("date", "min"),
             last_date=("date", "max"))
        .reset_index()
        .sort_values("total_eur", ascending=False)
    )
    out["total_eur"] = out["total_eur"].round(2)
    return out


# --------------------------------------------------------------------------
# Neo4j
# --------------------------------------------------------------------------

class Neo4jBackend:
    name = "Neo4j (Cypher)"
    language = "cypher"

    def __init__(self, driver, database: str):
        self.driver = driver
        self.database = database

    def _run(self, query: str, params: dict | None = None) -> pd.DataFrame:
        records, _, keys = self.driver.execute_query(
            query, params or {}, database_=self.database)
        return pd.DataFrame([r.data() for r in records], columns=keys)

    def purposes(self) -> list[str]:
        df = self._run(
            "MATCH ()-[t:TRANSFER]->() RETURN DISTINCT t.purpose AS p ORDER BY p")
        return df["p"].dropna().tolist()

    def date_bounds(self) -> tuple[str, str]:
        df = self._run(
            "MATCH ()-[t:TRANSFER]->() RETURN min(t.date) AS lo, max(t.date) AS hi")
        return str(df.loc[0, "lo"])[:10], str(df.loc[0, "hi"])[:10]

    def run(self, analysis: str, f: Filters, rs: RuleSettings
            ) -> tuple[pd.DataFrame, str]:
        query, params = build_cypher(analysis, f, rs)
        result = self._run(query, params)
        if analysis not in ("transactions", "account_summary"):
            result = result.assign(finding=analysis)

        param_lines = "\n".join(f"// ${k} = {v!r}" for k, v in params.items())
        return result, f"{param_lines}\n\n{query}"
