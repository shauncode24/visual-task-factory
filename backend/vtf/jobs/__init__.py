"""Pipeline runs with user-chosen filters (spec §9.1).

An orchestrator like the CLI: it calls generation, M2, M3, M4 and analysis in
turn. The API only starts it as a separate process; it also runs headless.
"""
