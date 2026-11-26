
import pandas as pd
from pathlib import Path

# Projektordner festlegen
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Daten laden
df = pd.read_csv(RAW_DIR / "transactions.csv")

# Datums- und Betragsspalten aufbereiten
df["date"] = pd.to_datetime(df["date"], errors="coerce")
df["amount_eur"] = pd.to_numeric(
    df["amount_eur"], errors="coerce"
)

# Die Label-Spalte wird in der Analyse nicht verwendet.
# Der Algorithmus betrachtet ausschließlich die Transaktionsdaten.
df = df.drop(columns=["scenario_label"], errors="ignore")

df["finding"] = ""

# 1. Transaktionen mit hohem Betrag
high_value = df["amount_eur"] >= 50000
df.loc[high_value, "finding"] += "HIGH_VALUE;"

# 2. Gleicher Absender, gleicher Empfänger und gleicher Betrag
repeat_groups = (
    df.groupby(
        ["sender_id", "receiver_id", "amount_eur"]
    )
    .size()
    .reset_index(name="transaction_count")
)

repeated = repeat_groups[
    repeat_groups["transaction_count"] >= 5
]

repeat_keys = set(
    zip(
        repeated["sender_id"],
        repeated["receiver_id"],
        repeated["amount_eur"]
    )
)

for sender, receiver, amount in repeat_keys:
    mask = (
        (df["sender_id"] == sender)
        & (df["receiver_id"] == receiver)
        & (df["amount_eur"] == amount)
    )
    df.loc[mask, "finding"] += "REPEATED_PAYMENT;"

# 3. Überweisungen vieler Absender an einen Empfänger
incoming = (
    df.groupby("receiver_id")
    .agg(
        transaction_count=("transaction_id", "count"),
        unique_senders=("sender_id", "nunique"),
        total_amount=("amount_eur", "sum")
    )
    .reset_index()
)


# MANY_TO_ONE: Überweisungen verschiedener Absender
# in einem bestimmten Betragsbereich analysieren.

candidate_payments = df[
    df["amount_eur"].between(400, 900)
].copy()

many_to_one_groups = (
    candidate_payments.groupby("receiver_id")
    .agg(
        payment_count=("transaction_id", "count"),
        unique_senders=("sender_id", "nunique")
    )
    .reset_index()
)

target_accounts = set(
    many_to_one_groups[
        (many_to_one_groups["payment_count"] >= 10)
        & (many_to_one_groups["unique_senders"] >= 10)
    ]["receiver_id"]
)

# Nur Transaktionen im betreffenden Betragsbereich markieren
mask = (
    df["receiver_id"].isin(target_accounts)
    & df["amount_eur"].between(400, 900)
)

df.loc[mask, "finding"] += "MANY_TO_ONE;"


# 4. Viele Kleinzahlungen
small_payments = df[
    (df["amount_eur"] <= 250)
].groupby("receiver_id").agg(
    payment_count=("transaction_id", "count"),
    unique_senders=("sender_id", "nunique"),
    total_amount=("amount_eur", "sum")
).reset_index()

small_targets = set(
    small_payments[
        (small_payments["payment_count"] >= 10)
        & (small_payments["unique_senders"] >= 10)
    ]["receiver_id"]
)

df.loc[
    df["receiver_id"].isin(small_targets),
    "finding"
] += "MANY_SMALL_PAYMENTS;"


# 5. Analyse von Kettenüberweisungen
# Ist der Empfänger einer Transaktion der Absender der nächsten
# und stimmen die Beträge überein, die Verbindung prüfen.

first = df[
    ["transaction_id", "receiver_id", "date", "amount_eur"]
].copy()

second = df[
    ["transaction_id", "sender_id", "date", "amount_eur"]
].copy()

links = first.merge(
    second,
    left_on=["receiver_id", "amount_eur"],
    right_on=["sender_id", "amount_eur"],
    suffixes=("_first", "_next")
)

links["hours_between"] = (
    links["date_next"] - links["date_first"]
).dt.total_seconds() / 3600

valid_links = links[
    (links["transaction_id_first"] != links["transaction_id_next"])
    & (links["hours_between"] >= 0)
    & (links["hours_between"] <= 48)
]

# Beide Transaktionen der Kette markieren
chain_ids = set(valid_links["transaction_id_first"])
chain_ids.update(valid_links["transaction_id_next"])

df.loc[
    df["transaction_id"].isin(chain_ids),
    "finding"
] += "CHAIN_TRANSFER;"



# 6. Befunde herausfiltern
flagged = df[df["finding"] != ""].copy()

# Ergebnisse speichern
flagged.to_csv(
    PROCESSED_DIR / "flagged_transactions.csv",
    index=False,
    encoding="utf-8-sig"
)

incoming.to_csv(
    REPORT_DIR / "incoming_payment_analysis.csv",
    index=False,
    encoding="utf-8-sig"
)

# Zusammenfassung erstellen
summary = (
    flagged["finding"]
    .str.rstrip(";")
    .str.split(";")
    .explode()
    .value_counts()
)

summary.to_csv(
    REPORT_DIR / "analysis_summary.csv",
    header=["finding_count"],
    encoding="utf-8-sig"
)

# Excel-Bericht erstellen
summary_df = (
    summary.rename_axis("finding")
    .reset_index(name="finding_count")
)

excel_path = REPORT_DIR / "financial_analysis.xlsx"

with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:

    flagged.to_excel(
        writer,
        sheet_name="Flagged Transactions",
        index=False
    )

    incoming.to_excel(
        writer,
        sheet_name="Incoming Analysis",
        index=False
    )

    summary_df.to_excel(
        writer,
        sheet_name="Summary",
        index=False
    )

print(f"\nExcel report created: {excel_path}")


print("\n====================================")
print("FINANCIAL FORENSICS ANALYSIS")
print("====================================")
print(f"Total transactions: {len(df):,}")
print(f"Flagged transactions: {len(flagged):,}")
print("\nFinding distribution:")
print(summary)
print("\nTop incoming accounts:")
print(
    incoming.sort_values(
        "unique_senders", ascending=False
    ).head(10).to_string(index=False)
)
print("\nFiles saved:")
print(PROCESSED_DIR / "flagged_transactions.csv")
print(REPORT_DIR / "analysis_summary.csv")
print(REPORT_DIR / "incoming_payment_analysis.csv")
