"""Prepare an offline candidate bundle. Does not connect to a DB or authorize release.

Copies only committed source, verified production-origin assets, and a complete
runtime into a NEW directory. Never edits a donor, worktree, service or database.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

CANDIDATE = '6980d99904fd7364a407370ebac9a524e7beb79e'
APPLICATION = '9b252a859822a670af1f0bc2bd32c22c8d87bbae'
PUBLIC_RING_SHA256 = 'fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def git(repo, *args):
    return subprocess.check_output(['git', *args], cwd=repo)


def committed_inputs(repo, inputs):
    for name, digest in inputs.items():
        need(hashlib.sha256(git(repo, 'show', CANDIDATE + ':' + name)).hexdigest() == digest,
             'Recorded frontend input differs from candidate: ' + name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--runtime-donor', type=Path, required=True)
    p.add_argument('--venv-donor', type=Path, required=True)
    p.add_argument('--public-ring', type=Path, required=True)
    p.add_argument('--output-parent', type=Path, default=Path('/tmp'))
    a = p.parse_args()
    need(a.output_parent.resolve() == Path('/tmp'), 'Only NEW /tmp preparation allowed')
    need(shutil.disk_usage(a.output_parent).free > 4 * 1024**3, 'Preserve disk reserve')
    need(git(a.repo, 'rev-parse', CANDIDATE).decode().strip() == CANDIDATE, 'Candidate missing')
    need(not git(a.repo, 'diff', '--name-only', APPLICATION, CANDIDATE, '--',
                 'backend', 'pos-web', 'backoffice'), 'Application identity changed')
    pos = json.loads((a.repo / 'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
    bo = json.loads((a.repo / 'artifacts/phase11-count-operator-20261222/build-result.json').read_text())
    pair = json.loads((a.repo / 'artifacts/phase11-operator-plan-20261222/build-pair-verification.json').read_text())
    committed_inputs(a.repo, {n: d for n, d in pos['input_sha256'].items() if n.startswith('pos-web/')})
    committed_inputs(a.repo, pair['pos_local_import_sha256'])
    committed_inputs(a.repo, bo['input_sha256'])
    need(pos['build_environment']['VITE_API_BASE_URL'] == '/api', 'Wrong API base')
    need(pos['build_environment']['VITE_BACKOFFICE_URL'] == 'https://backoffice.apexpos.cloud', 'Wrong BO origin')
    need(bo['environment']['VITE_API_BASE_URL'] == '/api', 'Wrong BO API base')
    need(sha(a.public_ring) == PUBLIC_RING_SHA256 == bo['public_input_sha256'] == pos['public_input']['sha256'],
         'Previously verified PUBLIC build input mismatch')
    root = Path(tempfile.mkdtemp(prefix='apexpos-release-bundle-20261223-', dir=a.output_parent))
    print('NEW unqualified preparation: ' + str(root), flush=True)
    root.chmod(0o755)
    source = root / 'source'
    source.mkdir()
    names = git(a.repo, 'ls-tree', '-r', '--name-only', CANDIDATE).decode().splitlines()
    selected = [n for n in names if n.startswith(('backend/app/', 'backend/migrations/', 'ops/phase11/'))
                or n == 'backend/alembic.ini' or n.startswith('backend/requirements')]
    archive_bytes = git(a.repo, 'archive', CANDIDATE, *selected)
    with tarfile.open(fileobj=io.BytesIO(archive_bytes)) as archive:
        for member in archive:
            need(member.isfile() or member.isdir(), 'No links/devices in committed source')
            need(not Path(member.name).is_absolute() and '..' not in Path(member.name).parts, 'Unsafe source path')
        archive.extractall(source)
    for app, manifest, donor in [
        ('pos-web', pos['artifact_sha256']['pos-web'], Path(pos['isolated_source']) / 'pos-web/dist'),
        ('backoffice', bo['artifact_sha256'], Path(bo['isolated_source']) / 'backoffice/dist'),
    ]:
        target = root / 'static' / app
        target.mkdir(parents=True)
        for name, digest in manifest.items():
            rel = Path(name)
            need(not rel.is_absolute() and '..' not in rel.parts, 'Unsafe static manifest path')
            need(sha(donor / rel) == digest, 'Retained artifact changed: ' + name)
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(donor / rel, target / rel)
        need({str(x.relative_to(donor)) for x in donor.rglob('*') if x.is_file()} == set(manifest),
             'Unexpected retained assets')
    shutil.copytree(a.runtime_donor, root / 'runtime', symlinks=False)
    shutil.copytree(a.venv_donor, root / 'venv', symlinks=False)
    # An absolute donor home in pyvenv.cfg otherwise silently keeps using /tmp donors.
    (root / 'venv/pyvenv.cfg').write_text(
        'home = ' + str(root / 'runtime/bin') + '\ninclude-system-site-packages = false\nversion = 3.11.18\n')
    rewritten = []
    for path in (root / 'venv/bin').iterdir():
        if path.is_file():
            raw = path.read_bytes()
            # Relocate both console shebangs and shell activation metadata.
            # Binary interpreters are copied verbatim and never patched.
            if len(raw) < 128 * 1024 and b'\x00' not in raw:
                changed = raw.replace(str(a.venv_donor).encode(), str(root / 'venv').encode())
                changed = changed.replace(str(a.runtime_donor).encode(), str(root / 'runtime').encode())
            else:
                changed = raw
            if changed != raw:
                path.write_bytes(changed)
                rewritten.append(path.name)
    (root / 'public-input').mkdir()
    shutil.copyfile(a.public_ring, root / 'public-input/entitlement-keyring.json')
    need(not any(x.is_symlink() for x in root.rglob('*')), 'Bundle must be independent of donor links')
    manifest = {str(x.relative_to(root)): sha(x) for x in root.rglob('*') if x.is_file()}
    (root / 'FILES.sha256').write_text(''.join(d + '  ' + n + '\n' for n, d in sorted(manifest.items())))
    state = {'bundle_root': str(root), 'candidate': CANDIDATE, 'application': APPLICATION,
             'manifest_sha256': sha(root / 'FILES.sha256'), 'file_count': len(manifest),
             'production_public_input_sha256': PUBLIC_RING_SHA256,
             'source': {n: manifest['source/' + n] for n in selected},
             'entrypoint_shebangs_relocated': rewritten,
             'production_origin_asset_inputs_match_candidate': True,
             'no_private_runtime_config_in_bundle': True,
             'database_accessed': False, 'services_changed': False,
             'migration_or_release_authorization': False}
    (root / 'PREPARATION.json').write_text(json.dumps(state, indent=2) + '\n')
    # Only data/code copies above: no secret mount, role/mode activation, migration,
    # systemd/nginx change or production contact is part of this preparation.
    print(json.dumps({k: v for k, v in state.items() if k != 'source'}), flush=True)


if __name__ == '__main__':
    main()
