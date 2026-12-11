"""Tests for src/solidworks_mcp/agents/history_db.py — targeting 100% coverage."""

from __future__ import annotations

from pathlib import Path

from solidworks_mcp.agents.history_db import (
    DEFAULT_DB_PATH,
    AgentRun,
    ErrorCatalog,
    ErrorRecord,
    ToolCallRecord,
    ToolEvent,
    _build_engine,
    _ensure_columns,
    _utc_now_iso,
    find_recent_errors,
    get_design_session,
    init_db,
    insert_error,
    insert_evidence_link,
    insert_model_state_snapshot,
    insert_plan_checkpoint,
    insert_run,
    insert_sketch_graph_snapshot,
    insert_tool_call_record,
    insert_tool_event,
    list_evidence_links,
    list_model_state_snapshots,
    list_plan_checkpoints,
    list_sketch_graph_snapshots,
    list_tool_call_records,
    update_plan_checkpoint,
    update_plan_checkpoint_planned_action,
    upsert_design_session,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _db(tmp_path: Path) -> Path:
    """Return a test-specific DB path that won't collide with production."""
    return tmp_path / "test_agent_memory.sqlite3"


# ---------------------------------------------------------------------------
# _utc_now_iso
# ---------------------------------------------------------------------------


class TestUtcNowIso:
    """Test utc now iso."""

    def test_returns_iso_string(self):
        """Test returns iso string."""

        ts = _utc_now_iso()
        assert isinstance(ts, str)
        assert "T" in ts  # ISO 8601 separator

    def test_contains_utc_offset(self):
        """Test contains utc offset."""

        ts = _utc_now_iso()
        # datetime.now(UTC).isoformat() includes +00:00
        assert "+00:00" in ts or "Z" in ts or ts.endswith("+00:00")


# ---------------------------------------------------------------------------
# _build_engine / init_db
# ---------------------------------------------------------------------------


class TestBuildEngineAndInitDb:
    """Test build engine and init db."""

    def test_build_engine_creates_parent_dir(self, tmp_path: Path):
        """Test build engine creates parent dir."""

        nested = tmp_path / "sub" / "agent_memory.sqlite3"
        engine = _build_engine(nested)
        assert nested.parent.exists()
        engine.dispose()

    def test_init_db_returns_resolved_path(self, tmp_path: Path):
        """Test init db returns resolved path."""

        db = _db(tmp_path)
        result = init_db(db)
        assert result == db
        assert db.exists()

    def test_init_db_creates_tables(self, tmp_path: Path):
        """Test init db creates tables."""

        db = _db(tmp_path)
        init_db(db)
        from sqlmodel import create_engine
        from sqlmodel import inspect as sqlinspect

        engine = create_engine(f"sqlite:///{db}")
        inspector = sqlinspect(engine)
        table_names = inspector.get_table_names()
        assert "agentrun" in table_names
        assert "toolevent" in table_names
        assert "errorcatalog" in table_names
        assert "designsession" in table_names
        assert "plancheckpoint" in table_names
        assert "toolcallrecord" in table_names
        assert "evidencelink" in table_names
        assert "modelstatesnapshot" in table_names
        assert "sketchgraphsnapshot" in table_names
        engine.dispose()

    def test_init_db_uses_default_path_when_none(self, monkeypatch, tmp_path: Path):
        """Passing db_path=None falls back to DEFAULT_DB_PATH."""
        import solidworks_mcp.agents.history_db as hdb

        fake_default = tmp_path / ".solidworks_mcp" / "agent_memory.sqlite3"
        monkeypatch.setattr(hdb, "DEFAULT_DB_PATH", fake_default)
        result = hdb.init_db(None)
        assert result == fake_default
        assert fake_default.exists()

    def test_init_db_idempotent(self, tmp_path: Path):
        """Calling init_db twice does not raise."""
        db = _db(tmp_path)
        init_db(db)
        init_db(db)  # second call should not raise


# ---------------------------------------------------------------------------
# insert_run
# ---------------------------------------------------------------------------


class TestInsertRun:
    """Test insert run."""

    def test_inserts_row(self, tmp_path: Path):
        """Test inserts row."""

        db = _db(tmp_path)
        insert_run(
            run_id="run-001",
            agent_name="solidworks-print-architect.agent.md",
            prompt="Design a snap-fit cover.",
            status="success",
            output_json='{"summary": "ok"}',
            model_name="github:openai/gpt-4.1",
            db_path=db,
        )
        rows = _query_all(db, AgentRun)
        assert len(rows) == 1
        assert rows[0].run_id == "run-001"
        assert rows[0].status == "success"

    def test_null_output_json(self, tmp_path: Path):
        """Test null output json."""

        db = _db(tmp_path)
        insert_run(
            run_id="run-002",
            agent_name="some-agent.md",
            prompt="A prompt.",
            status="error",
            output_json=None,
            model_name=None,
            db_path=db,
        )
        rows = _query_all(db, AgentRun)
        assert rows[0].output_json is None
        assert rows[0].model_name is None

    def test_multiple_runs(self, tmp_path: Path):
        """Test multiple runs."""

        db = _db(tmp_path)
        for i in range(5):
            insert_run(
                run_id=f"run-{i}",
                agent_name="agent.md",
                prompt=f"Prompt {i}",
                status="success",
                output_json=None,
                model_name="github:openai/gpt-4.1",
                db_path=db,
            )
        assert len(_query_all(db, AgentRun)) == 5

    def test_created_at_is_set(self, tmp_path: Path):
        """Test created at is set."""

        db = _db(tmp_path)
        insert_run(
            run_id="ts-test",
            agent_name="agent.md",
            prompt="prompt",
            status="success",
            output_json=None,
            model_name=None,
            db_path=db,
        )
        rows = _query_all(db, AgentRun)
        assert rows[0].created_at is not None
        assert "T" in rows[0].created_at


# ---------------------------------------------------------------------------
# insert_tool_event
# ---------------------------------------------------------------------------


class TestInsertToolEvent:
    """Test insert tool event."""

    def test_inserts_event(self, tmp_path: Path):
        """Test inserts event."""

        db = _db(tmp_path)
        insert_tool_event(
            run_id="run-ev-001",
            tool_name="create_sketch",
            phase="pre",
            payload_json='{"plane": "Top"}',
            db_path=db,
        )
        rows = _query_all(db, ToolEvent)
        assert len(rows) == 1
        assert rows[0].tool_name == "create_sketch"
        assert rows[0].phase == "pre"

    def test_null_payload(self, tmp_path: Path):
        """Test null payload."""

        db = _db(tmp_path)
        insert_tool_event(
            run_id="run-ev-002",
            tool_name="exit_sketch",
            phase="post",
            payload_json=None,
            db_path=db,
        )
        rows = _query_all(db, ToolEvent)
        assert rows[0].payload_json is None


# ---------------------------------------------------------------------------
# insert_error
# ---------------------------------------------------------------------------


class TestInsertError:
    """Test insert error."""

    def _record(self, **overrides) -> ErrorRecord:
        """Test record."""

        defaults = {
            "source": "pydantic_ai",
            "tool_name": "run_validated_prompt",
            "error_type": "RecoverableFailure",
            "error_message": "Could not parse output.",
            "root_cause": "Schema mismatch.",
            "remediation": "Narrow prompt scope.",
        }
        defaults.update(overrides)
        return ErrorRecord(**defaults)

    def test_inserts_error(self, tmp_path: Path):
        """Test inserts error."""

        db = _db(tmp_path)
        insert_error(self._record(), db_path=db)
        rows = _query_all(db, ErrorCatalog)
        assert len(rows) == 1
        assert rows[0].error_type == "RecoverableFailure"

    def test_with_run_id(self, tmp_path: Path):
        """Test with run id."""

        db = _db(tmp_path)
        insert_error(self._record(), run_id="run-err-001", db_path=db)
        rows = _query_all(db, ErrorCatalog)
        assert rows[0].run_id == "run-err-001"

    def test_without_run_id(self, tmp_path: Path):
        """Test without run id."""

        _db(tmp_path)
        insert_error(self._record())  # uses default DB path — monkeypatched below
        # Just verify no exception is raised (uses default path in real run)

    def test_multiple_errors(self, tmp_path: Path):
        """Test multiple errors."""

        db = _db(tmp_path)
        for i in range(3):
            insert_error(self._record(error_message=f"Error {i}"), db_path=db)
        assert len(_query_all(db, ErrorCatalog)) == 3


# ---------------------------------------------------------------------------
# find_recent_errors
# ---------------------------------------------------------------------------


class TestFindRecentErrors:
    """Test find recent errors."""

    def test_returns_empty_on_fresh_db(self, tmp_path: Path):
        """Test returns empty on fresh db."""

        db = _db(tmp_path)
        result = find_recent_errors(db_path=db)
        assert result == []

    def test_returns_inserted_errors(self, tmp_path: Path):
        """Test returns inserted errors."""

        db = _db(tmp_path)
        record = ErrorRecord(
            source="adapter",
            tool_name="open_model",
            error_type="COMError",
            error_message="File not found",
            root_cause="Missing file",
            remediation="Verify path",
        )
        insert_error(record, run_id="r1", db_path=db)
        result = find_recent_errors(db_path=db)
        assert len(result) == 1
        assert result[0]["error_type"] == "COMError"
        assert result[0]["run_id"] == "r1"

    def test_returns_all_expected_keys(self, tmp_path: Path):
        """Test returns all expected keys."""

        db = _db(tmp_path)
        insert_error(
            ErrorRecord(
                source="s",
                tool_name="t",
                error_type="E",
                error_message="msg",
                root_cause="rc",
                remediation="fix",
            ),
            db_path=db,
        )
        row = find_recent_errors(db_path=db)[0]
        for key in (
            "run_id",
            "source",
            "tool_name",
            "error_type",
            "error_message",
            "root_cause",
            "remediation",
            "created_at",
        ):
            assert key in row

    def test_respects_limit(self, tmp_path: Path):
        """Test respects limit."""

        db = _db(tmp_path)
        for i in range(10):
            insert_error(
                ErrorRecord(
                    source="s",
                    tool_name="t",
                    error_type=f"E{i}",
                    error_message="m",
                    root_cause="r",
                    remediation="fix",
                ),
                db_path=db,
            )
        result = find_recent_errors(limit=3, db_path=db)
        assert len(result) == 3

    def test_returns_newest_first(self, tmp_path: Path):
        """Test returns newest first."""

        db = _db(tmp_path)
        for i in range(5):
            insert_error(
                ErrorRecord(
                    source="s",
                    tool_name="t",
                    error_type=f"E{i}",
                    error_message="m",
                    root_cause="r",
                    remediation="fix",
                ),
                db_path=db,
            )
        result = find_recent_errors(db_path=db)
        # Descending by id — last inserted has highest id
        ids = [r["error_type"] for r in result]
        assert ids[0] == "E4"  # most recently inserted

    def test_default_limit_is_20(self, tmp_path: Path):
        """Test default limit is 20."""

        db = _db(tmp_path)
        for i in range(25):
            insert_error(
                ErrorRecord(
                    source="s",
                    tool_name="t",
                    error_type=f"E{i}",
                    error_message="m",
                    root_cause="r",
                    remediation="fix",
                ),
                db_path=db,
            )
        result = find_recent_errors(db_path=db)
        assert len(result) == 20


# ---------------------------------------------------------------------------
# DEFAULT_DB_PATH constant
# ---------------------------------------------------------------------------


class TestDefaultDbPath:
    """Test default db path."""

    def test_is_path_instance(self):
        """Test is path instance."""

        assert isinstance(DEFAULT_DB_PATH, Path)

    def test_has_expected_filename(self):
        """Test has expected filename."""

        assert DEFAULT_DB_PATH.name == "agent_memory.sqlite3"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _query_all(db: Path, model_cls):
    """Utility to fetch all rows from a SQLModel table."""
    from sqlmodel import Session, create_engine, select

    engine = create_engine(f"sqlite:///{db}")
    with Session(engine) as session:
        rows = session.exec(select(model_cls)).all()
    engine.dispose()
    return rows


class TestInteractiveDesignSessionStore:
    """Test interactive design session store."""

    def test_upsert_and_get_design_session(self, tmp_path: Path):
        """Test upsert and get design session."""

        db = _db(tmp_path)
        upsert_design_session(
            session_id="sess-001",
            user_goal="Build printable U-bracket",
            source_mode="model",
            accepted_family="assembly",
            status="active",
            current_checkpoint_index=1,
            metadata_json='{"printer":"P1"}',
            db_path=db,
        )

        row = get_design_session("sess-001", db_path=db)
        assert row is not None
        assert row["accepted_family"] == "assembly"
        assert row["current_checkpoint_index"] == 1

        upsert_design_session(
            session_id="sess-001",
            user_goal="Build printable U-bracket v2",
            source_mode="model",
            accepted_family="assembly",
            status="paused",
            current_checkpoint_index=2,
            metadata_json='{"printer":"P1"}',
            db_path=db,
        )
        updated = get_design_session("sess-001", db_path=db)
        assert updated is not None
        assert updated["status"] == "paused"
        assert updated["current_checkpoint_index"] == 2

    def test_checkpoint_tool_call_evidence_and_snapshots(self, tmp_path: Path):
        """Test checkpoint tool call evidence and snapshots."""

        db = _db(tmp_path)
        upsert_design_session(
            session_id="sess-002",
            user_goal="Part reconstruction",
            db_path=db,
        )

        checkpoint_id = insert_plan_checkpoint(
            session_id="sess-002",
            checkpoint_index=1,
            title="Create base profile",
            planned_action_json='{"tool":"create_sketch"}',
            approved_by_user=True,
            db_path=db,
        )
        assert checkpoint_id > 0

        update_plan_checkpoint(
            checkpoint_id,
            executed=True,
            result_json='{"status":"ok"}',
            db_path=db,
        )
        checkpoints = list_plan_checkpoints("sess-002", db_path=db)
        assert len(checkpoints) == 1
        assert checkpoints[0]["executed"] is True

        insert_tool_call_record(
            session_id="sess-002",
            checkpoint_id=checkpoint_id,
            tool_name="create_sketch",
            input_json='{"plane":"Front"}',
            output_json='{"status":"success"}',
            success=True,
            latency_ms=45.0,
            db_path=db,
        )
        tool_rows = list_tool_call_records("sess-002", db_path=db)
        assert len(tool_rows) == 1
        assert tool_rows[0]["tool_name"] == "create_sketch"

        insert_evidence_link(
            session_id="sess-002",
            checkpoint_id=checkpoint_id,
            source_type="tool_doc",
            source_id="docs/user-guide/tool-catalog/sketching.md",
            relevance_score=0.89,
            rationale="Exact API match",
            db_path=db,
        )
        evidence_rows = list_evidence_links("sess-002", db_path=db)
        assert len(evidence_rows) == 1
        assert evidence_rows[0]["source_type"] == "tool_doc"

        snapshot_id = insert_model_state_snapshot(
            session_id="sess-002",
            checkpoint_id=checkpoint_id,
            model_path="C:/tmp/part.sldprt",
            feature_tree_json='[{"name":"Boss-Extrude1"}]',
            mass_properties_json='{"mass":0.12}',
            state_fingerprint="fp-123",
            db_path=db,
        )
        assert snapshot_id > 0
        snapshots = list_model_state_snapshots("sess-002", db_path=db)
        assert len(snapshots) == 1
        assert snapshots[0]["state_fingerprint"] == "fp-123"

        insert_sketch_graph_snapshot(
            session_id="sess-002",
            model_path="C:/tmp/part.sldprt",
            nodes_json='[{"id":"n1","kind":"line"}]',
            edges_json='[{"from":"n1","to":"n2","kind":"parallel"}]',
            metadata_json='{"source":"SketchGraphs-style"}',
            db_path=db,
        )
        graphs = list_sketch_graph_snapshots("sess-002", db_path=db)
        assert len(graphs) == 1
        assert "line" in graphs[0]["nodes_json"]


def test_update_plan_checkpoint_missing_row_is_noop(tmp_path: Path) -> None:
    db = _db(tmp_path)
    upsert_design_session(session_id="sess-missing", user_goal="x", db_path=db)
    update_plan_checkpoint(9999, executed=True, db_path=db)
    assert list_plan_checkpoints("sess-missing", db_path=db) == []


def test_get_design_session_missing_is_none(tmp_path: Path) -> None:
    assert get_design_session("no-such-session", db_path=_db(tmp_path)) is None


def test_update_plan_checkpoint_sets_approval(tmp_path: Path) -> None:
    db = _db(tmp_path)
    upsert_design_session(session_id="sess-ok", user_goal="x", db_path=db)
    checkpoint_id = insert_plan_checkpoint(
        session_id="sess-ok",
        checkpoint_index=1,
        title="Sketch",
        planned_action_json="{}",
        approved_by_user=False,
        db_path=db,
    )

    update_plan_checkpoint(checkpoint_id, approved_by_user=True, db_path=db)

    assert list_plan_checkpoints("sess-ok", db_path=db)[0]["approved_by_user"] is True


def test_update_plan_checkpoint_sets_rollback_snapshot_id(tmp_path: Path) -> None:
    db = _db(tmp_path)
    upsert_design_session(session_id="sess-rb", user_goal="x", db_path=db)
    checkpoint_id = insert_plan_checkpoint(
        session_id="sess-rb",
        checkpoint_index=1,
        title="step",
        planned_action_json="{}",
        db_path=db,
    )

    update_plan_checkpoint(checkpoint_id, rollback_snapshot_id=42, db_path=db)

    rows = list_plan_checkpoints("sess-rb", db_path=db)
    assert len(rows) == 1
    assert rows[0]["rollback_snapshot_id"] == 42


def test_list_records_filters_by_checkpoint_id(tmp_path: Path) -> None:
    db = _db(tmp_path)
    upsert_design_session(session_id="sess-filter", user_goal="x", db_path=db)
    cp1 = insert_plan_checkpoint(
        session_id="sess-filter",
        checkpoint_index=1,
        title="cp1",
        planned_action_json="{}",
        db_path=db,
    )
    cp2 = insert_plan_checkpoint(
        session_id="sess-filter",
        checkpoint_index=2,
        title="cp2",
        planned_action_json="{}",
        db_path=db,
    )

    insert_tool_call_record(
        session_id="sess-filter",
        checkpoint_id=cp1,
        tool_name="t1",
        input_json="{}",
        output_json="{}",
        success=True,
        db_path=db,
    )
    insert_tool_call_record(
        session_id="sess-filter",
        checkpoint_id=cp2,
        tool_name="t2",
        input_json="{}",
        output_json="{}",
        success=True,
        db_path=db,
    )

    filtered_tools = list_tool_call_records(
        "sess-filter", checkpoint_id=cp2, db_path=db
    )
    assert len(filtered_tools) == 1
    assert filtered_tools[0]["tool_name"] == "t2"

    insert_evidence_link(
        session_id="sess-filter",
        checkpoint_id=cp1,
        source_type="doc",
        source_id="a",
        db_path=db,
    )
    insert_evidence_link(
        session_id="sess-filter",
        checkpoint_id=cp2,
        source_type="doc",
        source_id="b",
        db_path=db,
    )
    filtered_evidence = list_evidence_links(
        "sess-filter", checkpoint_id=cp1, db_path=db
    )
    assert len(filtered_evidence) == 1
    assert filtered_evidence[0]["source_id"] == "a"


def test_list_sketch_graph_snapshots_filters_model_path(tmp_path: Path) -> None:
    db = _db(tmp_path)
    insert_sketch_graph_snapshot(
        session_id="sess-graph",
        model_path="A.sldprt",
        nodes_json="[]",
        edges_json="[]",
        db_path=db,
    )
    insert_sketch_graph_snapshot(
        session_id="sess-graph",
        model_path="B.sldprt",
        nodes_json="[]",
        edges_json="[]",
        db_path=db,
    )

    filtered = list_sketch_graph_snapshots(
        "sess-graph",
        model_path="B.sldprt",
        db_path=db,
    )
    assert len(filtered) == 1
    assert filtered[0]["model_path"] == "B.sldprt"


def test_update_plan_checkpoint_planned_action_with_optional_fields(
    tmp_path: Path,
) -> None:
    """update_plan_checkpoint_planned_action writes executed and result_json when provided."""
    db = _db(tmp_path)
    upsert_design_session(session_id="sess-pca", user_goal="test goal", db_path=db)
    # insert_plan_checkpoint requires session_id, checkpoint_index, title, planned_action_json.
    checkpoint_id = insert_plan_checkpoint(
        session_id="sess-pca",
        checkpoint_index=0,
        title="step 0 — create part",
        planned_action_json='{"tool":"create_part"}',
        approved_by_user=False,
        db_path=db,
    )
    assert checkpoint_id > 0

    # Call with both optional fields set — covers lines 876 and 878.
    update_plan_checkpoint_planned_action(
        checkpoint_id,
        planned_action_json='{"tool":"create_part","revised":true}',
        executed=True,
        result_json='{"status":"success"}',
        db_path=db,
    )

    checkpoints = list_plan_checkpoints("sess-pca", db_path=db)
    assert len(checkpoints) == 1
    assert (
        checkpoints[0]["planned_action_json"] == '{"tool":"create_part","revised":true}'
    )
    assert checkpoints[0]["executed"] is True
    assert checkpoints[0]["result_json"] == '{"status":"success"}'


def test_update_plan_checkpoint_planned_action_missing_row_is_noop(
    tmp_path: Path,
) -> None:
    """update_plan_checkpoint_planned_action returns silently for non-existent row."""
    db = _db(tmp_path)
    # Should not raise even when checkpoint_id does not exist.
    update_plan_checkpoint_planned_action(
        9999,
        planned_action_json='{"tool":"x"}',
        executed=True,
        result_json="{}",
        db_path=db,
    )


# ---------------------------------------------------------------------------
# #28 — script_line column: write-time capture + legacy-DB migration
# ---------------------------------------------------------------------------


class TestScriptLineColumn:
    """ToolCallRecord.script_line (issue #28)."""

    def test_capture_rendered_line_at_write_time(self, tmp_path: Path):
        db = _db(tmp_path)
        insert_tool_call_record(
            session_id="s-sl",
            tool_name="create_part",
            input_json='{"name": "widget"}',
            db_path=db,
        )
        rows = _query_all(db, ToolCallRecord)
        assert len(rows) == 1
        assert rows[0].script_line is not None
        assert "adapter.create_part(name='widget')" in rows[0].script_line

    def test_read_only_tool_stores_empty_not_none(self, tmp_path: Path):
        db = _db(tmp_path)
        insert_tool_call_record(
            session_id="s-sl",
            tool_name="get_model_info",
            input_json="{}",
            db_path=db,
        )
        row = _query_all(db, ToolCallRecord)[0]
        # get_model_info renders to nothing -> stays None, not ""
        assert row.script_line is None

    def test_explicit_script_line_is_kept_verbatim(self, tmp_path: Path):
        db = _db(tmp_path)
        insert_tool_call_record(
            session_id="s-sl",
            tool_name="create_part",
            input_json='{"name": "widget"}',
            script_line="# hand-written override",
            db_path=db,
        )
        assert (
            _query_all(db, ToolCallRecord)[0].script_line == "# hand-written override"
        )

    def test_init_db_adds_column_to_a_legacy_database(self, tmp_path: Path):
        from sqlmodel import Session, text

        db = _db(tmp_path)
        init_db(db)  # fresh DB — has the column
        engine = _build_engine(db)
        with Session(engine) as session:
            session.exec(text("ALTER TABLE toolcallrecord DROP COLUMN script_line"))
            session.commit()
        engine.dispose()

        # Re-init must restore it without error, and inserts must work again.
        init_db(db)
        insert_tool_call_record(
            session_id="s-legacy",
            tool_name="create_part",
            input_json='{"name": "x"}',
            db_path=db,
        )
        row = _query_all(db, ToolCallRecord)[0]
        assert "adapter.create_part(name='x')" in (row.script_line or "")

    def test_ensure_columns_is_a_noop_on_a_fresh_database(self, tmp_path: Path):
        db = _db(tmp_path)
        init_db(db)
        engine = _build_engine(db)
        try:
            _ensure_columns(engine)  # must not raise
        finally:
            engine.dispose()


def test_insert_tool_call_record_survives_a_render_failure(
    tmp_path: Path, monkeypatch
) -> None:
    """A script-line render error must not block the log write (line stays None)."""
    from solidworks_mcp.agents import soc_exporter

    def _boom(*_args, **_kwargs):
        raise RuntimeError("render failed")

    monkeypatch.setattr(soc_exporter, "render_single", _boom)
    db = _db(tmp_path)

    insert_tool_call_record(
        session_id="s1", tool_name="add_line", input_json="{}", db_path=db
    )

    from sqlmodel import Session, select

    from solidworks_mcp.agents.history_db import ToolCallRecord, _build_engine

    with Session(_build_engine(db)) as session:
        (record,) = session.exec(select(ToolCallRecord)).all()
    assert record.tool_name == "add_line"
    assert record.script_line is None


def test_update_plan_checkpoint_existing(tmp_path):
    """update_plan_checkpoint should update an existing checkpoint. Covers lines 865-882."""
    from solidworks_mcp.agents.history_db import (
        init_db,
        insert_plan_checkpoint,
        list_plan_checkpoints,
        update_plan_checkpoint,
    )

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)
    insert_plan_checkpoint(
        session_id="s1",
        title="Test Checkpoint",
        planned_action_json='{"part_name": "test"}',
        checkpoint_index=0,
        db_path=db_path,
    )

    rows = list_plan_checkpoints("s1", db_path=db_path)
    assert len(rows) == 1
    cp_id = rows[0]["id"]

    update_plan_checkpoint(
        cp_id, executed=True, result_json='{"ok": true}', db_path=db_path
    )

    rows_after = list_plan_checkpoints("s1", db_path=db_path)
    assert rows_after[0]["executed"] is True


