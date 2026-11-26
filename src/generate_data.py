
import random
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

random.seed(42)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

# 1. Fiktive Personen und Unternehmen
entities = []

for i in range(5000):
    entity_type = random.choice(["PERSON", "COMPANY"])

    entities.append({
        "entity_id": f"E{i+1:05d}",
        "entity_type": entity_type,
        "name": f"Fictional_{entity_type}_{i+1:05d}",
        "iban": f"DE{random.randint(10000000000000000000, 99999999999999999999)}"
    })

entities_df = pd.DataFrame(entities)

# 2. Normale Finanztransaktionen
transactions = []
start_date = datetime(2025, 1, 1)

for i in range(100000):
    sender = random.choice(entities)
    receiver = random.choice(entities)

    while receiver["entity_id"] == sender["entity_id"]:
        receiver = random.choice(entities)

    amount = round(random.uniform(10, 5000), 2)
    date = start_date + timedelta(
        minutes=random.randint(0, 525600)
    )

    transactions.append({
        "transaction_id": f"T{i+1:06d}",
        "date": date.isoformat(),
        "sender_id": sender["entity_id"],
        "receiver_id": receiver["entity_id"],
        "sender_iban": sender["iban"],
        "receiver_iban": receiver["iban"],
        "amount_eur": amount,
        "purpose": random.choice([
            "Invoice payment",
            "Consulting",
            "Services",
            "Goods",
            "Transfer"
        ]),
        "scenario_label": "NORMAL"
    })

transactions_df = pd.DataFrame(transactions)

# 3. Kontrollierte, synthetische Muster
# Dies sind keine echten Beweise für Straftaten, sondern Testfälle für die Analyse.

# A) Wiederholte Überweisungen mit gleichem Betrag
repeat_sender = entities[0]
repeat_receiver = entities[1]

for i in range(8):
    transactions_df.loc[i, [
        "sender_id", "sender_iban",
        "receiver_id", "receiver_iban",
        "amount_eur", "scenario_label"
    ]] = [
        repeat_sender["entity_id"], repeat_sender["iban"],
        repeat_receiver["entity_id"], repeat_receiver["iban"],
        980.00, "REPEATED_AMOUNT"
    ]

# B) Geldfluss von vielen Konten auf ein Konto
hub = entities[2]

for i in range(8, 28):
    sender = entities[i + 10]
    transactions_df.loc[i, [
        "sender_id", "sender_iban",
        "receiver_id", "receiver_iban",
        "amount_eur", "scenario_label"
    ]] = [
        sender["entity_id"], sender["iban"],
        hub["entity_id"], hub["iban"],
        round(random.uniform(400, 900), 2),
        "MANY_TO_ONE"
    ]

# C) Ungewöhnlich hohe Beträge
for i in range(28, 38):
    transactions_df.loc[i, "amount_eur"] = round(
        random.uniform(50000, 100000), 2
    )
    transactions_df.loc[i, "scenario_label"] = "HIGH_VALUE"


# D) Aufeinanderfolgende Überweisungen in kurzem Abstand
chain_entities = entities[50:55]

chain_start = start_date + timedelta(days=100)

for i in range(4):
    transactions_df.loc[38 + i, [
        "date",
        "sender_id", "sender_iban",
        "receiver_id", "receiver_iban",
        "amount_eur", "scenario_label"
    ]] = [
        (chain_start + timedelta(hours=i)).isoformat(),
        chain_entities[i]["entity_id"],
        chain_entities[i]["iban"],
        chain_entities[i + 1]["entity_id"],
        chain_entities[i + 1]["iban"],
        7500.00,
        "CHAIN_TRANSFER"
    ]


# E) Viele kleine Überweisungen an denselben Empfänger
small_receiver = entities[60]

for i in range(42, 62):
    sender = entities[i + 100]
    transactions_df.loc[i, [
        "sender_id", "sender_iban",
        "receiver_id", "receiver_iban",
        "amount_eur", "scenario_label"
    ]] = [
        sender["entity_id"], sender["iban"],
        small_receiver["entity_id"], small_receiver["iban"],
        round(random.uniform(50, 200), 2),
        "MANY_SMALL_PAYMENTS"
    ]

# 4. Dateien speichern
entities_df.to_csv(
    RAW_DIR / "entities.csv",
    index=False,
    encoding="utf-8-sig"
)

transactions_df.to_csv(
    RAW_DIR / "transactions.csv",
    index=False,
    encoding="utf-8-sig"
)

print("====================================")
print("MINI FINANCIAL FORENSICS LAB")
print("Synthetic data generation completed")
print("====================================")
print(f"Entities: {len(entities_df):,}")
print(f"Transactions: {len(transactions_df):,}")
print("\nScenario distribution:")
print(transactions_df["scenario_label"].value_counts())
print(f"\nFiles saved to: {RAW_DIR}")
