"""
Basic smoke tests for the brain-core FastAPI application.

These tests confirm that all endpoints are reachable and return valid response
shapes without requiring any external services.
"""

from fastapi.testclient import TestClient

from brain_core.api import app

client = TestClient(app)


def test_health():
    response = client.get("/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_sync_plan_empty():
    response = client.post("/v1/sync/plan", json={"reminders": [], "notes": []})
    assert response.status_code == 200
    data = response.json()
    assert "to_create_in_reminders" in data
    assert data["to_create_in_reminders"] == []


def test_review_run_empty():
    response = client.post("/v1/review/run", json={"reminders": [], "notes": []})
    assert response.status_code == 200
    data = response.json()
    assert "title" in data
    assert "content" in data
    assert "suggestions" in data


def test_daily_review_endpoint():
    response = client.post("/v1/review/daily", json={"reminders": [], "notes": [], "brain_root": "Brain"})
    assert response.status_code == 200
    data = response.json()
    assert "note_path" in data
    assert "content" in data


def test_weekly_review_endpoint():
    response = client.post("/v1/review/weekly", json={"reminders": [], "notes": [], "brain_root": "Brain"})
    assert response.status_code == 200
    data = response.json()
    assert "review_path" in data
    assert "synthesis_path" in data


def test_next_suggest_empty():
    response = client.post("/v1/next/suggest", json={"reminders": [], "notes": []})
    assert response.status_code == 200
    data = response.json()
    assert "level" in data
    assert "primary" in data
    assert "alternates" in data


# ---------------------------------------------------------------------------
# Milestone 4 endpoints
# ---------------------------------------------------------------------------


def test_health_includes_vector_store_and_reminders_mode():
    response = client.get("/v1/health")
    data = response.json()
    assert "vector_store" in data
    assert "reminders_mock" in data


def test_reindex_empty_notes():
    response = client.post("/v1/reindex", json={"notes": []})
    assert response.status_code == 200
    data = response.json()
    assert data["indexed_count"] == 0
    assert data["vector_store"] in ("null", "chroma")


def test_reindex_notes_without_brain_id_skipped():
    note = {
        "note_path": "Brain/Ideas/No ID.md",
        "frontmatter": {"title": "No ID"},
        "content": "some content",
        "links": [],
    }
    response = client.post("/v1/reindex", json={"notes": [note]})
    assert response.status_code == 200
    assert response.json()["indexed_count"] == 0


def test_reindex_notes_with_brain_id_counted():
    note = {
        "brain_id": "bd_20260314_abc",
        "note_path": "Brain/Ideas/Foo.md",
        "frontmatter": {"brain_id": "bd_20260314_abc", "title": "Foo", "type": "idea"},
        "content": "This is the content.",
        "links": [],
    }
    response = client.post("/v1/reindex", json={"notes": [note]})
    assert response.status_code == 200
    assert response.json()["indexed_count"] == 1


def test_query_empty_text_returns_empty():
    response = client.post("/v1/query", json={"text": "", "n_results": 5})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_query_null_store_always_empty():
    response = client.post("/v1/query", json={"text": "quantum entanglement", "n_results": 5})
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert isinstance(data["results"], list)


def test_suggest_links_empty_vault():
    response = client.post("/v1/suggest-links", json={"notes": [], "min_confidence": 0.2})
    assert response.status_code == 200
    assert response.json()["suggestions"] == []


def test_analyze_missing_links_empty_vault():
    response = client.post("/v1/links/analyze-missing", json={"notes": []})
    assert response.status_code == 200
    data = response.json()
    assert data["missing_notes"] == []
    assert data["restructure_suggestions"] == []


def test_suggest_links_with_shared_tags():
    notes = [
        {
            "note_path": "Brain/Ideas/A.md",
            "frontmatter": {"title": "Note A", "tags": ["python", "ml"]},
            "content": "",
            "links": [],
        },
        {
            "note_path": "Brain/Ideas/B.md",
            "frontmatter": {"title": "Note B", "tags": ["python"]},
            "content": "",
            "links": [],
        },
    ]
    response = client.post("/v1/suggest-links", json={"notes": notes, "min_confidence": 0.1})
    assert response.status_code == 200
    data = response.json()
    assert len(data["suggestions"]) > 0
    assert "from_path" in data["suggestions"][0]
    assert "confidence" in data["suggestions"][0]


def test_promote_valid_idea():
    note = {
        "brain_id": "bd_20260314_abc",
        "note_path": "Brain/Ideas/Big Idea.md",
        "frontmatter": {
            "brain_id": "bd_20260314_abc",
            "type": "idea",
            "title": "Big Idea",
            "status": "active",
            "source": "obsidian",
            "sync_state": "unsynced",
        },
        "content": "",
        "links": [],
    }
    response = client.post("/v1/promote", json={"note": note})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["updated_frontmatter"]["type"] == "project"
    assert data["updated_frontmatter"]["status"] == "active"


def test_import_research_endpoint():
    response = client.post(
        "/v1/import/research",
        json={"raw_content": "# Imported\n\nBody", "notes": [], "brain_root": "Brain"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["note_path"].startswith("Brain/Research/")
    assert "normalized_content" in data


def test_promote_invalid_type_returns_failure():
    note = {
        "note_path": "Brain/Research/Paper.md",
        "frontmatter": {
            "brain_id": "bd_20260314_xyz",
            "type": "research",
            "title": "Paper",
            "status": "active",
        },
        "content": "",
        "links": [],
    }
    response = client.post("/v1/promote", json={"note": note})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert data["error"] is not None


def test_dashboards_generate_returns_five_dashboards():
    response = client.post("/v1/dashboards/generate", json={"notes": [], "reminders": []})
    assert response.status_code == 200
    data = response.json()
    dashboards = data["dashboards"]
    expected = {"Goals.md", "Bucket List.md", "Everyday.md", "Open Loops.md", "Weekly Focus.md"}
    assert set(dashboards.keys()) == expected


# ---------------------------------------------------------------------------
# Two-way sync apply endpoint
# ---------------------------------------------------------------------------


def test_sync_apply_empty_diff_returns_zero_counts():
    diff = {
        "to_create_in_reminders": [],
        "to_update_in_reminders": [],
        "to_create_in_notes": [],
        "to_update_in_notes": [],
    }
    response = client.post("/v1/sync/apply", json=diff)
    assert response.status_code == 200
    data = response.json()
    assert data["reminders_created"] == 0
    assert data["reminders_updated"] == 0
    assert data["errors"] == []


def test_sync_apply_create_reminder_in_mock_adapter():
    """In mock mode, create_reminder succeeds without error."""
    brain_item = {
        "brain_id": "bd_20260314_aaa",
        "type": "task",
        "title": "Write project spec",
        "status": "pending",
        "source": "obsidian",
        "list_name": "Goals",
        "note_path": "Brain/Tasks/Write project spec.md",
        "reminder_id": None,
        "due_at": None,
        "tags": [],
        "links": [],
        "last_touched": None,
        "sync_state": "unsynced",
    }
    diff = {
        "to_create_in_reminders": [brain_item],
        "to_update_in_reminders": [],
        "to_create_in_notes": [],
        "to_update_in_notes": [],
    }
    response = client.post("/v1/sync/apply", json=diff)
    assert response.status_code == 200
    data = response.json()
    assert data["reminders_created"] == 1
    assert data["reminders_updated"] == 0
    assert data["errors"] == []


def test_sync_apply_create_skipped_without_list_name():
    """Items with no list_name are skipped with an error entry."""
    brain_item = {
        "brain_id": "bd_20260314_bbb",
        "type": "task",
        "title": "Orphan task",
        "status": "pending",
        "source": "obsidian",
        "list_name": None,
        "note_path": "Brain/Tasks/Orphan.md",
        "reminder_id": None,
        "due_at": None,
        "tags": [],
        "links": [],
        "last_touched": None,
        "sync_state": "unsynced",
    }
    diff = {
        "to_create_in_reminders": [brain_item],
        "to_update_in_reminders": [],
        "to_create_in_notes": [],
        "to_update_in_notes": [],
    }
    response = client.post("/v1/sync/apply", json=diff)
    assert response.status_code == 200
    data = response.json()
    assert data["reminders_created"] == 0
    assert len(data["errors"]) == 1
    assert "no list_name" in data["errors"][0]


def test_sync_apply_notes_to_create_forwarded_to_caller():
    """Note-side operations are returned for the plugin to apply."""
    reminder_item = {
        "brain_id": "bd_20260314_ccc",
        "type": "task",
        "title": "Reminder with no note",
        "status": "pending",
        "source": "reminders",
        "list_name": "Everyday",
        "note_path": None,
        "reminder_id": "rem-abc-123",
        "due_at": None,
        "tags": [],
        "links": [],
        "last_touched": None,
        "sync_state": "unsynced",
    }
    diff = {
        "to_create_in_reminders": [],
        "to_update_in_reminders": [],
        "to_create_in_notes": [reminder_item],
        "to_update_in_notes": [],
    }
    response = client.post("/v1/sync/apply", json=diff)
    assert response.status_code == 200
    data = response.json()
    assert len(data["notes_to_create"]) == 1
    assert data["notes_to_create"][0]["title"] == "Reminder with no note"


# ---------------------------------------------------------------------------
# AI endpoints (AI disabled by default in test env)
# ---------------------------------------------------------------------------


def test_ai_classify_disabled_returns_heuristic():
    response = client.post(
        "/v1/ai/classify",
        json={"content": "[ ] Buy groceries", "title": "Shopping task"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "suggested_type" in data
    assert "confidence" in data
    assert "reasoning" in data
    assert data["ai_enabled"] is False


def test_ai_classify_heuristic_detects_task_keywords():
    response = client.post(
        "/v1/ai/classify",
        json={
            "content": "TODO: finish the report by Monday. [ ] outline [ ] draft [ ] review",
            "title": "Weekly TODO",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["suggested_type"] == "task"


def test_ai_classify_respects_existing_type():
    response = client.post(
        "/v1/ai/classify",
        json={"content": "Random content", "title": "Some note", "existing_type": "research"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["suggested_type"] == "research"
    assert data["confidence"] == "high"


def test_ai_next_disabled_returns_raw_explanation():
    response = client.post(
        "/v1/ai/next",
        json={
            "primary": "Write project spec",
            "explanation": "This is your highest-scored focus note.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["narrative"] == "This is your highest-scored focus note."
    assert data["ai_enabled"] is False


def test_ai_review_narrative_disabled_returns_summary():
    response = client.post(
        "/v1/ai/review-narrative",
        json={"notes": [], "reminders": [], "focus_hint": ""},
    )
    assert response.status_code == 200
    data = response.json()
    assert "narrative" in data
    assert data["ai_enabled"] is False
    assert "0 notes" in data["narrative"]


def test_ai_review_narrative_counts_in_fallback():
    notes = [
        {
            "note_path": "Brain/Tasks/T.md",
            "frontmatter": {"type": "task", "status": "done"},
            "content": "",
            "links": [],
        },
        {
            "note_path": "Brain/Ideas/I.md",
            "frontmatter": {"type": "idea"},
            "content": "",
            "links": [],
        },
    ]
    response = client.post(
        "/v1/ai/review-narrative",
        json={"notes": notes, "reminders": [], "focus_hint": ""},
    )
    assert response.status_code == 200
    data = response.json()
    assert "2 notes" in data["narrative"]
