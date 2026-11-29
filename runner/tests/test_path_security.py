import pytest

from app import config, security


def test_extension_allowlist():
    assert security.safe_extension("chair.glb") == ".glb"
    for bad in ("evil.exe", "script.sh", "noext", "a.zip"):
        with pytest.raises(security.SecurityError):
            security.safe_extension(bad)


def test_profile_allowlist():
    assert security.safe_profile("roblox_static_prop") == "roblox_static_prop"
    with pytest.raises(security.SecurityError):
        security.safe_profile("rm -rf /")


def test_path_traversal_rejected(tmp_path):
    root = tmp_path / "inbox"
    root.mkdir()
    for evil in ("../secret.txt", "..\\secret.txt", "/etc/passwd", "sub/../../escape"):
        with pytest.raises(security.SecurityError):
            security.resolve_within(root, evil)


def test_path_within_ok(tmp_path):
    root = tmp_path / "inbox"
    (root / "sub").mkdir(parents=True)
    p = security.resolve_within(root, "sub/model.glb")
    assert str(p).startswith(str(root.resolve()))


def test_symlink_escape_rejected(tmp_path):
    root = tmp_path / "inbox"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this host")
    with pytest.raises(security.SecurityError):
        security.resolve_within(root, "link/secret.txt")


def test_token_constant_time(monkeypatch):
    monkeypatch.setattr(config, "RUNNER_TOKEN", "super-secret")
    assert security.check_token("super-secret") is True
    assert security.check_token("wrong") is False
    assert security.check_token(None) is False
    monkeypatch.setattr(config, "RUNNER_TOKEN", "")
    assert security.check_token("anything") is False  # empty config denies all


def test_redact_scrubs_secrets():
    txt = "Authorization: Bearer sk-abc123 and api_key=DEADBEEF cookie=xyz"
    out = security.redact(txt)
    assert "sk-abc123" not in out
    assert "DEADBEEF" not in out
    assert "[REDACTED]" in out


def test_safe_slug():
    assert security.safe_slug("Wooden Chair!! v2") == "Wooden_Chair_v2"
    assert security.safe_slug("///") == "asset"
