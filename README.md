# FinForensics – Mini Financial Forensics Lab

> **Entwicklung:** Einzelprojekt von Ali Kiratli. Dashboard und Desktop-Paket KI-gestützt entwickelt mit [Claude Code](https://claude.com/claude-code).

Ein kleines Finanzforensik-Labor für zu Hause: **100.000 synthetische
Banktransaktionen** werden erzeugt, in einer **Neo4j-Graphdatenbank** abgelegt
und mit regelbasierten Verfahren auf **verdächtige Muster** untersucht – etwa
Geldflüsse vieler Absender auf ein Konto oder schnelle Kettenüberweisungen.

Ein **interaktives Dashboard** macht die Analysen ohne Programmierkenntnisse
nutzbar: Datenquelle, Zeitraum, Betragsbereich und Konto wählen – die Abfrage
wird im Hintergrund automatisch erzeugt und ausgeführt, das Ergebnis erscheint
als Tabelle, Diagramm und Geldflussnetz. Das Dashboard gibt es auch als
**Windows-Programm mit Installer**.

> Alle Daten sind frei erfunden (`Fictional_PERSON_…`, `Fictional_COMPANY_…`).
> Sie enthalten keine realen Personen, Unternehmen oder Kontodaten.

![Hauptansicht: Transaktionssuche](docs/screenshots/01-hauptansicht-tabelle.jpg)

## Download

**Windows-Installer:** [Neueste Version unter *Releases*](https://github.com/alikiratli/FinForensics/releases/latest)

| Datei | Inhalt |
|---|---|
| `FinForensics-Setup-1.0.0.exe` | Dashboard mit deutscher Oberfläche |
| `FinForensics-Turkce-Setup-1.0.0.exe` | Dashboard mit türkischer Oberfläche |

Auf dem Zielrechner muss **nichts zusätzlich installiert** werden – Python und
alle Bibliotheken sind im Paket enthalten, ebenso die Beispieldaten.
Ausnahmen:

- Das Anwendungsfenster nutzt die **Microsoft Edge WebView2 Runtime**. Sie ist
  unter Windows 11 und aktuellem Windows 10 vorinstalliert; fehlt sie, weist der
  Installer darauf hin.
- Für den **Neo4j-Modus** wird ein erreichbarer Neo4j-Server benötigt (lokal oder
  im Netzwerk). Der CSV-Modus funktioniert eigenständig.
- Die EXE ist nicht digital signiert. Windows SmartScreen kann deshalb beim
  ersten Start warnen („Weitere Informationen“ → „Trotzdem ausführen“).

## Funktionen des Dashboards

- **Zwei Datenquellen:** CSV-Dateien (pandas) oder Neo4j (Cypher)
- **Filter:** Zeitraum, Betrag von/bis, Konto (entity_id oder IBAN),
  Richtung (ein-/ausgehend), Verwendungszweck
- **Analysen**

  | Analyse | Regel |
  |---|---|
  | Transaktionssuche | alle Filter |
  | Kontoprofil | Gegenparteien eines Kontos, Summen ein-/ausgehend, Nettozufluss |
  | Hohe Beträge (`HIGH_VALUE`) | Betrag ≥ 50.000 € |
  | Wiederholte gleiche Beträge (`REPEATED_PAYMENT`) | gleicher Absender → Empfänger, gleicher Betrag, ≥ 5-mal |
  | Viele Absender → ein Empfänger (`MANY_TO_ONE`) | 400–900 €, ≥ 10 verschiedene Absender |
  | Viele Kleinzahlungen (`MANY_SMALL_PAYMENTS`) | ≤ 250 €, ≥ 10 verschiedene Absender |
  | Kettenüberweisungen (`CHAIN_TRANSFER`) | A → B → C, gleicher Betrag, innerhalb von 48 Stunden |

  Alle Schwellenwerte lassen sich in der Seitenleiste anpassen.
- **Automatisch erzeugte Abfragen:** parametrisiertes Cypher für Neo4j bzw. ein
  pandas-`query()`-Ausdruck für CSV. Der angezeigte Code ist genau der Code,
  der das Ergebnis liefert.
- **Darstellung:** Tabelle (CSV-Export), Diagramme, Geldflussnetz

### Diagramme

![Diagramme](docs/screenshots/02-diagramme.jpg)

### Geldflussnetz

Muster *Viele Absender → ein Empfänger*: 22 Überweisungen von 22 verschiedenen
Konten auf das Konto E00003 (rot umrandet). Die Linienstärke entspricht dem
Gesamtbetrag.

![Geldflussnetz](docs/screenshots/03-geldflussnetz.jpg)

### Automatisch erzeugter Abfragecode (Neo4j)

![Abfragecode](docs/screenshots/04-abfragecode-cypher.jpg)

## Ergebnisse

In die synthetischen Daten wurden fünf Testszenarien eingebaut
(`src/generate_data.py`). Die Analyse arbeitet **ohne** die Szenario-Labels;
erst die Auswertung (`src/evaluate_results.py`) vergleicht mit ihnen.

| Szenario | Transaktionen | erkannt |
|---|---:|---:|
| `CHAIN_TRANSFER` | 4 | 4 |
| `HIGH_VALUE` | 10 | 10 |
| `MANY_SMALL_PAYMENTS` | 20 | 20 |
| `MANY_TO_ONE` | 20 | 20 |
| `REPEATED_AMOUNT` | 8 | 8 |

Alle Szenarien werden vollständig erkannt. Im Dashboard markiert die Regel
`MANY_SMALL_PAYMENTS` nur die Kleinzahlungen selbst und nicht mehr sämtliche
Eingänge des Zielkontos; damit entfallen 16 Fehlalarme der ersten Version.

Die Neo4j- und die CSV-Abfragen liefern für alle Analysen identische
Transaktionen (`dashboard/test_neo4j_queries.py`, 20 von 20 Fällen). Die
Musterabfragen laufen in Neo4j jeweils in unter 2 Sekunden.

## Schnellstart (Quellcode)

Voraussetzung: Python 3.13, optional Neo4j (getestet mit Neo4j 2026.10).

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

# 1. Synthetische Daten erzeugen  -> data/raw/
.venv\Scripts\python src\generate_data.py

# 2. Regelbasierte Analyse         -> data/processed/, reports/
.venv\Scripts\python src\analyze_transactions.py

# 3. Auswertung gegen die Labels   -> reports/scenario_evaluation.csv
.venv\Scripts\python src\evaluate_results.py

# 4. Optional: in Neo4j importieren (fragt nach dem Passwort)
.venv\Scripts\python src\import_graph.py

# 5. Dashboard starten
.venv\Scripts\streamlit run dashboard\app.py
```

Das Neo4j-Passwort wird im Dashboard eingegeben oder über die
Umgebungsvariable `NEO4J_PASSWORD` gesetzt (weitere: `NEO4J_URI`,
`NEO4J_USER`, `NEO4J_DATABASE`). Es wird nirgends gespeichert.

## Desktop-Build

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build.ps1
```

- **PyInstaller** bündelt Python, Streamlit, pandas, den Neo4j-Treiber und die
  Beispieldaten nach `dist\FinForensics\`.
- **pywebview** zeigt das Dashboard in einem eigenen Fenster (Edge WebView2).
  Der Streamlit-Server läuft als unsichtbarer Kindprozess und wird mit dem
  Fenster beendet.
- **Inno Setup** erzeugt den Installer in `dist\installer\`
  (Startmenü, Desktop-Verknüpfung, Deinstallation, Installation ohne Adminrechte).

Server-Log: `%LOCALAPPDATA%\FinForensics\logs\server.log`

## Projektstruktur

```
src/                     Datenerzeugung, Analyse, Auswertung, Neo4j-Import
dashboard/
  app.py                 Streamlit-Oberfläche
  query_builder.py       Filter → Cypher / pandas-Abfrage (parametrisiert)
  backends.py            CSV- und Neo4j-Datenquelle, Musterregeln (pandas)
  charts.py              Altair-Diagramme, Graphviz-Geldflussnetz
  test_neo4j_queries.py  Abgleich Neo4j ↔ CSV
desktop/
  launcher.py            Fenster + Serverprozess
  FinForensics.spec      PyInstaller-Konfiguration
  installer.iss          Inno-Setup-Skript
  build.ps1              Build in einem Schritt
data/raw/                synthetische Daten (entities.csv, transactions.csv)
data/processed/          markierte Transaktionen
reports/                 CSV- und Excel-Berichte
docs/screenshots/        Bildschirmfotos
```

## Technik

Python 3.13 · pandas · Neo4j / Cypher · Streamlit · Altair · Graphviz ·
PyInstaller · pywebview · Inno Setup

## Lizenz

[MIT](LICENSE) © 2026 Ali Kiratli
