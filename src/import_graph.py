
import csv
from pathlib import Path
from getpass import getpass
from neo4j import GraphDatabase

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

ENTITY_FILE = RAW_DIR / "entities.csv"
TRANSACTION_FILE = RAW_DIR / "transactions.csv"

URI = "bolt://localhost:7687"
USERNAME = "neo4j"
DATABASE = "neo4j"

BATCH_SIZE = 1000

password = getpass("Neo4j password: ")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, password)
)


def create_schema(session):
    session.run("""
        CREATE CONSTRAINT entity_id_unique IF NOT EXISTS
        FOR (e:Entity)
        REQUIRE e.entity_id IS UNIQUE
    """).consume()


def import_entities(session):
    total = 0
    batch = []

    def write_batch(tx, rows):
        result = tx.run("""
            UNWIND $rows AS row
            MERGE (e:Entity {entity_id: row.entity_id})
            SET e.entity_type = row.entity_type,
                e.name = row.name,
                e.iban = row.iban
        """, rows=rows)
        result.consume()

    with open(ENTITY_FILE, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            batch.append(row)

            if len(batch) >= BATCH_SIZE:
                session.execute_write(write_batch, batch)
                total += len(batch)
                batch = []
                print(f"Entities imported: {total:,}")

    if batch:
        session.execute_write(write_batch, batch)
        total += len(batch)

    print(f"Total entities imported: {total:,}")



def import_transactions(session):
    total = 0
    batch = []

    def write_batch(tx, rows):
        result = tx.run("""
            UNWIND $rows AS row

            MATCH (sender:Entity {
                entity_id: row.sender_id
            })

            MATCH (receiver:Entity {
                entity_id: row.receiver_id
            })

            MERGE (sender)-[t:TRANSFER {
                transaction_id: row.transaction_id
            }]->(receiver)

            SET t.date = row.date,
                t.amount_eur = row.amount_eur,
                t.purpose = row.purpose,
                t.sender_iban = row.sender_iban,
                t.receiver_iban = row.receiver_iban
        """, rows=rows)

        result.consume()

    with open(
        TRANSACTION_FILE,
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:
            row["amount_eur"] = float(row["amount_eur"])
            batch.append(row)

            if len(batch) >= BATCH_SIZE:
                session.execute_write(write_batch, batch)
                total += len(batch)
                batch = []
                print(f"Transactions imported: {total:,}")

        if batch:
            session.execute_write(write_batch, batch)
            total += len(batch)

    print(f"Total transactions processed: {total:,}")

try:
    driver.verify_connectivity()

    with driver.session(database=DATABASE) as session:
        print("\nCreating database schema...")
        create_schema(session)

        print("\nImporting entities...")
        import_entities(session)

        print("\nImporting transactions...")
        import_transactions(session)

        print("\n===== IMPORT COMPLETED =====")

        result = session.run("""
            MATCH (e:Entity)
            RETURN count(e) AS entity_count
        """)

        print(
            "Entity nodes:",
            result.single()["entity_count"]
        )

        result = session.run("""
            MATCH ()-[t:TRANSFER]->()
            RETURN count(t) AS transfer_count
        """)

        print(
            "Transfer relationships:",
            result.single()["transfer_count"]
        )

except Exception as error:
    print("\nIMPORT ERROR:", error)
    raise

finally:
    driver.close()
