"""Treasury PoV services: control API, agent runner, policy engine, portal host and SQL migrator.

One package, one image per service (selected with the SERVICE build argument), so the proposal contract,
authorisation and policy rules are shared rather than copied.
"""
