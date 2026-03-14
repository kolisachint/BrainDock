"""
BrainDock configuration.

Values are loaded from environment variables / .env file.
All paths are absolute so the service can be started from any working directory.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class Settings:
    # ------------------------------------------------------------------ #
    # Service
    # ------------------------------------------------------------------ #
    host: str = os.getenv("BRAINDOCK_HOST", "127.0.0.1")
    port: int = int(os.getenv("BRAINDOCK_PORT", "8765"))

    # ------------------------------------------------------------------ #
    # Vault
    # ------------------------------------------------------------------ #
    # Absolute path to the Obsidian vault root.
    # TODO (Milestone 1+): user must set this in .env or pass via API.
    vault_root: Path = Path(os.getenv("BRAINDOCK_VAULT_ROOT", str(Path.home() / "ObsidianVault")))

    # Folder inside the vault managed by BrainDock (default: Brain).
    brain_root: str = os.getenv("BRAINDOCK_BRAIN_ROOT", "Brain")

    # ------------------------------------------------------------------ #
    # Reminders (macOS only)
    # ------------------------------------------------------------------ #
    # Protected reminder list names – never rename or merge these.
    protected_lists: list[str] = ["Goals", "Bucket List", "Everyday"]

    # When true (default), use MockRemindersAdapter (safe for dev/CI).
    # Set to false to use the real AppleScript adapter (macOS only).
    reminders_mock: bool = os.getenv("BRAINDOCK_REMINDERS_MOCK", "true").lower() == "true"

    # ------------------------------------------------------------------ #
    # Vector store
    # ------------------------------------------------------------------ #
    # Set BRAINDOCK_VECTOR_STORE=true to enable ChromaDB semantic search.
    # Requires: pip install 'brain-core[vector]'
    vector_store_enabled: bool = os.getenv("BRAINDOCK_VECTOR_STORE", "false").lower() == "true"

    # Persist directory for ChromaDB (relative to cwd or absolute).
    vector_persist_dir: str = os.getenv("BRAINDOCK_VECTOR_DIR", ".braindock/chroma")

    # ------------------------------------------------------------------ #
    # AI enrichment
    # ------------------------------------------------------------------ #
    # TODO (Milestone 4+): plug in an LLM for richer review and suggestions.
    ai_enabled: bool = os.getenv("BRAINDOCK_AI_ENABLED", "false").lower() == "true"


settings = Settings()
