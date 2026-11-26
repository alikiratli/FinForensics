
from neo4j import GraphDatabase
from getpass import getpass

URI = "bolt://localhost:7687"
USERNAME = "neo4j"
DATABASE = "neo4j"

password = getpass("Neo4j password: ")

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, password)
)

try:
    driver.verify_connectivity()

    with driver.session(database=DATABASE) as session:
        result = session.run("""
            RETURN
                'FinancialForensics' AS project,
                'Connected successfully' AS status,
                1 AS test
        """)

        record = result.single()

        print("\n===== NEO4J CONNECTION TEST =====")
        print("Project:", record["project"])
        print("Status:", record["status"])
        print("Test:", record["test"])

except Exception as error:
    print("\nConnection error:", error)

finally:
    driver.close()
