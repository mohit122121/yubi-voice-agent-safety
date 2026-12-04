from voiceaudit import cli


def test_demo_cli_exit_zero(tmp_path, capsys):
    assert cli.main(["demo", "--n", "300", "--workers", "2", "--db", str(tmp_path / "x.db")]) == 0
    assert "INVARIANT OK" in capsys.readouterr().out


def test_audit_file_cli(tmp_path, capsys):
    from voiceaudit.generator import generate_many, to_line
    f = tmp_path / "c.jsonl"
    f.write_text("\n".join(to_line(d) for d, _ in generate_many(50, 1)) + "\n")
    assert cli.main(["audit", str(f), "--db", str(tmp_path / "y.db")]) == 0
    assert "'new': 50" in capsys.readouterr().out
