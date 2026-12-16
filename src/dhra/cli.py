"""Terminal interface -- everything the web UI can do, scriptable.

`dhra <command> ...` against a store directory (`--store`, or the
`DHRA_STORE_DIR` environment variable, default `./store`). Same
underlying modules as `dhra.web`/`dhra.mcp_server` -- three surfaces,
one set of invariants, per the researcher's own preference for how they
want to work (terminal, browser, or an MCP-connected agent).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dhra.aggregate import aggregate_by_source
from dhra.evidence import search as evidence_search
from dhra.delivery import DeliveryError, send_telegram
from dhra import event_watch
from dhra.literature_watch import (
    LiteratureWatchError,
    add_watch_query,
    check_for_updates,
    dismiss_candidate,
    list_candidates,
    list_watch_queries,
    remove_watch_query,
)
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.trace import trace_decisions, trace_summary

STATUS_MEANINGS = {
    Status.ATTESTED: "explicitly stated in a source in the corpus",
    Status.CORROBORATED: "attested in >=2 sources that passed an independence check",
    Status.INFERRED: "follows from E1/E2 by a stated chain",
    Status.CONTESTED: "sources in the corpus disagree",
    Status.SINGLE_WITNESS: "one source, reliability unestablished",
    Status.UNSUPPORTED: "not found; not evidence of non-occurrence",
    Status.NEGATIVE: "a source positively asserts non-occurrence",
    Status.OUT_OF_SCOPE: "this corpus cannot in principle address this claim",
}


def _repo(args: argparse.Namespace) -> DHRARepo:
    store = args.store or os.environ.get("DHRA_STORE_DIR") or "./store"
    return DHRARepo(store)


def _parse_locator(raw: str) -> Locator:
    parts = raw.split(",")
    if len(parts) != 4:
        raise SystemExit(f"malformed locator {raw!r} -- expected item_id,rep_id,start,end")
    item_id, rep_id, start, end = parts
    return Locator(item_id=item_id, rep_id=rep_id, start=int(start), end=int(end))


# --- search ------------------------------------------------------------------


def cmd_search(args: argparse.Namespace) -> None:
    repo = _repo(args)
    response = evidence_search(repo, args.query, variants=args.variant or None)
    if response.variant_expansion:
        print(f"(also searched variants: {', '.join(response.variant_expansion)})")
    if not response.evidence:
        print(response.absence_note)
        return
    for p in response.evidence:
        print(f'"{p.text}"')
        print(f"  {p.locator.item_id}/{p.locator.rep_id}[{p.locator.start}:{p.locator.end}]  ({p.rationale})")
        print()


# --- ingest --------------------------------------------------------------


def _ingest_file(repo: DHRARepo, path: Path, kwargs: dict) -> tuple[str, str]:
    data = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return repo.ingest_pdf(data, **kwargs)
    if suffix in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        return repo.ingest_image(data, **kwargs)
    if suffix in (".xml", ".tei"):
        return repo.ingest_tei(data, **kwargs)
    return repo.ingest_text(data.decode("utf-8", errors="replace"), **kwargs)


def cmd_ingest(args: argparse.Namespace) -> None:
    repo = _repo(args)
    kwargs = dict(
        source_id=args.source_id,
        access_basis=args.access_basis,
        licence_id=args.licence_id,
        original_reference=args.original_reference,
    )
    if args.text is not None:
        item_id, rep_id = repo.ingest_text(args.text, **kwargs)
    else:
        item_id, rep_id = _ingest_file(repo, Path(args.file), kwargs)
    print(f"item {item_id}")
    print(f"representation {rep_id}")


FOLDER_SUFFIXES = (".txt", ".md", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".xml", ".tei")


def cmd_ingest_dir(args: argparse.Namespace) -> None:
    """Add every readable file of a local folder, once. Which files were already added is kept in
    the store (`folder_imports.json`: content hash and path), so running it again adds only what is new
    or changed. Hidden files and links are left alone; nothing is deleted from the folder or the store."""
    import hashlib
    import json

    repo = _repo(args)
    folder = Path(args.folder).expanduser()
    if not folder.is_dir():
        raise SystemExit(f"not a folder: {folder}")
    record = repo.root / "folder_imports.json"
    known: dict[str, dict] = json.loads(record.read_text("utf-8")) if record.exists() else {}
    by_path = {v["path"]: h for h, v in known.items()}
    counts = {"added": 0, "changed": 0, "unchanged": 0, "skipped": 0, "failed": 0}
    walker = folder.rglob("*") if not args.no_recurse else folder.glob("*")
    for path in sorted(walker):
        rel = path.relative_to(folder)
        if any(part.startswith(".") for part in rel.parts) or path.is_symlink() or not path.is_file():
            continue
        shown = f"{folder.name}/{rel.as_posix()}"
        if path.suffix.lower() not in FOLDER_SUFFIXES:
            counts["skipped"] += 1
            print(f"skipped (type not read): {shown}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in known:
            counts["unchanged"] += 1
            continue
        change = "changed" if shown in by_path else "added"
        if args.dry_run:
            counts[change] += 1
            print(f"would add ({change}): {shown}")
            continue
        try:
            item_id, _rep = _ingest_file(repo, path, dict(
                source_id=f"{args.source_prefix}{shown}", access_basis=args.access_basis,
                licence_id=args.licence_id, original_reference=shown))
        except Exception as exc:  # noqa: BLE001 - one unreadable file must not stop the rest
            counts["failed"] += 1
            print(f"failed: {shown}: {exc}")
            continue
        known[digest] = {"path": shown, "item": item_id}
        counts[change] += 1
        print(f"{change}: {shown} -> item {item_id}")
        record.write_text(json.dumps(known, indent=1, sort_keys=True), encoding="utf-8")
    print(", ".join(f"{n} {k}" for k, n in counts.items()))


# --- claims --------------------------------------------------------------


def cmd_claims_list(args: argparse.Namespace) -> None:
    repo = _repo(args)
    projection = repo.projection()
    for c in sorted(projection.claims.values(), key=lambda c: c.claim_id):
        print(f"{c.status.value}  {c.claim_id}  {c.claim_text}")


def cmd_claims_show(args: argparse.Namespace) -> None:
    repo = _repo(args)
    assessment = repo.get_claim_assessment(args.claim_id)
    if assessment is None:
        raise SystemExit(f"no such claim: {args.claim_id}")
    print(f"{assessment.status.value} -- {STATUS_MEANINGS[assessment.status]}")
    print(assessment.claim_text)
    print()
    print(assessment.note)
    repo = _repo(args)
    if args.claim_id in repo.claims_needing_reassessment():
        print("REASSESS: this E2 has no standing independence judgement behind it.")
    for j in repo.claim_judgements(args.claim_id):
        print(f"judgement {j['judgement_id'][:8]} by {j['actor']}: {j['grounds']}")
    for label, locs in (("supporting", assessment.supporting), ("contradicting", assessment.contradicting), ("negating", assessment.negating)):
        if locs:
            print(f"\n{label}:")
            for loc in locs:
                print(f"  {loc.item_id}/{loc.rep_id}[{loc.start}:{loc.end}]")


def cmd_claims_assess(args: argparse.Namespace) -> None:
    repo = _repo(args)
    supporting = [_parse_locator(s) for s in (args.supporting or [])]
    contradicting = [_parse_locator(s) for s in (args.contradicting or [])]
    negating = [_parse_locator(s) for s in (args.negating or [])]

    try:
        if args.independence and supporting:
            assessment, clusters, _verdicts = repo.assess_claim_with_independence(
                claim_id=args.claim_id, claim_text=args.text, supporting=supporting,
                contradicting=contradicting, negating=negating, actor=args.actor, removal_reason=args.removal_reason
            )
            if clusters:
                print(f"{len(clusters)} descent cluster(s) found, each counted once (confirm with `claims representative`):")
                for c in clusters:
                    print(f"  representative {c.representative}, {len(c.members)} members")
        else:
            assessment = repo.assess_claim(
                claim_id=args.claim_id,
                claim_text=args.text,
                supporting=supporting,
                contradicting=contradicting,
                negating=negating,
                actor=args.actor,
                removal_reason=args.removal_reason,
            )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{assessment.status.value} -- {STATUS_MEANINGS[assessment.status]}")
    print(assessment.note)


def cmd_claims_independent(args: argparse.Namespace) -> None:
    repo = _repo(args)
    current = repo.get_claim_assessment(args.claim_id)
    if current is None:
        raise SystemExit(f"no such claim: {args.claim_id}")
    try:
        supporting = repo.independence_inputs(args.claim_id)
        if not set(args.item) <= {l.item_id for l in supporting}:
            raise ValueError("--item must name sources supporting this claim")
        repo.check_judgement_can_count(args.claim_id)
        repo.assert_independence(item_ids=args.item, grounds=args.grounds, actor=args.actor)
        assessment, _, _ = repo.assess_claim_with_independence(
            claim_id=args.claim_id, claim_text=current.claim_text, supporting=supporting,
            contradicting=list(current.contradicting), negating=list(current.negating), actor=args.actor)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{assessment.status.value} -- {STATUS_MEANINGS[assessment.status]}")
    print(assessment.note)


def cmd_claims_withdraw(args: argparse.Namespace) -> None:
    try:
        affected = _repo(args).withdraw_independence(judgement_id=args.judgement_id, reason=args.reason, actor=args.actor)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"withdrawn; reassessed: {', '.join(affected) or 'no claim'}")


def cmd_claims_representative(args: argparse.Namespace) -> None:
    try:
        assessment = _repo(args).confirm_descent_cluster(claim_id=args.claim_id, representative=args.item_id, actor=args.actor)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{assessment.status.value} -- {STATUS_MEANINGS[assessment.status]}")
    print(assessment.note)


# --- aggregate / exclusions / trace ---------------------------------------


def cmd_aggregate(args: argparse.Namespace) -> None:
    repo = _repo(args)
    expected = set(args.expected_language) if args.expected_language else None
    result = aggregate_by_source(repo, expected_languages=expected)
    print(f"Bias report -- {result.bias_report.total_items} items in the active corpus.")
    if result.bias_report.warnings:
        for w in result.bias_report.warnings:
            print(f"  ! {w}")
    else:
        print("  (no warnings)")
    print()
    print("By source:")
    for b in result.buckets:
        print(f"  {b.label}: {len(b.item_ids)} item(s)")


def cmd_exclusions_list(args: argparse.Namespace) -> None:
    repo = _repo(args)
    projection = repo.projection()
    if not projection.active_exclusions:
        print("(no active exclusions)")
        return
    by_reason: dict[str, list[str]] = {}
    for item_id, excl in projection.active_exclusions.items():
        by_reason.setdefault(excl.reason.value, []).append(item_id)
    for reason, item_ids in by_reason.items():
        print(f"{reason} ({len(item_ids)}):")
        for iid in item_ids:
            print(f"  {iid}")


def cmd_exclusions_restore(args: argparse.Namespace) -> None:
    repo = _repo(args)
    repo.restore_item(item_id=args.item_id, actor=args.actor)
    print(f"restored {args.item_id}")


def cmd_trace(args: argparse.Namespace) -> None:
    repo = _repo(args)
    summary = trace_summary(repo.events, args.task)
    print(f"{summary.event_count} event(s)" + (f" for task {args.task}" if args.task else ""))
    for t, c in summary.counts_by_type:
        print(f"  {t}: {c}")
    if args.task:
        print("\nDecisions:")
        for d in trace_decisions(repo.events, args.task):
            print(f"  seq={d['seq']} {d['type']}")


def cmd_watch_add(args: argparse.Namespace) -> None:
    repo = _repo(args)
    watch_id = add_watch_query(repo, query_text=args.query, actor=args.actor)
    print(f"added watch {watch_id}: {args.query!r}")


def cmd_watch_list(args: argparse.Namespace) -> None:
    repo = _repo(args)
    for q in list_watch_queries(repo):
        print(f"{q.watch_id}  {q.query_text!r}  (added by {q.actor})")


def cmd_watch_check(args: argparse.Namespace) -> None:
    repo = _repo(args)
    try:
        new_candidates = check_for_updates(repo)
    except LiteratureWatchError as exc:
        raise SystemExit(f"literature watch check failed: {exc}")
    if not new_candidates:
        print("no new matches")
        return
    for c in new_candidates:
        authors = ", ".join(c.authors) if c.authors else "(no listed authors)"
        print(f"{c.work_id}  {c.title}")
        print(f"  {authors}" + (f" -- {c.publication_date}" if c.publication_date else ""))
        if c.link:
            print(f"  {c.link}")


def cmd_watch_candidates(args: argparse.Namespace) -> None:
    repo = _repo(args)
    candidates = list_candidates(repo)
    if not candidates:
        print("(no new candidates -- run 'dhra watch check' first)")
        return
    for c in candidates:
        authors = ", ".join(c.authors) if c.authors else "(no listed authors)"
        print(f"{c.work_id}  {c.title}")
        print(f"  {authors}" + (f" -- {c.publication_date}" if c.publication_date else ""))


def cmd_watch_remove(args: argparse.Namespace) -> None:
    repo = _repo(args)
    remove_watch_query(repo, args.watch_id, actor=args.actor)
    print(f"removed watch {args.watch_id}")


def cmd_watch_dismiss(args: argparse.Namespace) -> None:
    repo = _repo(args)
    dismiss_candidate(repo, args.work_id, actor=args.actor)
    print(f"dismissed {args.work_id}")


def cmd_events_add(args: argparse.Namespace) -> None:
    repo = _repo(args)
    print(f"added keyword {event_watch.add_keyword(repo, text=args.keyword, actor=args.actor)}: {args.keyword!r}")


def cmd_events_list(args: argparse.Namespace) -> None:
    repo = _repo(args)
    print("keywords:")
    for k in event_watch.list_keywords(repo):
        print(f"  {k.keyword_id}  {k.text!r}")
    print("feeds:")
    for f in event_watch.list_feeds(repo):
        print(f"  {f.label}  {f.url}" + ("  (default)" if f.default else ""))


def cmd_events_remove(args: argparse.Namespace) -> None:
    event_watch.remove_keyword(_repo(args), args.keyword_id, actor=args.actor)
    print(f"removed keyword {args.keyword_id}")


def cmd_events_feed_add(args: argparse.Namespace) -> None:
    try:
        event_watch.add_feed(_repo(args), url=args.url, label=args.label, actor=args.actor)
    except event_watch.EventWatchError as exc:
        raise SystemExit(str(exc))
    print(f"added feed {args.label}")


def cmd_events_feed_remove(args: argparse.Namespace) -> None:
    event_watch.remove_feed(_repo(args), args.url, actor=args.actor)
    print(f"removed feed {args.url}")


def cmd_events_check(args: argparse.Namespace) -> None:
    repo = _repo(args)
    try:
        new, errors = event_watch.check_events(repo)
    except event_watch.EventWatchError as exc:
        raise SystemExit(f"event check failed: {exc}")
    for err in errors:
        print(f"warning: {err}", file=sys.stderr)
    print(f"{len(new)} new event(s)")
    for c in new:
        print(f"{c.event_id}  {c.title}  [deadline {c.deadline or '?'}; event {c.event_date or '?'}]")


def cmd_events_report(args: argparse.Namespace) -> None:
    repo = _repo(args)
    if args.check:
        try:
            _, errors = event_watch.check_events(repo)
        except event_watch.EventWatchError as exc:
            raise SystemExit(f"event check failed: {exc}")
        for err in errors:
            print(f"warning: {err}", file=sys.stderr)
    report = event_watch.build_report(
        repo, horizon_days=args.days, since_last=not args.all, mark_generated=not args.dry_run, actor=args.actor
    )
    if args.telegram:
        try:
            send_telegram(report)
        except DeliveryError as exc:
            raise SystemExit(str(exc))
        print("report sent to Telegram")
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"report written to {args.out}")
    elif not args.telegram:
        print(report)


def cmd_events_dismiss(args: argparse.Namespace) -> None:
    event_watch.dismiss_event(_repo(args), args.event_id, actor=args.actor)
    print(f"dismissed {args.event_id}")


def cmd_user_add(args: argparse.Namespace) -> None:
    """Create an account without the public sign-up form (use with
    DHRA_SIGNUP=closed). The password is prompted, never passed as an
    argument (it would land in shell history and `ps`)."""
    import getpass

    from dhra.accounts import AccountsError, AccountStore

    accounts_dir = args.accounts_dir or os.environ.get("DHRA_ACCOUNTS_DIR")
    if not accounts_dir:
        raise SystemExit("set --accounts-dir or DHRA_ACCOUNTS_DIR")
    password = getpass.getpass("Password (min 8 characters): ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("passwords do not match")
    try:
        account = AccountStore(accounts_dir).create_account(args.username, password)
    except AccountsError as exc:
        raise SystemExit(str(exc))
    print(f"created account {account.username!r} ({account.user_id})")


def _operator_account(args: argparse.Namespace):
    from dhra.accounts import AccountStore

    accounts_dir = args.accounts_dir or os.environ.get("DHRA_ACCOUNTS_DIR")
    if not accounts_dir:
        raise SystemExit("set --accounts-dir or DHRA_ACCOUNTS_DIR")
    store = AccountStore(accounts_dir)
    account = store.get_by_username(args.username)
    if account is None:
        raise SystemExit(f"no such account: {args.username}")
    return store, account


def cmd_user_sign_out(args: argparse.Namespace) -> None:
    store, account = _operator_account(args)
    store.revoke_sessions(account.user_id)
    print(f"signed out everywhere: {account.username}")


def cmd_user_unlink(args: argparse.Namespace) -> None:
    from dhra.accounts import AccountsError

    store, account = _operator_account(args)
    try:
        store.operator_unlink(account.user_id, args.provider)
    except AccountsError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"disconnected {args.provider} from {account.username}; all sessions ended")


def cmd_discover(args: argparse.Namespace) -> None:
    from dhra.discovery import enabled_providers, search
    from dhra.discovery.export import FORMATS

    providers = enabled_providers()
    if not providers:
        raise SystemExit("no provider is switched on: set DHRA_DISCOVERY_PROVIDERS (crossref,openalex,datacite)")
    try:
        result = search(_repo(args), args.query, providers=providers)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    for o in result.outcomes:
        print(f"{o.provider}: {o.count if o.ok else 'NOT ANSWERED (' + o.problem + ')'}", file=sys.stderr)
    if result.partial:
        print("results are incomplete", file=sys.stderr)
    if args.export:
        print(FORMATS[args.export][0](list(result.records)))
    else:
        for r in result.records:
            print(f"{r.year or '----'}  {r.title}  {r.doi or r.url}")


def cmd_benchmark(args: argparse.Namespace) -> int:
    import json

    from dhra import benchmark

    out = Path(args.out)
    if out.exists():
        print(f"{out} exists; results are not overwritten", file=sys.stderr)
        return 2
    try:
        result = benchmark.run(args.gold, meaning=args.meaning, rerank=args.rerank)
    except (benchmark.BenchmarkError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, data in result["results"].items():
        print(name, data["mean"])
    return 0


def cmd_models_check(args: argparse.Namespace) -> int:
    from dhra.llm import LLMClient, LLMError, load_profiles
    from dhra.rerank import RerankConfig, RerankError, Reranker
    from dhra.semantic import EmbedConfig, Embedder, SemanticError

    def report(name: str, call) -> bool:
        try:
            call()
        except (LLMError, SemanticError, RerankError) as exc:
            print(f"{name}: FAILED ({exc})")
            return False
        print(f"{name}: answers")
        return True

    results = [report(f"model {p.id} ({p.config.model})", lambda p=p: LLMClient(p.config).complete(
        [{"role": "user", "content": "Reply with the word: ready"}], max_tokens=200)) for p in load_profiles()]
    if (embed := EmbedConfig.from_env()) is not None:
        results.append(report(f"embedding {embed.model}", lambda: Embedder(embed).embed(["a made-up test sentence"])))
    if (rerank := RerankConfig.from_env()) is not None:
        results.append(report(f"reranker {rerank.model}", lambda: Reranker(rerank).scores("test", ["a made-up test sentence", "another"])))
    if not results:
        print("no model endpoint is configured")
    return 0 if all(results) else 1


def cmd_citations_check(args: argparse.Namespace) -> None:
    from dhra.discovery import enabled_providers
    from dhra.discovery.citation_explorer import check_new_citations

    if not any(p.id == "openalex" for p in enabled_providers()):
        raise SystemExit("the openalex provider is not switched on (DHRA_DISCOVERY_PROVIDERS)")
    found, problem = check_new_citations(_repo(args))
    print(f"{found} new citing publication(s); see `dhra watch candidates`")
    if problem:
        raise SystemExit(f"stopped early: {problem}")


def cmd_user_academic(args: argparse.Namespace) -> None:
    store, account = _operator_account(args)
    store.set_academic(account.user_id, not args.revoke)
    print(f"{account.username}: institutional models {'withdrawn' if args.revoke else 'allowed'}")


def cmd_user_tier(args: argparse.Namespace) -> None:
    """The tier of an account: academic (admitted to the institution's models, a larger share of the usage limits) or student."""
    store, account = _operator_account(args)
    store.set_academic(account.user_id, args.tier == "academic")
    print(f"{account.username}: tier {args.tier}")


def cmd_user_delete(args: argparse.Namespace) -> None:
    """Deletes an account and all its research data for good (a user's
    deletion request, handled by the operator)."""
    from dhra.accounts import AccountStore
    from dhra.projects import ProjectStore

    accounts_dir = args.accounts_dir or os.environ.get("DHRA_ACCOUNTS_DIR")
    if not accounts_dir:
        raise SystemExit("set --accounts-dir or DHRA_ACCOUNTS_DIR")
    store = AccountStore(accounts_dir)
    account = store.get_by_email(args.login) or store.get_by_username(args.login)
    if account is None:
        raise SystemExit(f"no such account: {args.login}")
    if not args.yes:
        raise SystemExit(f"this deletes {account.username!r} and all of its data for good; repeat with --yes")
    store.erase(account.user_id)
    ProjectStore(Path(accounts_dir)).forget_user(account.user_id)
    print(f"deleted {account.username!r} ({account.user_id}) and its personal workspace. "
          "Shared-project contributions may remain; earlier backups still contain data until expiry.")


def _refusing(action):
    try:
        return action()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


def cmd_review(args: argparse.Namespace) -> None:
    from dhra.needs_review import needs_review, resolve

    repo = _repo(args)
    if args.resolve:
        _refusing(lambda: resolve(repo, target_type=args.resolve[0], target_id=args.resolve[1], note=args.note or "", actor=args.actor))
    flags = needs_review(repo)
    for kind, group in flags.items():
        for key, reasons in group.items():
            print(f"{kind[:-1]} {key}: {'; '.join(reasons)}")
    if not any(flags.values()):
        print("nothing needs review")


def cmd_label(args: argparse.Namespace) -> None:
    from dhra import labels

    repo = _repo(args)
    if args.label_command == "set":
        _refusing(lambda: labels.set_label(repo, target_id=args.target_id, label=args.label, justification=args.reason or "", actor=args.actor))
    elif args.label_command == "unlock":
        _refusing(lambda: labels.unlock(repo, item_id=args.target_id, justification=args.reason or "", actor=args.actor))
    elif args.label_command == "lock":
        labels.lock(repo, item_id=args.target_id, actor=args.actor)
    locked = labels.locked_items(repo)
    for item_id, label in sorted(labels.item_labels(repo).items()):
        print(f"{item_id}  {label}{'  (locked)' if item_id in locked else ''}")


def cmd_claims_infer(args: argparse.Namespace) -> None:
    result = _refusing(lambda: _repo(args).assess_inference(claim_id=args.claim_id, claim_text=args.text,
                                                            premise_claims=args.premise, actor=args.actor))
    print(f"{result.status.value}  {result.claim_id}: {result.note}")


def cmd_teach(args: argparse.Namespace) -> None:
    from dhra import claim_teaching

    repo = _repo(args)
    chosen = [claim_teaching.Statement(*[p.strip() for p in line.split("|", 2)]) for line in args.statement]
    _, slides = _refusing(lambda: claim_teaching.make(repo, title=args.title, statements=chosen, actor=args.actor))
    version = repo.corpus_version().manifest_hash
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists; nothing was overwritten")
    if out.suffix == ".pptx":
        out.write_bytes(claim_teaching.as_pptx(args.title, slides, version))
    else:
        out.write_text(claim_teaching.as_markdown(args.title, slides, version), encoding="utf-8")
    print(f"written: {out}")


def cmd_metrics(args: argparse.Namespace) -> None:
    from dhra import anti_metrics

    from dhra.proposals import rejection_report

    repo = _repo(args)
    print(json.dumps({**anti_metrics.compute(repo), "proposal_rejections": rejection_report(repo)}, indent=2))


def cmd_web(args: argparse.Namespace) -> None:
    import uvicorn

    from dhra.web.app import build_app
    from dhra.web.security import SecurityConfig

    repo = _repo(args)
    expected = set(args.expected_language) if args.expected_language else None
    demo_banner = os.environ.get("DHRA_DEMO_BANNER") or None
    accounts_dir_raw = args.accounts_dir or os.environ.get("DHRA_ACCOUNTS_DIR")
    accounts_dir = Path(accounts_dir_raw) if accounts_dir_raw else None
    session_secret = os.environ.get("DHRA_SESSION_SECRET") or None
    security = SecurityConfig.from_env()
    if args.host in ("127.0.0.1", "localhost", "::1"):
        security = security.local_only()
    app = build_app(repo, expected_languages=expected, demo_banner=demo_banner, accounts_dir=accounts_dir,
                    session_secret=session_secret, security=security)
    accounts_note = f", accounts: {accounts_dir}" if accounts_dir else ""
    print(f"DHRA web UI: http://{args.host}:{args.port}  (store: {repo.root}{accounts_note})")
    uvicorn.run(app, host=args.host, port=args.port, server_header=False)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dhra", description="Digital Humanities Research Assistant -- terminal interface.")
    parser.add_argument("--store", help="store directory (default: $DHRA_STORE_DIR or ./store)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("search", help="locator-bound, absence-qualified evidence search")
    p.add_argument("query")
    p.add_argument("--variant", action="append", help="repeatable: an orthographic variant to also search")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("ingest", help="add an item (manual upload)")
    p.add_argument("--source-id", required=True)
    p.add_argument("--access-basis", default="public_domain")
    p.add_argument("--licence-id")
    p.add_argument("--original-reference")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="paste text directly")
    group.add_argument("--file", help="path to a .pdf/.png/.jpg/.tif/.xml/.txt file")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("ingest-dir", help="add every readable file of a local folder, once (run again: only new or changed files)")
    p.add_argument("folder")
    p.add_argument("--source-prefix", default="folder:", help="source ids are this prefix + folder/relative path")
    p.add_argument("--access-basis", default="public_domain")
    p.add_argument("--licence-id")
    p.add_argument("--no-recurse", action="store_true", help="only the files directly in the folder")
    p.add_argument("--dry-run", action="store_true", help="say what would be added, add nothing")
    p.set_defaults(func=cmd_ingest_dir)

    p = sub.add_parser("claims", help="epistemic status")
    claims_sub = p.add_subparsers(dest="claims_command", required=True)

    cp = claims_sub.add_parser("infer", help="an E3 inference from stated premises")
    cp.add_argument("claim_id")
    cp.add_argument("--text", required=True)
    cp.add_argument("--premise", action="append", required=True, help="repeatable: a claim id")
    cp.add_argument("--actor", default="researcher")
    cp.set_defaults(func=cmd_claims_infer)

    rp = sub.add_parser("review", help="what a corpus change has put in question")
    rp.add_argument("--resolve", nargs=2, metavar=("claim|draft", "ID"))
    rp.add_argument("--note")
    rp.add_argument("--actor", default="researcher")
    rp.set_defaults(func=cmd_review)

    lp = sub.add_parser("label", help="classification of sources")
    lp.add_argument("label_command", choices=("list", "set", "unlock", "lock"))
    lp.add_argument("target_id", nargs="?", default="")
    lp.add_argument("label", nargs="?", default="")
    lp.add_argument("--reason")
    lp.add_argument("--actor", default="researcher")
    lp.set_defaults(func=cmd_label)

    tp = sub.add_parser("teach", help="slides or notes from assessed claims, status kept")
    tp.add_argument("--title", default="Seminar")
    tp.add_argument("--statement", action="append", required=True, help='repeatable: "claim_id | wording | what is left out"')
    tp.add_argument("--out", required=True, help=".pptx or .md")
    tp.add_argument("--actor", default="instructor")
    tp.set_defaults(func=cmd_teach)

    mp = sub.add_parser("metrics", help="measures that are recorded and not optimised")
    mp.set_defaults(func=cmd_metrics)

    cp = claims_sub.add_parser("list")
    cp.set_defaults(func=cmd_claims_list)

    cp = claims_sub.add_parser("show")
    cp.add_argument("claim_id")
    cp.set_defaults(func=cmd_claims_show)

    cp = claims_sub.add_parser("assess")
    cp.add_argument("claim_id")
    cp.add_argument("--text", required=True, dest="text")
    cp.add_argument("--actor", default="researcher")
    cp.add_argument("--supporting", action="append", metavar="item_id,rep_id,start,end")
    cp.add_argument("--contradicting", action="append", metavar="item_id,rep_id,start,end")
    cp.add_argument("--negating", action="append", metavar="item_id,rep_id,start,end")
    cp.add_argument("--independence", action="store_true", help="run the independence engine over --supporting first (required for E2)")
    cp.add_argument("--removal-reason", default="", help="required when counter-evidence recorded before is left out")
    cp.set_defaults(func=cmd_claims_assess)
    cp = claims_sub.add_parser("independent", help="record why sources are independent, then reassess")
    cp.add_argument("claim_id")
    cp.add_argument("--item", action="append", required=True, help="repeatable: item id (at least two)")
    cp.add_argument("--grounds", required=True)
    cp.add_argument("--actor", default="researcher")
    cp.set_defaults(func=cmd_claims_independent)
    cp = claims_sub.add_parser("withdraw-independence", help="take an independence judgement back and reassess")
    cp.add_argument("judgement_id", help="at least the first 8 characters, see `claims show`")
    cp.add_argument("--reason", required=True)
    cp.add_argument("--actor", default="researcher")
    cp.set_defaults(func=cmd_claims_withdraw)
    cp = claims_sub.add_parser("representative", help="choose which source stands for a descent cluster")
    cp.add_argument("claim_id")
    cp.add_argument("item_id")
    cp.add_argument("--actor", default="researcher")
    cp.set_defaults(func=cmd_claims_representative)

    p = sub.add_parser("aggregate", help="source aggregate + bias report")
    p.add_argument("--expected-language", action="append", help="repeatable: a language the bias report should expect")
    p.set_defaults(func=cmd_aggregate)

    p = sub.add_parser("exclusions", help="reversible exclusions")
    ex_sub = p.add_subparsers(dest="exclusions_command", required=True)
    ep = ex_sub.add_parser("list")
    ep.set_defaults(func=cmd_exclusions_list)
    ep = ex_sub.add_parser("restore")
    ep.add_argument("item_id")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_exclusions_restore)

    p = sub.add_parser("trace", help="decision trace")
    p.add_argument("--task")
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("watch", help="external literature watch (OpenAlex)")
    watch_sub = p.add_subparsers(dest="watch_command", required=True)

    wp = watch_sub.add_parser("add", help="add a saved query")
    wp.add_argument("query")
    wp.add_argument("--actor", default="researcher")
    wp.set_defaults(func=cmd_watch_add)

    wp = watch_sub.add_parser("list", help="list saved queries")
    wp.set_defaults(func=cmd_watch_list)

    wp = watch_sub.add_parser("remove", help="remove a saved query")
    wp.add_argument("watch_id")
    wp.add_argument("--actor", default="researcher")
    wp.set_defaults(func=cmd_watch_remove)

    wp = watch_sub.add_parser("check", help="run all saved queries against OpenAlex now")
    wp.set_defaults(func=cmd_watch_check)

    wp = watch_sub.add_parser("candidates", help="list new matches found by the last check(s)")
    wp.set_defaults(func=cmd_watch_candidates)

    wp = watch_sub.add_parser("dismiss", help="dismiss a candidate")
    wp.add_argument("work_id")
    wp.add_argument("--actor", default="researcher")
    wp.set_defaults(func=cmd_watch_dismiss)

    p = sub.add_parser("events", help="conference/workshop/CFP watch (RSS/Atom feeds, iCalendar) with periodic report")
    ev = p.add_subparsers(dest="events_command", required=True)

    ep = ev.add_parser("add", help="add a keyword (matched case-insensitively in title+summary)")
    ep.add_argument("keyword")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_events_add)

    ep = ev.add_parser("list", help="list keywords and feeds")
    ep.set_defaults(func=cmd_events_list)

    ep = ev.add_parser("remove", help="remove a keyword")
    ep.add_argument("keyword_id")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_events_remove)

    ep = ev.add_parser("feed-add", help="add an RSS/Atom feed or iCalendar file (public http(s) only)")
    ep.add_argument("url")
    ep.add_argument("label")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_events_feed_add)

    ep = ev.add_parser("feed-remove", help="remove a feed (including a default one)")
    ep.add_argument("url")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_events_feed_remove)

    ep = ev.add_parser("check", help="fetch all feeds now and list new matching events")
    ep.set_defaults(func=cmd_events_check)

    ep = ev.add_parser("report", help="markdown digest: upcoming deadlines + new since last report (cron-friendly)")
    ep.add_argument("--check", action="store_true", help="fetch feeds first")
    ep.add_argument("--out", help="write to this file instead of stdout")
    ep.add_argument("--telegram", action="store_true", help="send to DHRA_TELEGRAM_CHAT_ID with DHRA_TELEGRAM_BOT_TOKEN")
    ep.add_argument("--days", type=int, default=90, help="deadline horizon in days (default 90)")
    ep.add_argument("--all", action="store_true", help="not only new since last report")
    ep.add_argument("--dry-run", action="store_true", help="do not mark this report as the last one")
    ep.add_argument("--actor", default="report")
    ep.set_defaults(func=cmd_events_report)

    ep = ev.add_parser("dismiss", help="dismiss an event")
    ep.add_argument("event_id")
    ep.add_argument("--actor", default="researcher")
    ep.set_defaults(func=cmd_events_dismiss)

    p = sub.add_parser("user-add", help="create an account (for closed sign-up deployments)")
    p.add_argument("username")
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_user_add)

    p = sub.add_parser("discover", help="search open bibliographic catalogues (see DHRA_DISCOVERY_PROVIDERS)")
    p.add_argument("query")
    p.add_argument("--export", choices=["bib", "ris", "json", "csv"])
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("benchmark", help="measure retrieval on a labelled set; see docs/evaluation/BENCHMARK_PROTOCOL.md")
    p.add_argument("gold")
    p.add_argument("--out", required=True)
    p.add_argument("--meaning", action="store_true", help="also hybrid search with the configured embedding model")
    p.add_argument("--rerank", action="store_true")
    p.set_defaults(func=cmd_benchmark)

    p = sub.add_parser("models-check", help="ask each configured model endpoint whether it answers (sends a made-up test text only)")
    p.set_defaults(func=cmd_models_check)

    p = sub.add_parser("citations-check", help="look for new publications citing the included ones (for cron)")
    p.set_defaults(func=cmd_citations_check)

    p = sub.add_parser("user-academic", help="allow an academic account to use the institution's models")
    p.add_argument("username")
    p.add_argument("--revoke", action="store_true")
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_user_academic)

    p = sub.add_parser("user-tier", help="set the tier of an account: academic (institution's models, larger usage share) or student")
    p.add_argument("username")
    p.add_argument("tier", choices=("academic", "student"))
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_user_tier)

    p = sub.add_parser("user-sign-out", help="end every session of an account")
    p.add_argument("username")
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_user_sign_out)

    p = sub.add_parser("user-unlink", help="remove a sign-in connection (also one the holder can not remove)")
    p.add_argument("username")
    p.add_argument("provider")
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_user_unlink)

    p = sub.add_parser("user-delete", help="delete an account and personal workspace")
    p.add_argument("login", help="user name or e-mail address")
    p.add_argument("--accounts-dir", help="accounts directory (default: $DHRA_ACCOUNTS_DIR)")
    p.add_argument("--yes", action="store_true", help="really delete")
    p.set_defaults(func=cmd_user_delete)

    p = sub.add_parser("web", help="launch the web UI")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8420)
    p.add_argument("--expected-language", action="append")
    p.add_argument("--accounts-dir", help="enable accounts/private workspaces, one DHRARepo store per account (default: disabled, or $DHRA_ACCOUNTS_DIR)")
    p.set_defaults(func=cmd_web)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
