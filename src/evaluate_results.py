
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "reports"

# Originaldaten: enthalten die echten Testlabels
original = pd.read_csv(
    RAW_DIR / "transactions.csv"
)

# Vom Algorithmus gefundene Transaktionen
detected = pd.read_csv(
    PROCESSED_DIR / "flagged_transactions.csv"
)

# Über die Transaktions-IDs abgleichen
original["detected"] = original["transaction_id"].isin(
    detected["transaction_id"]
)

original["actual_anomaly"] = (
    original["scenario_label"] != "NORMAL"
)

# Confusion matrix
tp = int(
    (original["actual_anomaly"] & original["detected"]).sum()
)
fp = int(
    (~original["actual_anomaly"] & original["detected"]).sum()
)
fn = int(
    (original["actual_anomaly"] & ~original["detected"]).sum()
)
tn = int(
    (~original["actual_anomaly"] & ~original["detected"]).sum()
)

precision = tp / (tp + fp) if tp + fp else 0
recall = tp / (tp + fn) if tp + fn else 0
f1 = (
    2 * precision * recall / (precision + recall)
    if precision + recall else 0
)

print("\n===== MODEL EVALUATION =====")
print(f"True Positives:  {tp}")
print(f"False Positives: {fp}")
print(f"False Negatives: {fn}")
print(f"True Negatives:  {tn}")

print(f"\nPrecision: {precision:.4f}")
print(f"Recall:    {recall:.4f}")
print(f"F1 Score:  {f1:.4f}")

# Erkennungsrate je Szenario
scenario_report = (
    original[original["actual_anomaly"]]
    .groupby("scenario_label")
    .agg(
        total=("transaction_id", "count"),
        detected=("detected", "sum")
    )
)

scenario_report["detection_rate"] = (
    scenario_report["detected"] /
    scenario_report["total"]
)

print("\n===== SCENARIO RESULTS =====")
print(scenario_report.to_string())

scenario_report.to_csv(
    REPORT_DIR / "scenario_evaluation.csv",
    encoding="utf-8-sig"
)

print("\nEvaluation report saved.")

# Untersuchen, aus welchen Regeln die False Positives stammen
fp_details = original.loc[
    (~original["actual_anomaly"]) &
    (original["detected"])
].merge(
    detected[["transaction_id", "finding"]],
    on="transaction_id",
    how="left"
)

print("\n===== FALSE POSITIVE ANALYSIS =====")

fp_by_rule = (
    fp_details["finding"]
    .fillna("")
    .str.rstrip(";")
    .str.split(";")
    .explode()
)

fp_by_rule = fp_by_rule[fp_by_rule != ""]

print("\nFalse positives by rule:")
print(fp_by_rule.value_counts().to_string())

print("\nAccounts with most false positives:")
print(
    fp_details.groupby("receiver_id")
    .size()
    .sort_values(ascending=False)
    .head(10)
    .to_string()
)

