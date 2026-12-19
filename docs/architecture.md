# Architecture

The coordinator is the single backend boundary for shared coordination state. The web client communicates over REST now, with WebSocket support reserved for later phases. Each developer's local agent remains a separate Node.js process and will communicate with the coordinator through explicit contracts; it will not expose arbitrary commands or source trees.

SQLite is the Phase 1 persistence default behind SQLAlchemy. Configuration is environment-driven, and the database is initialized during application startup.

