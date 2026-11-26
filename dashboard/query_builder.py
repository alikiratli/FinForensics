"""
Abfragegenerator.

Erzeugt aus den im Dashboard gewählten Filtern (Zeitraum, Betrag, Konto,
Richtung, Verwendungszweck) ausführbaren Abfragecode:

- parametrisierte Cypher-Abfrage für Neo4j
- pandas-`DataFrame.query()`-Ausdruck für CSV

Werte werden nicht in den Abfragetext eingesetzt, sondern als Parameter
übergeben (Schutz vor Cypher-Injection).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


# --------------------------------------------------------------------------
# Filter und Regel-Einstellungen
# --------------------------------------------------------------------------

@dataclass
class Filters:
    date_from: date
    date_to: date
    amount_min: float | None = None
    amount_max: float | None = None
    account: str | None = None          # entity_id (E00001) oder IBAN
    direction: str = "both"             # both | out | in
    purposes: list[str] = field(default_factory=list)
    limit: int = 5000

    @property
    def date_from_str(self) -> str:
        return self.date_from.isoformat()

    @property
    def date_to_exclusive_str(self) -> str:
        # Beginn des Folgetags, damit der Endtag eingeschlossen ist
        return (self.date_to + timedelta(days=1)).isoformat()


@dataclass
class RuleSettings:
    high_value_min: float = 50000.0
    repeat_min_count: int = 5
    mto_amount_min: float = 400.0
    mto_amount_max: float = 900.0
    mto_min_count: int = 10
    mto_min_senders: int = 10
    small_amount_max: float = 250.0
    small_min_count: int = 10
    small_min_senders: int = 10
    chain_max_hours: float = 48.0


ANALYSES = {
    "transactions": "Transaktionssuche",
    "account_summary": "Kontoprofil (Gegenparteien)",
    "HIGH_VALUE": "Muster: Hohe Beträge",
    "REPEATED_PAYMENT": "Muster: Wiederholte gleiche Beträge",
    "MANY_TO_ONE": "Muster: Viele Absender → ein Empfänger",
    "MANY_SMALL_PAYMENTS": "Muster: Viele Kleinzahlungen",
    "CHAIN_TRANSFER": "Muster: Kettenüberweisungen",
}

RULES = [k for k in ANALYSES if k.isupper()]


# --------------------------------------------------------------------------
# Cypher (Neo4j)
# --------------------------------------------------------------------------

TX_RETURN = """
RETURN t.transaction_id AS transaction_id,
       t.date           AS date,
       s.entity_id      AS sender_id,
       s.name           AS sender_name,
       r.entity_id      AS receiver_id,
       r.name           AS receiver_name,
       t.amount_eur     AS amount_eur,
       t.purpose        AS purpose,
       t.sender_iban    AS sender_iban,
       t.receiver_iban  AS receiver_iban
