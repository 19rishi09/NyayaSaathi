"""Command-line tool that turns official Act / Rules PDFs into clean, validated rows in the database.

Not imported by the web app. Run it from the backend folder, for example:
    python -m ingest.run --status
    python -m ingest.run --act cpa2019 --dry-run
See backend/ingest/README.md.
"""
