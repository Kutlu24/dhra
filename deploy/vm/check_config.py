#!/usr/bin/env python3
"""Check the narrow, fail-closed VM settings without printing their values."""

from __future__ import annotations

import argparse
import json
import stat
from pathlib import Path
from urllib.parse import urlsplit


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {number}: expected KEY=value")
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in values:
            raise ValueError(f"line {number}: missing or duplicate setting name")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def check(values: dict[str, str], gate: str) -> list[str]:
    issues: list[str] = []
    if values.get("DHRA_SIGNUP") != "closed":
        issues.append("DHRA_SIGNUP must be closed")
    if values.get("DHRA_SIGNUP_USERNAME") != "0":
        issues.append("DHRA_SIGNUP_USERNAME must be 0")
    if len(values.get("DHRA_SESSION_SECRET", "")) < 32:
        issues.append("DHRA_SESSION_SECRET must contain at least 32 characters")
    domain = values.get("DHRA_DOMAIN", "").lower()
    if not domain or domain.endswith(".example.org"):
        issues.append("DHRA_DOMAIN must be the assigned host name")
    try:
        url = urlsplit(values.get("DHRA_PUBLIC_URL", ""))
        origin_ok = (url.scheme == "https" and url.hostname == domain and url.port is None
                     and url.username is None and url.password is None and url.path in ("", "/")
                     and not url.query and not url.fragment)
    except ValueError:
        origin_ok = False
    if not origin_ok:
        issues.append("DHRA_PUBLIC_URL must be the HTTPS origin for DHRA_DOMAIN")
    if values.get("INTERPRETER_EXTERNAL_FALLBACK", "false").lower() not in ("false", "0"):
        issues.append("INTERPRETER_EXTERNAL_FALLBACK must be false")
    if gate == "b":
        for key in ("DHRA_LIMIT_LLM_CONCURRENT", "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_DAY",
                    "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_DAY_TOTAL", "DHRA_LIMIT_LLM_TOKEN_ESTIMATE_PER_PROJECT_DAY"):
            raw = values.get(key, "")
            if not raw.isdigit() or int(raw) < 1:
                issues.append(f"{key} must be a positive integer")
        member_age = values.get("DHRA_MEMBER_SESSION_MAX_AGE", "")
        if not member_age.isdigit() or not 0 < int(member_age) <= 86400:
            issues.append("DHRA_MEMBER_SESSION_MAX_AGE must be between 1 and 86400 seconds")
        connections_key = values.get("DHRA_CONNECTIONS_KEY", "")
        if len(connections_key) < 32 or connections_key == values.get("DHRA_SESSION_SECRET"):
            issues.append("DHRA_CONNECTIONS_KEY must be a separate key of at least 32 characters")
        if values.get("DHRA_BYOK_POLICY") != "disabled":
            issues.append("DHRA_BYOK_POLICY must be disabled until an institutional BYOK policy is approved")
        cert_paths = values.get("TLS_SETTING", "").split()
        if (len(cert_paths) != 2 or not all(path.startswith("/certs/") and ".." not in Path(path).parts
                                             for path in cert_paths)):
            issues.append("Gate B TLS requires two certificate paths under /certs")
        for key in ("DHRA_SWITCH_CLIENT_ID", "DHRA_SWITCH_CLIENT_SECRET"):
            if not values.get(key):
                issues.append(f"{key} must be configured")
        if values.get("DHRA_SWITCH_AFFILIATIONS", "").strip().lower() != "unibe.ch":
            issues.append("DHRA_SWITCH_AFFILIATIONS must be unibe.ch for this VM profile")
        for key in ("DHRA_GOOGLE_CLIENT_ID", "DHRA_APPLE_CLIENT_ID"):
            if values.get(key):
                issues.append(f"{key} must be unset for the internal profile")
        for key in ("DHRA_GLM_BASE_URL", "DHRA_GLM_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
            if values.get(key):
                issues.append(f"{key} must be unset for the internal profile")
        if values.get("TTS_ENABLED", "true").lower() not in ("false", "0"):
            issues.append("TTS_ENABLED must be false for the internal profile")
        for key in ("STT_PROVIDER", "TRANSLATE_PROVIDER"):
            if values.get(key) != "gpustack":
                issues.append(f"{key} must be gpustack")

        def institutional_url(raw: object) -> bool:
            if not isinstance(raw, str):
                return False
            try:
                parsed = urlsplit(raw)
                host = (parsed.hostname or "").lower()
                return (parsed.scheme == "https" and host.endswith(".unibe.ch")
                        and parsed.username is None and parsed.password is None
                        and parsed.port in (None, 443) and not parsed.query and not parsed.fragment)
            except ValueError:
                return False

        if not institutional_url(values.get("GPUSTACK_BASE_URL")):
            issues.append("GPUSTACK_BASE_URL must be an HTTPS unibe.ch endpoint")
        if not values.get("GPUSTACK_API_KEY"):
            issues.append("GPUSTACK_API_KEY must be configured")
        if values.get("DHRA_EMBED_BASE_URL") and not institutional_url(values["DHRA_EMBED_BASE_URL"]):
            issues.append("DHRA_EMBED_BASE_URL must be an HTTPS unibe.ch endpoint")
        if values.get("DHRA_COMPLIANCE_URL") and not institutional_url(values["DHRA_COMPLIANCE_URL"]):
            issues.append("DHRA_COMPLIANCE_URL must be an HTTPS unibe.ch endpoint")
        if values.get("DHRA_OCR_MODELS"):
            try:
                ocr_models = json.loads(values["DHRA_OCR_MODELS"])
                if (not isinstance(ocr_models, list) or any(
                        not isinstance(item, dict) or item.get("kind", "openai") != "openai"
                        or not institutional_url(item.get("base_url")) for item in ocr_models)):
                    issues.append("DHRA_OCR_MODELS must contain only HTTPS unibe.ch OpenAI endpoints")
            except json.JSONDecodeError:
                issues.append("DHRA_OCR_MODELS must be valid JSON")
        models = values.get("DHRA_LLM_MODELS", "")
        try:
            parsed_models = json.loads(models)
            if not isinstance(parsed_models, list) or not parsed_models:
                issues.append("DHRA_LLM_MODELS must be a nonempty JSON list")
            else:
                for item in parsed_models:
                    if not isinstance(item, dict) or not institutional_url(item.get("base_url")):
                        issues.append("every DHRA_LLM_MODELS entry must use an HTTPS unibe.ch endpoint")
                        break
                    key_name = item.get("api_key_env")
                    if (not item.get("id") or not item.get("model") or not isinstance(key_name, str)
                            or not key_name.startswith("DHRA_") or not values.get(key_name) or item.get("api_key")):
                        issues.append("every DHRA_LLM_MODELS entry needs an id, model and configured DHRA_ api_key_env")
                        break
        except json.JSONDecodeError:
            issues.append("DHRA_LLM_MODELS must be valid JSON")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("env_file", type=Path, help="the VM .env file; values are never printed")
    parser.add_argument("--gate", choices=("a", "b"), default="a")
    args = parser.parse_args()
    try:
        mode = args.env_file.stat().st_mode
        values = read_env(args.env_file)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"configuration unreadable: {type(exc).__name__}")
        return 2
    issues = check(values, args.gate)
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        issues.append(".env must not be accessible to group or others")
    for issue in issues:
        print(f"FAIL: {issue}")
    if issues:
        return 1
    print(f"Gate {args.gate.upper()} local configuration checks passed; external services were not tested")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
