# Scraping and data pipelines

- **Never write one output file from concurrent processes.** Give each worker its own output and merge with deduplication.
- **Filter on listing summaries before fetching per-item detail pages.**
- **Verify external or suggested endpoints and identifiers against a live source** before adding them to a catalog.
- **Keep config and test fixture files out of folders that loaders scan for data.**
