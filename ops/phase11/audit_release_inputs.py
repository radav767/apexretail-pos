"""Offline source/evidence reconciliation; never migrates or authorizes deployment."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def revision_graph(repo, commit):
    names = subprocess.check_output(
        ['git', 'ls-tree', '-r', '--name-only', commit, '--', 'backend/migrations/versions'],
        cwd=repo, text=True).splitlines()
    graph = {}
    for name in names:
        if not name.endswith('.py'):
            continue
        raw = subprocess.check_output(['git', 'show', commit + ':' + name], cwd=repo)
        values = {}
        for node in ast.parse(raw).body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name) and target.id in {'revision', 'down_revision'}:
                        values[target.id] = ast.literal_eval(node.value)
        if values.get('revision'):
            revision = values['revision']
            if revision in graph:
                raise RuntimeError('Duplicate revision')
            graph[revision] = {'parent': values.get('down_revision'), 'file': name, 'sha256': digest(raw)}
    return graph


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--live-identity', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    commit = '6980d99904fd7364a407370ebac9a524e7beb79e'
    live = json.loads(args.live_identity.read_text())
    graph = revision_graph(args.repo, commit)
    unknown = sorted(set(live['schema_heads']) - set(graph))
    # Existing populated evidence is reusable only for identical executed files;
    # it is not promoted into qualification of a different installed start/head.
    prior = json.loads((args.repo / 'artifacts/phase11-capture-clean-aw-20261214/candidate-binding.json').read_text())
    result = json.loads((args.repo / 'artifacts/phase11-capture-clean-aw-20261214/result.json').read_text())
    reused = []
    revision = 'p11aw_split_capture_receipt'
    while revision != 'p11aq_supplier_match_source':
        row = graph[revision]
        if row['sha256'] != prior['sealed_backend'][row['file']]:
            raise RuntimeError('Previously qualified executed migration changed: ' + revision)
        reused.append(revision)
        revision = row['parent']
    historical_guard = json.loads((args.repo / 'artifacts/phase11-programme-release-20261204/source-binding.json').read_text())
    unchanged_guard = {}
    for name, field in [('release_guard', 'runner'), ('owner_worker', 'owner_worker'), ('snapshot', 'snapshot')]:
        raw = subprocess.check_output(['git', 'show', commit + ':ops/phase11/' + name + '.py'], cwd=args.repo)
        unchanged_guard[name] = digest(raw) == historical_guard[field + '_sha256']
    output = {
        'candidate': commit, 'target_schema': 'p11ay_checkout_abandonment',
        'candidate_revision_count': len(graph), 'installed_schema_heads': live['schema_heads'],
        'installed_revisions_missing_from_candidate': unknown,
        'candidate_graph_accepts_installed_start': not unknown,
        'previous_populated_AQ_to_AW_executed_migration_hashes_match': list(reversed(reused)),
        'reused_populated_evidence': {
            'reference': 'artifacts/phase11-capture-clean-aw-20261214/result.json',
            'preserved_old_populated_tables': result['old_populated_tables_preserved'],
            'preserved_old_functions': result['old_functions_preserved'],
            'owners_preserved': result['all_old_owners_preserved'],
            'not_installed_start_to_candidate_qualification': True,
        },
        'strict_peer_runner_sources_unchanged_since_interrupted_populated_AT_rehearsal': unchanged_guard,
        'protected_runner_head': 'p11at_print_bridge_grants',
        'restricted_transition_not_executed': True,
        'new_populated_upgrade_or_forward_recovery_executed': False,
        'database_accessed': False, 'production_changed': False,
        'release_qualified': False,
        'stop_reasons': [
            'Installed shop-location branch is absent from candidate graph; no stamp/reparent/downgrade allowed.',
            'Protected AT-to-AY runtime/recovery integration crosses the unresolved restricted boundary.',
        ],
    }
    args.output.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({k: output[k] for k in ['candidate_graph_accepts_installed_start',
          'installed_revisions_missing_from_candidate', 'release_qualified', 'stop_reasons']}))
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
