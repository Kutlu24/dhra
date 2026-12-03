"""The VM admission preflight must reject open or placeholder settings."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def test_vm_example_starts_with_signup_closed():
    from runpy import run_path

    checker = run_path(str(ROOT / "deploy" / "vm" / "check_config.py"))
    values = checker["read_env"](ROOT / "deploy" / "vm" / ".env.example")
    assert values["DHRA_SIGNUP"] == "closed"
    assert values["DHRA_SIGNUP_USERNAME"] == "0"
    assert checker["check"](values, "a")  # placeholders cannot accidentally pass


def test_gate_b_config_fails_open_and_missing_switch():
    from runpy import run_path

    checker = run_path(str(ROOT / "deploy" / "vm" / "check_config.py"))
    values = {"DHRA_SIGNUP": "open", "DHRA_SIGNUP_USERNAME": "1", "DHRA_SESSION_SECRET": "x" * 32,
              "DHRA_DOMAIN": "research.unibe.ch", "DHRA_PUBLIC_URL": "https://research.unibe.ch",
              "DHRA_SWITCH_AFFILIATIONS": "anyone", "TLS_SETTING": "internal", "DHRA_LLM_MODELS": "[]"}
    issues = checker["check"](values, "b")
    assert any("DHRA_SIGNUP must" in issue for issue in issues)
    assert any("DHRA_SWITCH_AFFILIATIONS" in issue for issue in issues)
    assert any("DHRA_SWITCH_CLIENT_ID" in issue for issue in issues)
    assert any("TLS" in issue for issue in issues)


def test_gate_b_config_passes_narrow_synthetic_profile():
    from runpy import run_path

    checker = run_path(str(ROOT / "deploy" / "vm" / "check_config.py"))
    values = {"DHRA_SIGNUP": "closed", "DHRA_SIGNUP_USERNAME": "0", "DHRA_SESSION_SECRET": "x" * 32,
              "DHRA_DOMAIN": "research.unibe.ch", "DHRA_PUBLIC_URL": "https://research.unibe.ch",
              "DHRA_SWITCH_AFFILIATIONS": "unibe.ch", "DHRA_SWITCH_CLIENT_ID": "synthetic",
              "DHRA_SWITCH_CLIENT_SECRET": "synthetic", "TLS_SETTING": "/certs/fullchain.pem /certs/privkey.pem",
              "DHRA_LLM_MODELS": '[{"id":"synthetic"}]'}
    assert checker["check"](values, "b") == []


def test_preflight_never_prints_secret_values(tmp_path):
    path = tmp_path / ".env"
    secret = "synthetic-secret-that-must-stay-hidden-123456"
    path.write_text(f"DHRA_SESSION_SECRET={secret}\nDHRA_SIGNUP=open\n")
    path.chmod(0o600)
    result = subprocess.run([sys.executable, str(ROOT / "deploy" / "vm" / "check_config.py"), str(path)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert secret not in result.stdout + result.stderr
