"""
Mini Financial Forensics Lab – Dashboard

Start (aus dem Projektordner):
    .venv\\Scripts\\streamlit run dashboard\\app.py
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from backends import RAW_DIR, CsvBackend, Neo4jBackend, load_csv
from charts import (
    amount_histogram, counterparty_chart, network_dot, purpose_breakdown,
    top_accounts, volume_over_time,
)
from query_builder import ANALYSES, RULES, Filters, RuleSettings

st.set_page_config(
    page_title="Financial Forensics Dashboard",
    page_icon="🔎",
    layout="wide",
)


def eur(value: float) -> str:
    """Betrag im deutschen Format: 1.234,56 €"""
    s = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def num(value: int) -> str:
    return f"{value:,}".replace(",", ".")


# --------------------------------------------------------------------------
# Datenquellen (gecacht)
# --------------------------------------------------------------------------

@st.cache_data(show_spinner="CSV wird geladen …")
def cached_csv(tx_path: str, ent_path: str) -> pd.DataFrame:
    return load_csv(Path(tx_path), Path(ent_path))


@st.cache_resource(show_spinner="Verbindung zu Neo4j wird aufgebaut …")
def cached_driver(uri: str, user: str, password: str):
    from neo4j import GraphDatabase
    driver = GraphDatabase.driver(uri, auth=(user, password))
    driver.verify_connectivity()
    return driver


# --------------------------------------------------------------------------
# Seitenleiste: Datenquelle
# --------------------------------------------------------------------------

st.sidebar.title("🔎 Forensics Dashboard")
st.sidebar.caption("Synthetische Daten – keine realen Personen oder Unternehmen.")

source = st.sidebar.radio(
    "Datenbank", ["CSV (pandas)", "Neo4j (Graph)"], horizontal=True)

backend = None
try:
    if source.startswith("CSV"):
        data_dir = Path(st.sidebar.text_input(
            "Datenordner", str(RAW_DIR),
            help="Ordner mit transactions.csv und entities.csv",
        ).strip().strip('"'))
        csv_files = sorted(p.name for p in data_dir.glob("*.csv")) if data_dir.is_dir() else []
        if not csv_files:
            st.warning(f"In diesem Ordner wurde keine CSV-Datei gefunden: {data_dir}")
            st.stop()
        tx_default = csv_files.index("transactions.csv") if "transactions.csv" in csv_files else 0
        tx_file = st.sidebar.selectbox("Transaktionsdatei", csv_files, index=tx_default)
        backend = CsvBackend(cached_csv(str(data_dir / tx_file),
                                        str(data_dir / "entities.csv")))
        source_key = f"csv:{data_dir / tx_file}"
    else:
        with st.sidebar.expander("Neo4j-Verbindung", expanded=True):
            uri = st.text_input("URI", os.getenv("NEO4J_URI", "bolt://localhost:7687"))
            user = st.text_input("Benutzer", os.getenv("NEO4J_USER", "neo4j"))
            password = st.text_input(
                "Passwort", os.getenv("NEO4J_PASSWORD", ""), type="password")
            database = st.text_input("Datenbankname", os.getenv("NEO4J_DATABASE", "neo4j"))
        if not password:
            st.info("Bitte das Neo4j-Passwort in der Seitenleiste eingeben "
                    "(oder die Umgebungsvariable NEO4J_PASSWORD setzen).")
            st.stop()
        backend = Neo4jBackend(cached_driver(uri, user, password), database)
        source_key = f"neo4j:{uri}/{database}"
except Exception as err:  # Verbindungs- oder Dateifehler
    st.error(f"Verbindung zur Datenquelle fehlgeschlagen: {err}")
    st.stop()


@st.cache_data(show_spinner=False)
def cached_meta(source_key: str, _backend) -> tuple[list[str], str, str]:
    lo, hi = _backend.date_bounds()
    return _backend.purposes(), lo, hi


purposes_all, lo, hi = cached_meta(source_key, backend)
min_d, max_d = date.fromisoformat(lo), date.fromisoformat(hi)


# --------------------------------------------------------------------------
# Seitenleiste: Filter
# --------------------------------------------------------------------------

st.sidebar.divider()
analysis = st.sidebar.selectbox(
    "Analyse", list(ANALYSES), format_func=ANALYSES.get)

with st.sidebar.form("filter_form"):
    st.markdown("**Filter**")
    d_range = st.date_input(
        "Zeitraum", (min_d, max_d), min_value=min_d, max_value=max_d,
        format="DD.MM.YYYY")

    c1, c2 = st.columns(2)
    amt_min = c1.number_input("Betrag min. (€)", min_value=0.0, value=0.0, step=100.0)
    amt_max = c2.number_input("Betrag max. (€)", min_value=0.0, value=0.0, step=100.0,
                              help="0 = keine Obergrenze")

    account = st.text_input("Konto (entity_id oder IBAN)",
                            placeholder="z. B. E00003 oder DE…").strip()
    direction = st.radio(
        "Richtung", ["both", "out", "in"], horizontal=True,
        format_func={"both": "Beide", "out": "Ausgehend", "in": "Eingehend"}.get,
        help="Wirkt nur, wenn ein Konto angegeben ist.")
    purposes = st.multiselect("Verwendungszweck (purpose)", purposes_all,
                              placeholder="Alle")
    limit = st.number_input("Max. Ergebniszeilen", 100, 100000, 5000, step=500)

    rs = RuleSettings()
    if analysis in RULES:
        with st.expander("Regel-Schwellenwerte", expanded=False):
            if analysis == "HIGH_VALUE":
                rs.high_value_min = st.number_input("Mindestbetrag (€)", value=rs.high_value_min)
            elif analysis == "REPEATED_PAYMENT":
                rs.repeat_min_count = st.number_input(
                    "Min. Wiederholungen", 2, 100, rs.repeat_min_count)
            elif analysis == "MANY_TO_ONE":
                rs.mto_amount_min = st.number_input("Betrag von (€)", value=rs.mto_amount_min)
                rs.mto_amount_max = st.number_input("Betrag bis (€)", value=rs.mto_amount_max)
                rs.mto_min_count = st.number_input("Min. Zahlungen", 2, 1000, rs.mto_min_count)
                rs.mto_min_senders = st.number_input(
                    "Min. verschiedene Absender", 2, 1000, rs.mto_min_senders)
            elif analysis == "MANY_SMALL_PAYMENTS":
                rs.small_amount_max = st.number_input("Kleinbetrag bis (€)",
                                                      value=rs.small_amount_max)
                rs.small_min_count = st.number_input("Min. Zahlungen", 2, 1000, rs.small_min_count)
                rs.small_min_senders = st.number_input(
                    "Min. verschiedene Absender", 2, 1000, rs.small_min_senders)
            elif analysis == "CHAIN_TRANSFER":
                rs.chain_max_hours = st.number_input(
                    "Max. Zeitabstand (Stunden)", 1.0, 720.0, rs.chain_max_hours)
        st.caption("Bei Musteranalysen werden Betrags- und Zweckfilter nicht "
                   "verwendet; der Kontofilter wird nach der Erkennung angewendet.")

    submitted = st.form_submit_button("Abfrage ausführen", type="primary",
                                      width="stretch")

if isinstance(d_range, (tuple, list)) and len(d_range) == 2:
    d_from, d_to = d_range
else:  # nur ein Tag ausgewählt
    d_from = d_to = d_range[0] if isinstance(d_range, (tuple, list)) else d_range

filters = Filters(
    date_from=d_from,
    date_to=d_to,
    amount_min=amt_min or None,
    amount_max=amt_max or None,
    account=account or None,
    direction=direction,
    purposes=purposes,
    limit=int(limit),
)


# --------------------------------------------------------------------------
# Abfrage ausführen
# --------------------------------------------------------------------------

st.title(ANALYSES[analysis])
st.caption(f"Quelle: **{backend.name}**  ·  "
           f"{filters.date_from:%d.%m.%Y} – {filters.date_to:%d.%m.%Y}"
           + (f"  ·  Konto: **{filters.account}**" if filters.account else ""))

if submitted or "result" not in st.session_state:
    try:
        with st.spinner("Abfrage läuft …"):
            result, code = backend.run(analysis, filters, rs)
        st.session_state.update(result=result, code=code, analysis=analysis,
                                language=backend.language, ran_filters=filters)
    except ValueError as err:   # fehlende Eingabe (z. B. Kontoprofil ohne Konto)
        st.info(str(err))
        st.stop()
    except Exception as err:
        st.error(f"Abfragefehler: {err}")
        st.stop()

result: pd.DataFrame = st.session_state["result"]
code: str = st.session_state["code"]
ran_analysis: str = st.session_state["analysis"]
ran_filters: Filters = st.session_state["ran_filters"]

if ran_analysis != analysis:
    st.warning("Die Analyse wurde geändert – für ein neues Ergebnis "
               "**Abfrage ausführen** klicken.")

if result.empty:
    st.info("Mit diesen Filtern wurden keine Ergebnisse gefunden.")
    with st.expander("Erzeugte Abfrage"):
        st.code(code, language=st.session_state["language"])
    st.stop()


# --------------------------------------------------------------------------
# Kontoprofil
# --------------------------------------------------------------------------

if ran_analysis == "account_summary":
    out_ = result[result["direction"] == "out"]
    in_ = result[result["direction"] == "in"]
    k = st.columns(4)
    k[0].metric("Gegenparteien", num(result["counterparty_id"].nunique()))
    k[1].metric("Ausgehend gesamt", eur(out_["total_eur"].sum()),
                help=f"{int(out_['tx_count'].sum())} Transaktionen")
    k[2].metric("Eingehend gesamt", eur(in_["total_eur"].sum()),
                help=f"{int(in_['tx_count'].sum())} Transaktionen")
    k[3].metric("Nettozufluss", eur(in_["total_eur"].sum() - out_["total_eur"].sum()))

    tab_t, tab_g, tab_q = st.tabs(["📋 Tabelle", "📊 Diagramm", "🧾 Abfragecode"])
    with tab_t:
        st.dataframe(result, width="stretch", hide_index=True)
        st.download_button("CSV herunterladen",
                           result.to_csv(index=False).encode("utf-8-sig"),
                           "account_summary.csv", "text/csv")
    with tab_g:
        st.subheader("Größte Gegenparteien")
        st.altair_chart(counterparty_chart(result), width="stretch",
                        theme="streamlit")
    with tab_q:
        st.code(code, language=st.session_state["language"])
    st.stop()


# --------------------------------------------------------------------------
# Ergebnisse auf Transaktionsebene
# --------------------------------------------------------------------------

k = st.columns(4)
k[0].metric("Transaktionen", num(len(result)))
k[1].metric("Gesamtbetrag", eur(result["amount_eur"].sum()))
k[2].metric("Durchschnitt", eur(result["amount_eur"].mean()))
k[3].metric("Verschiedene Konten",
            num(pd.concat([result["sender_id"], result["receiver_id"]]).nunique()))

if len(result) >= ran_filters.limit:
    st.warning(f"Ergebnis auf {num(ran_filters.limit)} Zeilen begrenzt. "
               "Filter enger setzen oder das Limit erhöhen.")

tab_t, tab_g, tab_n, tab_q = st.tabs(
    ["📋 Tabelle", "📊 Diagramme", "🕸️ Geldflussnetz", "🧾 Abfragecode"])

with tab_t:
    st.dataframe(
        result, width="stretch", hide_index=True,
        column_config={
            "amount_eur": st.column_config.NumberColumn("amount_eur", format="%.2f €"),
        },
    )
    st.download_button("CSV herunterladen",
                       result.to_csv(index=False).encode("utf-8-sig"),
                       f"{ran_analysis.lower()}.csv", "text/csv")

with tab_g:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Volumen im Zeitverlauf")
        st.altair_chart(volume_over_time(result), width="stretch",
                        theme="streamlit")
    with c2:
        st.subheader("Betragsverteilung")
        st.altair_chart(amount_histogram(result), width="stretch",
                        theme="streamlit")
    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Größte Absender")
        st.altair_chart(top_accounts(result, "out"), width="stretch",
                        theme="streamlit")
    with c4:
        st.subheader("Größte Empfänger")
        st.altair_chart(top_accounts(result, "in"), width="stretch",
                        theme="streamlit")
    st.subheader("Nach Verwendungszweck")
    st.altair_chart(purpose_breakdown(result), width="stretch",
                    theme="streamlit")

with tab_n:
    max_edges = st.slider("Anzahl der angezeigten größten Verbindungen",
                          10, 400, 120, step=10)
    dot, shown, total = network_dot(result, ran_filters.account, max_edges)
    st.caption(f"Die {num(shown)} größten von {num(total)} Absender→Empfänger-"
               "Verbindungen (nach Betrag). Linienstärke = Gesamtbetrag. "
               + ("Das gesuchte Konto ist rot umrandet." if ran_filters.account else ""))
    if total > 400:
        st.info("Sehr viele Verbindungen – für ein aussagekräftiges Netz einen "
                "Konto- oder Musterfilter verwenden.")
    st.graphviz_chart(dot, width="content")

with tab_q:
    st.caption("Automatisch aus den Filtern erzeugter Code, der dieses Ergebnis liefert:")
    st.code(code, language=st.session_state["language"])
