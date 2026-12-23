"""What a new user ran into (docs/reviews/ok-truth-1223.md, Stage A), one test each."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from scrapewatch.checks.rules import load_data_rules
from scrapewatch.cli.main import main
from scrapewatch.config import load_settings
from scrapewatch.errors import ConfigError, ReadError, RulesError
from scrapewatch.guard.rules import validate_rules_file
from scrapewatch.io.readers import read_records

RULES = (
    "schema_version: 1\nname: books\nkey: [url]\nfields:\n"
    "  title: {type: string, required: true, clean: [whitespace, html_entities]}\n"
    "  price: {type: number, required: true, min: 0, clean: [price]}\n"
    "  url:   {type: url, required: true, clean: [url]}\n"
)


def _run(args: list[str]) -> Any:
    return CliRunner().invoke(main, args, catch_exceptions=False)


def _books(path: Path, n: int = 30, price: str | None = None) -> Path:
    rows = [
        {"title": f"Book {i}", "price": price or f"£{10 + i}.99", "url": f"https://books.test/{i}"}
        for i in range(n)
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def _files(tmp_path: Path) -> tuple[Path, Path, Path]:
    rules = tmp_path / "rules.yml"
    rules.write_text(RULES, encoding="utf-8")
    return _books(tmp_path / "books.jsonl"), rules, tmp_path / "history"


def _command(args: list[str], cwd: Path, **env: str) -> subprocess.CompletedProcess[bytes]:
    full = {**os.environ, "PYTHONUTF8": "0", **env}
    return subprocess.run(
        [sys.executable, "-m", "scrapewatch", *args], cwd=cwd, env=full, capture_output=True
    )


# --- a console that is not UTF-8 ---------------------------------------------------------------


@pytest.mark.parametrize("encoding", ["ascii", "cp437", "cp1252"])
def test_a_hold_exits_2_on_a_console_that_cannot_print_the_summary(
    tmp_path: Path, encoding: str
) -> None:
    books, rules, history = _files(tmp_path)
    _books(books, price="n/a \u2192 \u2603")  # no usable record: a hold; no console has both
    done = _command(
        ["check", str(books), "--rules", str(rules), "--history", str(history)],
        tmp_path,
        PYTHONIOENCODING=encoding,
    )
    # Before the fix: UnicodeEncodeError after the verdict, and Python's exit code 1 ("warn").
    assert done.returncode == 2, done.stderr.decode("latin-1")
    # click writes UTF-8 to a stream that says ASCII; any other console gets its own encoding.
    out = done.stdout.decode("utf-8" if encoding == "ascii" else encoding)
    assert "HOLD" in out
    assert "Only 0 usable record(s)" in out
    if encoding != "ascii":
        assert "such as 'n/a \\u2192 \\u2603'" in out  # escaped, not a crash


def test_python_m_scrapewatch_is_the_command(tmp_path: Path) -> None:
    done = _command(["--version"], tmp_path)
    assert done.returncode == 0
    assert done.stdout.decode().startswith("scrapewatch, version ")


def test_a_fault_exits_3_and_never_1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    books, rules, history = _files(tmp_path)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("a bug")

    monkeypatch.setattr("scrapewatch.checks.engine.check", broken)
    result = CliRunner().invoke(
        main, ["check", str(books), "--rules", str(rules), "--history", str(history)]
    )
    assert result.exit_code == 3  # 1 would read as "warn" to a pipeline
    assert "error: RuntimeError: a bug" in result.output


def test_the_bare_command_prints_help_and_exits_0() -> None:
    result = _run([])
    assert result.exit_code == 0
    assert "Usage: " in result.output
    assert "check" in result.output
    group = _run(["guard"])
    assert group.exit_code == 0
    assert "classify" in group.output
    assert _run(["no-such-command"]).exit_code == 3


def test_every_option_says_what_it_is() -> None:
    def walk(command: Any, path: tuple[str, ...]) -> list[str]:
        missing = [
            f"{' '.join(path)} {p.opts[0]}"
            for p in command.params
            if getattr(p, "help", "x") in (None, "") and p.param_type_name == "option"
        ]
        for name, sub in getattr(command, "commands", {}).items():
            missing += walk(sub, (*path, name))
        return missing

    assert walk(main, ("scrapewatch",)) == []


# --- the first runs ------------------------------------------------------------------------------


def test_the_first_runs_say_that_nothing_was_compared(tmp_path: Path) -> None:
    books, rules, history = _files(tmp_path)
    args = ["check", str(books), "--rules", str(rules), "--history", str(history)]
    first = _run(args)
    assert first.exit_code == 0
    lines = first.output.splitlines()
    assert lines[1] == "  All checks passed."
    assert lines[2] == (
        "  Not compared with earlier runs. No baseline yet: 0 of 3 passing runs. History "
        "comparisons start once there are enough."
    )
    _run(args)
    third = _run(args)
    assert "No baseline yet: 2 of 3 passing runs." in third.output
    fourth = _run(args)
    assert fourth.output.splitlines()[1:3] == [
        "  All checks passed.",
        "records 30 · usable 30 · duplicates 0 · schema invalid 0 · flagged values 0",
    ]


def test_the_findings_line_counts_what_the_verdict_counts(tmp_path: Path) -> None:
    books, rules, history = _files(tmp_path)
    args = ["check", str(books), "--rules", str(rules), "--history", str(history)]
    for _ in range(3):
        _run(args)
    _books(books, n=5)  # 83% of the rows are gone
    held = _run(args)
    assert held.exit_code == 2
    # One line for the record findings and the run's own: "hold 0" above a batch finding
    # that held the run was the old output.
    assert "findings: hold 1 · warn 1 · info 0" in held.output
    assert "  hold batch.row_count: Row count 5 is 83% below baseline 30." in held.output


def test_the_fixes_line_says_the_file_is_not_changed(tmp_path: Path) -> None:
    books, rules, history = _files(tmp_path)
    before = books.read_bytes()
    live = tmp_path / "live" / "books.jsonl"
    args = ["check", str(books), "--rules", str(rules), "--history", str(history)]
    out = _run([*args, "--promote-to", str(live)]).output
    assert "fixes: price 60 (cleaned for the check; the file is not changed)" in out
    assert live.read_bytes() == before  # published as written: "£10.99" stays text


def test_a_file_of_prices_that_are_not_prices_is_not_published(tmp_path: Path) -> None:
    books, rules, history = _files(tmp_path)
    live = tmp_path / "live" / "books.jsonl"
    args = ["check", str(books), "--rules", str(rules), "--history", str(history)]
    assert _run([*args, "--promote-to", str(live)]).exit_code == 0
    good = live.read_bytes()
    _books(books, price="N/A")
    held = _run([*args, "--promote-to", str(live)])
    assert held.exit_code == 2
    assert "live: held" in held.output
    assert live.read_bytes() == good


# --- rules from scrapewatch.yml, and init --------------------------------------------------------


def test_check_takes_the_rules_from_scrapewatch_yml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    books, _, history = _files(tmp_path)
    (tmp_path / "scrapewatch.yml").write_text("name: books\nrules: rules.yml\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_settings().rules is not None
    result = _run(["check", str(books), "--history", str(history)])
    assert result.exit_code == 0
    assert "scrapewatch · books · PASS" in result.output


def test_check_without_any_rules_says_how_to_give_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    books, _, _ = _files(tmp_path)
    (tmp_path / "rules.yml").unlink()
    monkeypatch.chdir(tmp_path)
    result = _run(["check", str(books)])
    assert result.exit_code == 3
    assert "no rules: pass --rules FILE" in result.output


def test_init_names_the_file_it_wrote(tmp_path: Path) -> None:
    target = tmp_path / "sub"
    out = _run(["init", "--dir", str(target)]).output
    assert f"next: scrapewatch rules validate {target / 'rules.yml'}" in out
    assert _run(["rules", "validate", str(target / "rules.yml")]).exit_code == 0


# --- saved responses -----------------------------------------------------------------------------

REFUSED = (
    "HTTP/1.1 403 Forbidden\r\nContent-Type: text/html\r\n\r\n"
    "<html><head><title>Catalogue</title></head><body><p>" + "A page of text. " * 60 + "</p></body>"
    "</html>"
)


def _label(output: str) -> str:
    return output.splitlines()[0]


def test_a_saved_response_with_a_byte_order_mark_keeps_its_status(tmp_path: Path) -> None:
    saved = tmp_path / "resp.txt"
    saved.write_bytes(b"\xef\xbb\xbf" + REFUSED.encode())
    out = _run(["guard", "classify", str(saved)]).output
    assert _label(out) == "label: block"
    assert out.splitlines()[-1] == "status: 403 (from the file)"


def test_the_last_block_of_headers_is_the_answer(tmp_path: Path) -> None:
    saved = tmp_path / "resp.txt"
    chain = (
        "HTTP/1.1 301 Moved Permanently\r\nLocation: https://shop.test/a\r\n\r\n"
        "HTTP/1.1 100 Continue\r\n\r\n" + REFUSED
    )
    saved.write_bytes(chain.encode())
    out = _run(["guard", "classify", str(saved)]).output
    assert _label(out) == "label: block"
    assert out.splitlines()[-1] == "status: 403 (from the file)"


def test_a_saved_body_says_that_its_status_was_assumed(tmp_path: Path) -> None:
    page = tmp_path / "page.html"
    page.write_text(REFUSED.split("\r\n\r\n", 1)[1], encoding="utf-8")
    out = _run(["guard", "classify", str(page)]).output
    assert _label(out) == "label: ok"
    assert out.splitlines()[-1] == (
        "status: 200 (assumed: the file holds no status line; pass --status)"
    )
    told = _run(["guard", "classify", str(page), "--status", "403"]).output
    assert _label(told) == "label: block"
    assert told.splitlines()[-1] == "status: 403 (from --status)"


# --- files in another encoding, or another shape -------------------------------------------------


def test_rules_and_config_files_that_are_not_utf8_are_errors_not_crashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "schema_version: 1\nname: café\n"
    for encoding in ("cp1252", "utf-16"):
        rules = tmp_path / f"rules-{encoding}.yml"
        rules.write_bytes(text.encode(encoding))
        with pytest.raises(RulesError, match="is not UTF-8 text"):
            load_data_rules(rules)
        assert "invalid:" in _run(["rules", "validate", str(rules)]).output
        books = _books(tmp_path / "books.jsonl")
        assert _run(["check", str(books), "--rules", str(rules)]).exit_code == 3
    guard_rules = tmp_path / "guard.yml"
    guard_rules.write_bytes('rules_version: "1"\nrules: []  # café\n'.encode("cp1252"))
    assert "is not UTF-8 text" in validate_rules_file(guard_rules)[0]
    schema = tmp_path / "schema.json"
    schema.write_bytes('{"title": "café"}'.encode("cp1252"))
    with_schema = tmp_path / "with-schema.yml"
    with_schema.write_text("schema_version: 1\nschema: schema.json\n", encoding="utf-8")
    with pytest.raises(RulesError, match=r"JSON Schema .* is not UTF-8 text"):
        load_data_rules(with_schema)
    (tmp_path / "scrapewatch.yml").write_bytes("name: café\n".encode("cp1252"))
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="is not UTF-8 text"):
        load_settings()


def test_one_json_object_over_several_lines_is_explained(tmp_path: Path) -> None:
    path = tmp_path / "data.json"
    path.write_text('{\n  "title": "A",\n  "price": 3\n}\n', encoding="utf-8")
    with pytest.raises(ReadError, match="one JSON object written over several lines"):
        list(read_records(path))
    lines = tmp_path / "lines.jsonl"
    lines.write_text('{"a": 1}\n{"a": \n', encoding="utf-8")
    with pytest.raises(ReadError, match=r"lines\.jsonl:2: not valid JSON"):
        list(read_records(lines))


# --- keep_values: 0 ------------------------------------------------------------------------------


def _people(path: Path, city: str = "Lisbon", n: int = 40) -> Path:
    rows = [
        {"name": f"Person Number{i}", "city": city if i % 2 else "Porto", "note": "caf\u00c3\u00a9"}
        for i in range(n)
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_keep_values_0_keeps_no_text_value_of_a_record(tmp_path: Path) -> None:
    rules = tmp_path / "rules.yml"
    rules.write_text(
        "schema_version: 1\nname: people\nkeep_values: 0\n"
        "fields:\n  name: {type: string, required: true, max_length: 5}\n"
        "  city: {type: string}\n  note: {type: string}\n"
        # Every name breaks max_length, so that a finding has a value to show or to hide;
        # the hold for that is switched off, because the runs must become a baseline.
        "verdict: {rule_break_hold_pct: null}\n",
        encoding="utf-8",
    )
    people = _people(tmp_path / "people.jsonl")
    history = tmp_path / "history"
    args = ["check", str(people), "--rules", str(rules), "--history", str(history)]
    report = ["--report", str(tmp_path / "out" / "report.html")]
    for _ in range(4):
        _run([*args, *report])
    _people(people, city="Madrid")  # a city no earlier run had
    last = _run([*args, *report])
    # The comparison with earlier runs still works, on hashes, and names no value.
    assert "50.0% of city values were never seen before." in last.output
    assert "look like text read in the wrong encoding." in last.output
    kept = b"".join(
        p.read_bytes() for d in (history, tmp_path / "out") for p in d.rglob("*") if p.is_file()
    )
    for value in (b"Person Number", b"Lisbon", b"Porto", b"Madrid", "caf\u00c3".encode()):
        assert value not in kept, value
    assert b"Person Number" not in last.output.encode()
    assert b"sha256:" in kept  # what stands in place of the most common values


def test_values_are_kept_and_named_by_default(tmp_path: Path) -> None:
    rules = tmp_path / "rules.yml"
    rules.write_text("schema_version: 1\nname: people\n", encoding="utf-8")
    people = _people(tmp_path / "people.jsonl")
    history = tmp_path / "history"
    args = ["check", str(people), "--rules", str(rules), "--history", str(history)]
    for _ in range(4):
        _run(args)
    _people(people, city="Madrid")
    assert "50.0% of city values were never seen before (e.g. 'Madrid')." in _run(args).output


def test_a_baseline_of_plain_and_hashed_runs_compares_both(tmp_path: Path) -> None:
    rules = tmp_path / "rules.yml"
    people = _people(tmp_path / "people.jsonl")
    history = tmp_path / "history"
    args = ["check", str(people), "--rules", str(rules), "--history", str(history)]
    rules.write_text("schema_version: 1\nname: people\n", encoding="utf-8")
    for _ in range(3):
        _run(args)
    rules.write_text("schema_version: 1\nname: people\nkeep_values: 0\n", encoding="utf-8")
    for _ in range(3):  # the baseline now holds values from before and hashes from after
        assert "never seen before" not in _run(args).output


def test_a_time_zone_this_python_does_not_know_is_an_error_in_the_rules(tmp_path: Path) -> None:
    rules = tmp_path / "rules.yml"
    text = (
        "schema_version: 1\nname: d\nfields:\n"
        "  seen: {type: datetime, clean: [date], clean_options: {assume_tz: ZONE}}\n"
    )
    for good in ("UTC", "utc", "Europe/Berlin"):
        rules.write_text(text.replace("ZONE", good), encoding="utf-8")
        assert load_data_rules(rules).fields["seen"].clean_options["assume_tz"] == good
    # What Windows without the tzdata package says for every name; before, each date was
    # flagged one by one and nothing said why.
    rules.write_text(text.replace("ZONE", "Europe/Nowhere"), encoding="utf-8")
    with pytest.raises(RulesError, match="assume_tz 'Europe/Nowhere' is not a time zone"):
        load_data_rules(rules)
    assert "pip install tzdata" in _run(["rules", "validate", str(rules)]).output


# --- Windows, on paper ---------------------------------------------------------------------------


def test_a_live_file_that_is_in_use_for_a_moment_is_replaced_on_the_next_try(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scrapewatch import gate as gate_module
    from scrapewatch.models import Verdict

    real, calls = os.replace, {"n": 0}

    def in_use_twice(src: Any, dst: Any) -> None:
        if Path(dst).name == "books.jsonl":
            calls["n"] += 1
            if calls["n"] <= 2:
                raise PermissionError(13, "The process cannot access the file", str(dst))
        real(src, dst)

    monkeypatch.setattr(gate_module, "_REPLACE_TRIES", 5)  # what Windows gets
    monkeypatch.setattr(gate_module, "_REPLACE_WAIT", 0.0)
    monkeypatch.setattr(os, "replace", in_use_twice)
    live = tmp_path / "live" / "books.jsonl"
    gate = gate_module.PublishGate(live)
    with gate.stage("run1") as staging:
        staging.write_text("a\n", encoding="utf-8")
    assert gate.promote("run1", Verdict())
    assert live.read_text(encoding="utf-8") == "a\n"
    assert calls["n"] == 3


def test_a_live_file_that_stays_in_use_keeps_the_old_file_and_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scrapewatch import gate as gate_module
    from scrapewatch.models import Verdict

    live = tmp_path / "live" / "books.jsonl"
    gate = gate_module.PublishGate(live)
    with gate.stage("run1") as staging:
        staging.write_text("old\n", encoding="utf-8")
    assert gate.promote("run1", Verdict())
    real = os.replace

    def in_use(src: Any, dst: Any) -> None:
        if Path(dst) == live:
            raise PermissionError(13, "The process cannot access the file", str(dst))
        real(src, dst)

    monkeypatch.setattr(gate_module, "_REPLACE_WAIT", 0.0)
    monkeypatch.setattr(os, "replace", in_use)
    with gate.stage("run2") as staging:
        staging.write_text("new\n", encoding="utf-8")
    with pytest.raises(PermissionError):
        gate.promote("run2", Verdict())
    assert live.read_text(encoding="utf-8") == "old\n"
    monkeypatch.setattr(os, "replace", real)
    later = gate_module.PublishGate(live)  # the next run: the interrupted promotion is finished
    with later.stage("run3") as staging:
        staging.write_text("newest\n", encoding="utf-8")
    assert later.recovered
    assert later.promote("run3", Verdict())
    assert live.read_text(encoding="utf-8") == "newest\n"


@pytest.mark.parametrize("run_id", ["../x", "a/b", "a\\b", "..", "", "c:run"])
def test_a_run_id_never_names_a_path_out_of_the_state_directory(
    tmp_path: Path, run_id: str
) -> None:
    from scrapewatch.errors import GateError
    from scrapewatch.gate import PublishGate

    gate = PublishGate(tmp_path / "live" / "books.jsonl")
    with pytest.raises(GateError, match="cannot name a directory"):
        gate.staging_path(run_id)


def test_a_run_named_like_a_windows_device_gets_a_report_directory(tmp_path: Path) -> None:
    from scrapewatch.models import Run
    from scrapewatch.report import report_paths

    for name, folder in (
        ("con", "_con"),
        ("NUL", "_NUL"),
        ("com1.csv", "_com1.csv"),
        ("..", "_.."),
    ):
        html, _ = report_paths(tmp_path, Run(run_id="0" * 32, name=name))
        assert html.parent.name == folder
    html, _ = report_paths(tmp_path, Run(run_id="0" * 32, name="console"))
    assert html.parent.name == "console"


def test_history_show_is_json_on_a_console_that_is_not_utf8(tmp_path: Path) -> None:
    books, rules, history = _files(tmp_path)
    _books(books, price="n/a \u2192 \U0001f600")
    done = _command(
        ["check", str(books), "--rules", str(rules), "--history", str(history)], tmp_path
    )
    assert done.returncode == 2
    listed = _command(["history", "list", "--history", str(history)], tmp_path).stdout.decode()
    run_id = listed.splitlines()[1].split()[-1]
    shown = _command(
        ["history", "show", run_id, "--history", str(history)], tmp_path, PYTHONIOENCODING="cp1252"
    )
    assert shown.returncode == 0
    summary = json.loads(shown.stdout.decode("cp1252"))  # escaped as JSON escapes, not Python's
    values = [v for f in summary["evidence"]["findings"] for v in f["values"]]
    assert "n/a \u2192 \U0001f600" in values
