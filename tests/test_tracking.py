from chartgen.tracking import git_commit


def test_commit_from_ref_file(tmp_path):
    (tmp_path / ".git" / "refs" / "heads").mkdir(parents=True)
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/dev\n")
    (tmp_path / ".git" / "refs" / "heads" / "dev").write_text("abc123\n")
    assert git_commit(tmp_path) == "abc123"


def test_commit_from_packed_refs(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/dev\n")
    (tmp_path / ".git" / "packed-refs").write_text(
        "# pack-refs\nfff111 refs/heads/main\ndef456 refs/heads/dev\n"
    )
    assert git_commit(tmp_path) == "def456"


def test_unknown_without_git(tmp_path):
    assert git_commit(tmp_path) == "unknown"
