"""Diagramme (Altair) und Geldflussnetz (Graphviz DOT)."""

from __future__ import annotations

import altair as alt
import pandas as pd

# Kategoriale Farben aus der Referenzpalette, feste Reihenfolge
SERIES_1 = "#257de0"   # Blau – ausgehend / Gesamtvolumen
SERIES_2 = "#f47230"   # Orange – eingehend
HIGHLIGHT = "#ec4647"  # Rot – gesuchtes Konto (im Netz)

DIRECTION_SCALE = alt.Scale(domain=["out", "in"], range=[SERIES_1, SERIES_2])

# Deutsche Zahlen- und Datumsformate für Achsen und Tooltips (d3-Locale de-DE)
DE_LOCALE = {
    "number": {"decimal": ",", "thousands": ".", "grouping": [3],
               "currency": ["", " €"]},
    "time": {
        "dateTime": "%A, der %e. %B %Y, %X", "date": "%d.%m.%Y", "time": "%H:%M:%S",
        "periods": ["AM", "PM"],
        "days": ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag",
                 "Freitag", "Samstag"],
        "shortDays": ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"],
        "months": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
                   "August", "September", "Oktober", "November", "Dezember"],
        "shortMonths": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug",
                        "Sep", "Okt", "Nov", "Dez"],
    },
}


def _de(chart: alt.Chart) -> alt.Chart:
    return chart.configure(locale=DE_LOCALE)


