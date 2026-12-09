"""Domain services: parsing, type inference, validation and ingestion.

Services hold the logic that is not HTTP-specific and not persistence-specific,
so the API layer stays thin and the same code can be exercised directly by tests
and by the `scripts/` tooling.
"""