ORDER BY date
LIMIT $limit"""

ACCOUNT_MATCH_S = "(s.entity_id = $account OR s.iban = $account)"
ACCOUNT_MATCH_R = "(r.entity_id = $account OR r.iban = $account)"


def _common_params(f: Filters) -> dict:
    return {
        "date_from": f.date_from_str,
        "date_to": f.date_to_exclusive_str,
        "limit": int(f.limit),
    }


def _date_clause(alias: str = "t") -> str:
    return f"{alias}.date >= $date_from AND {alias}.date < $date_to"


def _account_clause(f: Filters) -> str | None:
    if not f.account:
        return None
    if f.direction == "out":
        return ACCOUNT_MATCH_S
    if f.direction == "in":
        return ACCOUNT_MATCH_R
    return f"({ACCOUNT_MATCH_S} OR {ACCOUNT_MATCH_R})"


def cypher_transactions(f: Filters) -> tuple[str, dict]:
    params = _common_params(f)
    where = [_date_clause()]

    if f.amount_min is not None:
        where.append("t.amount_eur >= $amount_min")
        params["amount_min"] = float(f.amount_min)
    if f.amount_max is not None:
        where.append("t.amount_eur <= $amount_max")
        params["amount_max"] = float(f.amount_max)

    acc = _account_clause(f)
    if acc:
        where.append(acc)
        params["account"] = f.account

    if f.purposes:
        where.append("t.purpose IN $purposes")
        params["purposes"] = list(f.purposes)

    query = (
        "MATCH (s:Entity)-[t:TRANSFER]->(r:Entity)\n"
        "WHERE " + "\n  AND ".join(where) + TX_RETURN
    )
    return query, params


def cypher_account_summary(f: Filters) -> tuple[str, dict]:
    if not f.account:
        raise ValueError("Für das Kontoprofil bitte ein Konto (entity_id oder IBAN) angeben.")

    params = _common_params(f)
    params["account"] = f.account
    params["direction"] = f.direction

    where = [_date_clause()]
    if f.amount_min is not None:
        where.append("t.amount_eur >= $amount_min")
        params["amount_min"] = float(f.amount_min)
    if f.amount_max is not None:
        where.append("t.amount_eur <= $amount_max")
        params["amount_max"] = float(f.amount_max)
    if f.purposes:
        where.append("t.purpose IN $purposes")
        params["purposes"] = list(f.purposes)

    query = (
        "MATCH (a:Entity)\n"
        "WHERE a.entity_id = $account OR a.iban = $account\n"
        "MATCH (a)-[t:TRANSFER]-(c:Entity)\n"
        "WHERE " + "\n  AND ".join(where) + "\n"
        "WITH a, c, t,\n"
        "     CASE WHEN startNode(t) = a THEN 'out' ELSE 'in' END AS direction\n"
        "WHERE $direction = 'both' OR direction = $direction\n"
        "RETURN a.entity_id          AS account_id,\n"
        "       c.entity_id          AS counterparty_id,\n"
        "       c.name               AS counterparty_name,\n"
        "       direction,\n"
        "       count(t)             AS tx_count,\n"
        "       round(sum(t.amount_eur) * 100) / 100 AS total_eur,\n"
        "       min(t.date)          AS first_date,\n"
        "       max(t.date)          AS last_date\n"
        "ORDER BY total_eur DESC\n"
        "LIMIT $limit"
    )
    return query, params


def cypher_rule(rule: str, f: Filters, rs: RuleSettings) -> tuple[str, dict]:
    """Regeln für verdächtige Muster.

    Die Erkennung läuft auf allen (zeitlich gefilterten) Daten; der
    Kontofilter wird ERST DANACH angewendet. So verfälscht ein Kontofilter
    die Gruppenstatistiken nicht.
    """
    params = _common_params(f)

    if rule == "HIGH_VALUE":
        params["high_value_min"] = float(rs.high_value_min)
        body = (
            "MATCH (s:Entity)-[t:TRANSFER]->(r:Entity)\n"
            f"WHERE {_date_clause()}\n"
            "  AND t.amount_eur >= $high_value_min"
        )

    elif rule == "REPEATED_PAYMENT":
        params["repeat_min_count"] = int(rs.repeat_min_count)
        body = (
            "MATCH (s:Entity)-[t:TRANSFER]->(r:Entity)\n"
            f"WHERE {_date_clause()}\n"
            "WITH s, r, t.amount_eur AS amount, collect(t) AS transfers\n"
            "WHERE size(transfers) >= $repeat_min_count\n"
            "UNWIND transfers AS t"
        )

    elif rule == "MANY_TO_ONE":
        params.update(
            mto_amount_min=float(rs.mto_amount_min),
            mto_amount_max=float(rs.mto_amount_max),
            mto_min_count=int(rs.mto_min_count),
            mto_min_senders=int(rs.mto_min_senders),
        )
        body = (
            "MATCH (s:Entity)-[t:TRANSFER]->(r:Entity)\n"
            f"WHERE {_date_clause()}\n"
            "  AND t.amount_eur >= $mto_amount_min\n"
            "  AND t.amount_eur <= $mto_amount_max\n"
            "WITH r, collect({s: s, t: t}) AS rows, count(DISTINCT s) AS senders\n"
            "WHERE size(rows) >= $mto_min_count AND senders >= $mto_min_senders\n"
            "UNWIND rows AS row\n"
            "WITH row.s AS s, row.t AS t, r"
        )

    elif rule == "MANY_SMALL_PAYMENTS":
        params.update(
            small_amount_max=float(rs.small_amount_max),
            small_min_count=int(rs.small_min_count),
            small_min_senders=int(rs.small_min_senders),
        )
        body = (
            "MATCH (s:Entity)-[t:TRANSFER]->(r:Entity)\n"
            f"WHERE {_date_clause()}\n"
            "  AND t.amount_eur <= $small_amount_max\n"
            "WITH r, collect({s: s, t: t}) AS rows, count(DISTINCT s) AS senders\n"
            "WHERE size(rows) >= $small_min_count AND senders >= $small_min_senders\n"
            "UNWIND rows AS row\n"
            "WITH row.s AS s, row.t AS t, r"
        )

    elif rule == "CHAIN_TRANSFER":
        params["chain_max_hours"] = float(rs.chain_max_hours)
        body = (
            "MATCH (a:Entity)-[t1:TRANSFER]->(b:Entity)-[t2:TRANSFER]->(c:Entity)\n"
            f"WHERE {_date_clause('t1')}\n"
            f"  AND {_date_clause('t2')}\n"
            "  AND t1 <> t2\n"
            "  AND t1.amount_eur = t2.amount_eur\n"
            "  AND datetime(t2.date) >= datetime(t1.date)\n"
            "  AND datetime(t2.date) <= datetime(t1.date)\n"
            "      + duration({minutes: toInteger($chain_max_hours * 60)})\n"
            "UNWIND [[a, t1, b], [b, t2, c]] AS hop\n"
            "WITH DISTINCT hop[0] AS s, hop[1] AS t, hop[2] AS r"
        )

    else:
        raise ValueError(f"Unbekannte Regel: {rule}")

    tail = "\nWITH s, t, r"
    acc = _account_clause(f)
    if acc:
        params["account"] = f.account
        tail += f"\nWHERE {acc}"

    return body + tail + TX_RETURN, params


def build_cypher(analysis: str, f: Filters, rs: RuleSettings) -> tuple[str, dict]:
    if analysis == "transactions":
        return cypher_transactions(f)
    if analysis == "account_summary":
        return cypher_account_summary(f)
    return cypher_rule(analysis, f, rs)


# --------------------------------------------------------------------------
# pandas (CSV)
# --------------------------------------------------------------------------

def pandas_query(f: Filters, include_amount: bool = True,
                 include_account: bool = True,
                 include_purpose: bool = True) -> tuple[str, dict]:
    """Ausdruck und lokale Variablen für `DataFrame.query()`.

    Der Ausdruck wird im CSV-Backend unverändert ausgeführt; der im
    Dashboard angezeigte Code ist genau der Code, der läuft.
    """
    expr = ["date >= @date_from", "date < @date_to"]
    local = {"date_from": f.date_from_str, "date_to": f.date_to_exclusive_str}

    if include_amount and f.amount_min is not None:
        expr.append("amount_eur >= @amount_min")
        local["amount_min"] = float(f.amount_min)
    if include_amount and f.amount_max is not None:
        expr.append("amount_eur <= @amount_max")
        local["amount_max"] = float(f.amount_max)

    if include_account and f.account:
        local["account"] = f.account
        s = "(sender_id == @account or sender_iban == @account)"
        r = "(receiver_id == @account or receiver_iban == @account)"
        if f.direction == "out":
            expr.append(s)
        elif f.direction == "in":
            expr.append(r)
        else:
            expr.append(f"({s} or {r})")

    if include_purpose and f.purposes:
        expr.append("purpose in @purposes")
        local["purposes"] = list(f.purposes)

    return " and ".join(expr), local