def _base(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["ts"] = pd.to_datetime(d["date"], errors="coerce")
    return d


def volume_over_time(df: pd.DataFrame) -> alt.Chart:
    d = _base(df)
    span_days = (d["ts"].max() - d["ts"].min()).days if len(d) else 0
    if span_days > 120:
        unit, label, fmt = "yearmonth", "Monat", "%b %Y"
    elif span_days > 21:
        unit, label, fmt = "yearweek", "Woche", "%d.%m.%Y"
    else:
        unit, label, fmt = "yearmonthdate", "Tag", "%d.%m.%Y"

    return _de(
        alt.Chart(d)
        .mark_bar(color=SERIES_1, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X(f"{unit}(ts):T", title=label, axis=alt.Axis(format=fmt)),
            y=alt.Y("sum(amount_eur):Q", title="Gesamtbetrag (EUR)"),
            tooltip=[
                alt.Tooltip(f"{unit}(ts):T", title=label, format=fmt),
                alt.Tooltip("sum(amount_eur):Q", title="Summe EUR", format=",.2f"),
                alt.Tooltip("count():Q", title="Anzahl Transaktionen"),
            ],
        )
        .properties(height=280)
    )


def amount_histogram(df: pd.DataFrame) -> alt.Chart:
    return _de(
        alt.Chart(df)
        .mark_bar(color=SERIES_1, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("amount_eur:Q", bin=alt.Bin(maxbins=40), title="Betrag (EUR)"),
            y=alt.Y("count():Q", title="Anzahl Transaktionen"),
            tooltip=[
                alt.Tooltip("amount_eur:Q", bin=alt.Bin(maxbins=40), title="Bereich"),
                alt.Tooltip("count():Q", title="Anzahl Transaktionen"),
            ],
        )
        .properties(height=280)
    )


def top_accounts(df: pd.DataFrame, side: str, n: int = 15) -> alt.Chart:
    col = "receiver_id" if side == "in" else "sender_id"
    title = "Empfänger" if side == "in" else "Absender"
    color = SERIES_2 if side == "in" else SERIES_1
    agg = (
        df.groupby(col)
        .agg(total_eur=("amount_eur", "sum"), tx_count=("transaction_id", "count"))
        .reset_index()
        .nlargest(n, "total_eur")
    )
    return _de(
        alt.Chart(agg)
        .mark_bar(color=color, cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        .encode(
            y=alt.Y(f"{col}:N", sort="-x", title=title),
            x=alt.X("total_eur:Q", title="Gesamtbetrag (EUR)"),
            tooltip=[
                alt.Tooltip(f"{col}:N", title=title),
                alt.Tooltip("total_eur:Q", title="Summe EUR", format=",.2f"),
                alt.Tooltip("tx_count:Q", title="Anzahl Transaktionen"),
            ],
        )
        .properties(height=max(160, 22 * len(agg)))
    )


def purpose_breakdown(df: pd.DataFrame) -> alt.Chart:
    return _de(
        alt.Chart(df)
        .mark_bar(color=SERIES_1, cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        .encode(
            y=alt.Y("purpose:N", sort="-x", title="Verwendungszweck"),
            x=alt.X("count():Q", title="Anzahl Transaktionen"),
            tooltip=[
                alt.Tooltip("purpose:N", title="Verwendungszweck"),
                alt.Tooltip("count():Q", title="Anzahl Transaktionen"),
                alt.Tooltip("sum(amount_eur):Q", title="Summe EUR", format=",.2f"),
            ],
        )
        .properties(height=200)
    )


def counterparty_chart(summary: pd.DataFrame, n: int = 20) -> alt.Chart:
    top = summary.nlargest(n, "total_eur")
    return _de(
        alt.Chart(top)
        .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        .encode(
            y=alt.Y("counterparty_id:N", sort="-x", title="Gegenpartei"),
            x=alt.X("total_eur:Q", title="Gesamtbetrag (EUR)"),
            color=alt.Color("direction:N", scale=DIRECTION_SCALE,
                            legend=alt.Legend(title="Richtung", orient="top")),
            tooltip=[
                alt.Tooltip("counterparty_id:N", title="Gegenpartei"),
                alt.Tooltip("direction:N", title="Richtung"),
                alt.Tooltip("tx_count:Q", title="Anzahl Transaktionen"),
                alt.Tooltip("total_eur:Q", title="Summe EUR", format=",.2f"),
            ],
        )
        .properties(height=max(160, 22 * len(top)))
    )


# --------------------------------------------------------------------------
# Geldflussnetz
# --------------------------------------------------------------------------

def _q(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def network_dot(df: pd.DataFrame, highlight: str | None = None,
                max_edges: int = 150) -> tuple[str, int, int]:
    """Gibt die N größten Absender→Empfänger-Kanten (nach Betrag) als DOT zurück."""
    edges = (
        df.groupby(["sender_id", "receiver_id"])
        .agg(total_eur=("amount_eur", "sum"), tx_count=("transaction_id", "count"))
        .reset_index()
        .sort_values("total_eur", ascending=False)
    )
    total_edges = len(edges)
    edges = edges.head(max_edges)

    max_total = edges["total_eur"].max() if len(edges) else 1
    nodes = set(edges["sender_id"]) | set(edges["receiver_id"])

    # Kleines Netz (z. B. Kette): Fluss von links nach rechts. Großes /
    # sternförmiges Netz: radiales Layout, sonst stehen alle Knoten in einer Spalte.
    if len(nodes) <= 12:
        layout = 'layout=dot, rankdir=LR'
    else:
        layout = 'layout=twopi, ranksep=2.2, overlap=scale'

    lines = [
        "digraph G {",
        # size: maximale Zeichengröße in Zoll, damit auch große Netze in den
        # sichtbaren Bereich passen (kleinere Netze werden nicht vergrößert)
        f'  graph [{layout}, size="14,7.2", bgcolor="transparent", splines=true];',
        '  node  [shape=box, style="rounded,filled", fillcolor="#e8f1fc", '
        'color="#257de0", fontname="Helvetica", fontsize=10];',
        '  edge  [color="#8a8a8a", fontname="Helvetica", fontsize=8, '
        'fontcolor="#666666"];',
    ]
    hl = {highlight} if highlight else set()
    if highlight:
        # Wurde eine IBAN angegeben, in entity_id übersetzen
        m = df[(df["sender_iban"] == highlight)]
        if len(m):
            hl.add(m.iloc[0]["sender_id"])
        m = df[(df["receiver_iban"] == highlight)]
        if len(m):
            hl.add(m.iloc[0]["receiver_id"])

    for n in sorted(nodes):
        if n in hl:
            lines.append(f'  {_q(n)} [fillcolor="#fde3e3", color="{HIGHLIGHT}", penwidth=2];')
        else:
            lines.append(f"  {_q(n)};")

    for e in edges.itertuples():
        width = 0.8 + 3.2 * (e.total_eur / max_total)
        label = f"{e.total_eur:,.0f} €"
        if e.tx_count > 1:
            label += f" ({e.tx_count}x)"
        lines.append(
            f"  {_q(e.sender_id)} -> {_q(e.receiver_id)} "
            f'[penwidth={width:.2f}, label={_q(label)}];'
        )
    lines.append("}")
    return "\n".join(lines), len(edges), total_edges
