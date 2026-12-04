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
              "DHRA_MEMBER_SESSION_MAX_AGE": "86400",
              "DHRA_LLM_MODELS": '[{"id":"synthetic","model":"synthetic","base_url":"https://gpustack.unibe.ch/v1","api_key_env":"DHRA_UNIBE_API_KEY"}]',
              "DHRA_UNIBE_API_KEY": "synthetic", "GPUSTACK_BASE_URL": "https://gpustack.unibe.ch/v1",
              "GPUSTACK_API_KEY": "synthetic", "STT_PROVIDER": "gpustack", "TRANSLATE_PROVIDER": "gpustack",
              "TTS_ENABLED": "false", "DHRA_CONNECTIONS_KEY": "y" * 32, "DHRA_BYOK_POLICY": "disabled",
              "DHRA_LIMIT_LLM_CONCURRENT": "2", "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_DAY": "500000",
              "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_DAY_TOTAL": "15000000",
              "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_PROJECT_DAY": "1000000"}
    assert checker["check"](values, "b") == []
    values["TLS_SETTING"] = "none"
    assert any("TLS" in issue for issue in checker["check"](values, "b"))


def test_gate_b_rejects_external_model_and_speech_routes():
    from runpy import run_path

    checker = run_path(str(ROOT / "deploy" / "vm" / "check_config.py"))
    values = {"DHRA_SIGNUP": "closed", "DHRA_SIGNUP_USERNAME": "0", "DHRA_SESSION_SECRET": "x" * 32,
              "DHRA_DOMAIN": "research.unibe.ch", "DHRA_PUBLIC_URL": "https://research.unibe.ch",
              "DHRA_SWITCH_AFFILIATIONS": "unibe.ch", "DHRA_SWITCH_CLIENT_ID": "synthetic",
              "DHRA_SWITCH_CLIENT_SECRET": "synthetic", "TLS_SETTING": "/certs/fullchain.pem /certs/privkey.pem",
              "DHRA_MEMBER_SESSION_MAX_AGE": "0",
              "DHRA_LLM_MODELS": '[{"id":"external","model":"test","base_url":"https://api.example.org/v1","api_key_env":"DHRA_UNIBE_API_KEY"}]',
              "DHRA_UNIBE_API_KEY": "synthetic", "GPUSTACK_BASE_URL": "https://gpustack.unibe.ch/v1",
              "GPUSTACK_API_KEY": "synthetic", "STT_PROVIDER": "auto", "TRANSLATE_PROVIDER": "gpustack",
              "TTS_ENABLED": "true", "GROQ_API_KEY": "synthetic", "DHRA_CONNECTIONS_KEY": "x" * 32,
              "DHRA_BYOK_POLICY": "allow",
              "DHRA_OCR_MODELS": '[{"id":"external","kind":"anthropic"}]',
              "DHRA_COMPLIANCE_URL": "https://api.example.org/v1"}
    issues = checker["check"](values, "b")
    assert any("DHRA_LLM_MODELS" in issue for issue in issues)
    assert any("STT_PROVIDER" in issue for issue in issues)
    assert any("TTS_ENABLED" in issue for issue in issues)
    assert any("GROQ_API_KEY" in issue for issue in issues)
    assert any("DHRA_OCR_MODELS" in issue for issue in issues)
    assert any("DHRA_COMPLIANCE_URL" in issue for issue in issues)
    assert any("DHRA_CONNECTIONS_KEY" in issue for issue in issues)
    assert any("DHRA_BYOK_POLICY" in issue for issue in issues)
    assert any("DHRA_MEMBER_SESSION_MAX_AGE" in issue for issue in issues)


def test_preflight_never_prints_secret_values(tmp_path):
    path = tmp_path / ".env"
    secret = "synthetic-secret-that-must-stay-hidden-123456"
    path.write_text(f"DHRA_SESSION_SECRET={secret}\nDHRA_SIGNUP=open\n")
    path.chmod(0o600)
    result = subprocess.run([sys.executable, str(ROOT / "deploy" / "vm" / "check_config.py"), str(path)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert secret not in result.stdout + result.stderr