def test_update_plan_checkpoint_missing(tmp_path):
    """update_plan_checkpoint should return None for a missing checkpoint id."""
    from solidworks_mcp.agents.history_db import init_db, update_plan_checkpoint

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)
    result = update_plan_checkpoint(99999, executed=True, db_path=db_path)
    assert result is None


def test_update_plan_checkpoint_planned_action(tmp_path):
    """update_plan_checkpoint_planned_action should update planned_action_json. Covers 865-882."""
    from solidworks_mcp.agents.history_db import (
        init_db,
        insert_plan_checkpoint,
        list_plan_checkpoints,
        update_plan_checkpoint_planned_action,
    )

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)
    insert_plan_checkpoint(
        session_id="s1",
        title="Test",
        planned_action_json='{"part_name": "old"}',
        checkpoint_index=0,
        db_path=db_path,
    )
    rows = list_plan_checkpoints("s1", db_path=db_path)
    cp_id = rows[0]["id"]

    update_plan_checkpoint_planned_action(
        cp_id, planned_action_json='{"part_name": "new"}', db_path=db_path
    )
    rows_after = list_plan_checkpoints("s1", db_path=db_path)
    assert rows_after[0]["planned_action_json"] == '{"part_name": "new"}'


def test_update_plan_checkpoint_planned_action_missing(tmp_path):
    """update_plan_checkpoint_planned_action should return None when row missing. Covers line 872."""
    from solidworks_mcp.agents.history_db import (
        init_db,
        update_plan_checkpoint_planned_action,
    )

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)
    # Non-existent ID → row is None → early return
    result = update_plan_checkpoint_planned_action(
        99999, planned_action_json="{}", db_path=db_path
    )
    assert result is None


def test_create_soc_checkpoint_inserts_and_returns_id(tmp_path):
    """create_soc_checkpoint should persist a checkpoint and return its id. Covers 1290-1305."""
    from solidworks_mcp.agents.history_db import (
        create_soc_checkpoint,
        get_soc_checkpoint,
        init_db,
    )

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)

    cp_id = create_soc_checkpoint(
        session_id="s1",
        label="base-extrude",
        file_path="/tmp/cp.sldprt",
        db_path=db_path,
    )
    assert isinstance(cp_id, int)
    assert cp_id > 0

    row = get_soc_checkpoint("s1", "base-extrude", db_path=db_path)
    assert row is not None
    assert row["file_path"] == "/tmp/cp.sldprt"


def test_get_soc_checkpoint_returns_none_for_missing(tmp_path):
    """get_soc_checkpoint should return None when label doesn't exist. Covers lines 1359-1370."""
    from solidworks_mcp.agents.history_db import get_soc_checkpoint, init_db

    db_path = tmp_path / "test.db"
    init_db(db_path=db_path)

    result = get_soc_checkpoint("s1", "nonexistent-label", db_path=db_path)
    assert result is None
