#!/usr/bin/env python3
"""Cold backup of the dedicated development or production Compose project; never starts/stops services.
Archives are confidential, not encrypted. Use a trusted local Docker daemon and private storage.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
VOLUMES = ('postgres_data', 'rauthy_data', 'rauthy_config', 'attachment_data', 'runtime_secret', 'migrator_secret')
SECRETS = ('postgres_bootstrap_password', 'notes_runtime_password', 'notes_migrator_password', 'rauthy_db_password', 'rauthy_raft_secret', 'rauthy_api_secret', 'rauthy_encryption_key')
FILES = {v + '.tar' for v in VOLUMES} | {'secret-' + s for s in SECRETS}
IMAGES = ('postgres', 'rauthy')
PROD_VOLUMES = VOLUMES + ('nginx_state',)
PROD_SECRETS = SECRETS
PROD_IMAGES = IMAGES + ('nginx',)
PROD_FILES = {v + '.tar' for v in PROD_VOLUMES} | {'secret-' + s for s in PROD_SECRETS} | {'production.env'}



def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def regular(path):
    return path.is_file() and not path.is_symlink()


def archive_check(path):
    """Only ordinary files/directories; no links, devices, traversal or ambiguous names."""
    seen = set()
    with tarfile.open(path, 'r:') as archive:
        for member in archive:
            name = member.name
            parts = PurePosixPath(name).parts
            require(not name.startswith('/') and '\\' not in name and '..' not in parts,
                    'Unsafe archive path')
            require(not any(ord(c) < 32 or ord(c) == 127 for c in name), 'Unsafe archive name')
            key = str(PurePosixPath(name))
            require(key not in seen and (key != '.' or member.isdir()), 'Duplicate or invalid archive member')
            require(member.isdir() or member.isfile(), 'Unsupported archive member (link/device)')
            require(member.uid >= 0 and member.gid >= 0 and member.mode & 0o7000 == 0,
                    'Unsupported archive ownership or special mode')
            seen.add(key)
    require('.' in seen, 'Archive is missing volume root')


def verify(directory):
    require(directory.is_dir() and not directory.is_symlink(), 'Backup directory missing or unsafe')
    manifest = directory / 'manifest.json'
    require(regular(manifest) and manifest.stat().st_size <= 65536, 'Backup manifest missing or oversized')
    data = json.loads(manifest.read_text(encoding='utf-8'))
    require(isinstance(data, dict) and (data.get('format'), data.get('mode')) in {(1,'cold-compose'),(4,'cold-compose-production')}, 'Unsupported backup format')
    production = data['format'] == 4
    files = PROD_FILES if production else FILES
    images = PROD_IMAGES if production else IMAGES
    require(isinstance(data.get('project'), str) and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,62}', data['project']), 'Invalid source project')
    require(set(data.get('files', {})) == files, 'Incomplete backup inventory')
    require(set(p.name for p in directory.iterdir()) == files | {'manifest.json'}, 'Unexpected backup files')
    require(set(data.get('images', {})) == set(images), 'Missing image identities')
    for image in data['images'].values():
        require(isinstance(image, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', image), 'Invalid image ID')
    require(re.fullmatch(r'[0-9a-f]{40,64}', data.get('tree', '')), 'Invalid source tree')
    require(re.fullmatch(r'[0-9a-f]{64}', data.get('compose_sha256', '')), 'Invalid Compose hash')
    for name, entry in data['files'].items():
        file = directory / name
        require(regular(file) and file.stat().st_size == entry.get('bytes') and digest(file) == entry.get('sha256'), 'Backup file missing or checksum mismatch: ' + name)
        if name.endswith('.tar'):
            archive_check(file)
        elif name == 'production.env':
            # Apply the same narrow syntax and host validation as deployment preflight.
            import importlib.util
            spec = importlib.util.spec_from_file_location('production_preflight', ROOT/'scripts/production-preflight.py')
            module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
            module.parse_env(file)
        else:
            require(file.stat().st_size <= 65, 'Invalid secret file size')
            secret = file.read_bytes()
            pattern = rb'[A-Za-z0-9+/]{43}=\n' if name == 'secret-rauthy_encryption_key' else rb'[0-9a-f]{64}\n'
            require(re.fullmatch(pattern, secret), 'Invalid secret file format')
    return data


def run(args, *, stdin=None, stdout=None, capture=False):
    # No command output on failure: it can contain database details or secrets.
    result = subprocess.run(args, cwd=ROOT, stdin=stdin, stdout=subprocess.PIPE if capture else stdout or subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, check=False)
    if result.returncode:
        raise RuntimeError('Command failed: ' + ' '.join(args[:3]) + ' (inspect privately)')
    return result.stdout.decode().strip() if capture else None


class Compose:
    def __init__(self, name, production=False):
        require(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,62}', name), 'Invalid explicit Compose project name')
        self.name = name
        self.production = production
        require(production == name.startswith('notes-prod-'), 'Use --production with notes-prod-* projects only')
        self.volume_names = PROD_VOLUMES if production else VOLUMES
        self.secret_names = PROD_SECRETS if production else SECRETS
        self.image_names = PROD_IMAGES if production else IMAGES
        self.file_names = PROD_FILES if production else FILES
        self.compose_file = ROOT / ('compose.production.yaml' if production else 'compose.yaml')
        self.prefix = ['docker', 'compose', '--project-directory', str(ROOT)]
        if production:
            self.prefix += ['--env-file', str(ROOT / '.env.production')]
        self.prefix += ['-f', str(self.compose_file), '-p', name]

    def command(self, *args, **kwargs):
        if self.production:
            import importlib.util
            spec = importlib.util.spec_from_file_location('production_preflight', ROOT/'scripts/production-preflight.py')
            module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
            values = module.parse_env(ROOT/'.env.production')
            require(not any(k in os.environ and os.environ[k] != v for k,v in values.items()), 'Conflicting production environment overrides')
        return run(self.prefix + list(args), **kwargs)

    def docker(self, *args, **kwargs):
        return run(['docker', *args], **kwargs)

    def volume(self, name):
        return self.name + '_' + name

    def containers(self):
        return self.docker('ps', '-aq', '--filter', 'label=com.docker.compose.project=' + self.name, capture=True).splitlines()

    def volumes(self):
        return self.docker('volume', 'ls', '-q', '--filter', 'label=com.docker.compose.project=' + self.name, capture=True).splitlines()

    def all_volumes(self):
        return self.docker('volume', 'ls', '-q', capture=True).splitlines()

    def stopped(self):
        require(not self.docker('ps', '-q', '--filter', 'label=com.docker.compose.project=' + self.name, capture=True), 'Stop all project containers first')
        for name in self.volume_names:
            volume = self.volume(name)
            info = json.loads(self.docker('volume', 'inspect', volume, capture=True))[0]
            labels = info.get('Labels') or {}
            require(info['Driver'] == 'local' and not info.get('Options') and labels.get('com.docker.compose.project') == self.name and labels.get('com.docker.compose.volume') == name,
                    'Unexpected volume type or ownership: ' + name)
            require(not self.docker('ps', '-q', '--filter', 'volume=' + volume, capture=True), 'Volume still mounted by a running container')

    def image(self, service):
        ids = self.command('ps', '-a', '-q', service, capture=True).splitlines()
        require(len(ids) == 1, 'Expected exactly one container for ' + service)
        return self.docker('inspect', '--format', '{{.Image}}', ids[0], capture=True)

    def helper(self, volume, image, entrypoint, args, readonly=True, **kwargs):
        mount = 'type=volume,src=' + self.volume(volume) + ',dst=/snapshot' + (',readonly' if readonly else '')
        self.docker('run', '--rm', '--network', 'none', '--user', '0:0', '--mount', mount,
                    '--entrypoint', entrypoint, '-i', image, *args, **kwargs)

    def clean_database(self, image):
        result = self.helper_capture('postgres_data', image, 'pg_controldata', ['/snapshot'])
        require(re.search(r'^Database cluster state:\s+shut down\s*$', result, re.M), 'PostgreSQL was not cleanly shut down')

    def helper_capture(self, volume, image, entrypoint, args):
        mount = 'type=volume,src=' + self.volume(volume) + ',dst=/snapshot,readonly'
        return self.docker('run', '--rm', '--network', 'none', '--user', '0:0', '--env', 'LC_ALL=C', '--mount', mount,
                           '--entrypoint', entrypoint, image, *args, capture=True)


def source_tree():
    require(not run(['git', 'status', '--porcelain', '--untracked-files=normal'], capture=True), 'Use an unchanged committed source checkout')
    return run(['git', 'rev-parse', 'HEAD^{tree}'], capture=True)


def private_copy(source, destination):
    require(regular(source), 'Missing or unsafe secret file')
    with source.open('rb') as src, destination.open('xb') as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())


def backup(project, directory):
    tree = source_tree()
    project.stopped()
    images = {s: project.image(s) for s in project.image_names}
    project.clean_database(images['postgres'])
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    require((ROOT / 'secrets').is_dir() and not (ROOT / 'secrets').is_symlink(), 'Missing or unsafe secrets directory')
    if project.production:
        private_copy(ROOT / '.env.production', directory / 'production.env')
    for name in project.secret_names:
        private_copy(ROOT / 'secrets' / name, directory / ('secret-' + name))
    for name in project.volume_names:
        project.stopped()
        with (directory / (name + '.tar')).open('xb') as out:
            # Dereference hard links (e.g. interrupted .part publication), never symlinks.
            project.helper(name, images['postgres'], 'tar', ['--numeric-owner', '--hard-dereference', '-C', '/snapshot', '-cpf', '-', '.'], stdout=out)
            out.flush()
            os.fsync(out.fileno())
    project.stopped()
    manifest = {'format': 4 if project.production else 1, 'mode': 'cold-compose-production' if project.production else 'cold-compose', 'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'project': project.name, 'tree': tree, 'compose_sha256': digest(project.compose_file), 'images': images,
                'files': {name: {'bytes': (directory / name).stat().st_size, 'sha256': digest(directory / name)} for name in sorted(project.file_names)}}
    with (directory / 'manifest.json').open('x', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, sort_keys=True); f.write('\n'); f.flush(); os.fsync(f.fileno())
    if os.name == 'posix':
        for path in (directory, directory.parent):
            fd = os.open(path, os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)
    verify(directory)
    print('PASS: cold backup written and verified (confidential plaintext; restore drill still required)')


def restore(project, directory):
    manifest = verify(directory)
    require(project.production == (manifest['format'] == 4), 'Backup and target deployment modes differ')
    require(project.name != manifest['project'], 'Restore requires a different isolated Compose project')
    require(source_tree() == manifest['tree'] and digest(project.compose_file) == manifest['compose_sha256'], 'Restore requires the exact committed source tree and Compose configuration')
    require(not project.containers() and not project.volumes() and not any(project.volume(v) in project.all_volumes() for v in project.volume_names), 'Restore target already exists; never overwrite')
    require(not (ROOT / 'secrets').exists() and not (ROOT / 'secrets').is_symlink(), 'Use a fresh checkout without local secrets')
    for image in manifest['images'].values():
        require(project.docker('image', 'inspect', '--format', '{{.Id}}', image, capture=True) == image, 'Original image unavailable; physical recovery requires exact image')
    if project.production:
        require(not (ROOT / '.env.production').exists() and not (ROOT / '.env.production').is_symlink(), 'Use fresh checkout without production environment')
        private_copy(directory / 'production.env', ROOT / '.env.production')
    (ROOT / 'secrets').mkdir(mode=0o700)
    for name in project.secret_names:
        private_copy(directory / ('secret-' + name), ROOT / 'secrets' / name)
    # Create only, never start; default Compose volumes and labels are installed.
    project.command('create', '--build')
    project.stopped()
    require(all(project.image(s) == manifest['images'][s] for s in project.image_names), 'Target image differs; do not start partial restore')
    for name in project.volume_names:
        project.stopped()
        # Empty-volume guard runs inside the container. Tar owns restoration of numeric uid/gid and mode.
        with (directory / (name + '.tar')).open('rb') as inp:
            project.helper(name, manifest['images']['postgres'], 'sh', ['-ec', 'test -z "$(ls -A /snapshot)"; exec tar --numeric-owner -C /snapshot -xpf -'], readonly=False, stdin=inp)
    project.clean_database(manifest['images']['postgres'])
    project.stopped()
    print('PASS: isolated volumes restored; containers remain stopped. Start only after reviewing the recovery guide.')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['backup', 'verify', 'restore'])
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--project', help='Explicit Compose project; mandatory for backup/restore')
    parser.add_argument('--confirm-isolated', action='store_true')
    parser.add_argument('--production', action='store_true', help='Use the separate production Compose project; restore only off-network')
    args = parser.parse_args()
    try:
        if args.operation == 'verify':
            verify(args.directory); print('PASS: backup inventory, hashes and safe archive structure')
        else:
            require(args.project, 'Explicit --project required')
            require(args.operation != 'restore' or args.confirm_isolated, 'Restore requires --confirm-isolated')
            {'backup': backup, 'restore': restore}[args.operation](Compose(args.project, args.production), args.directory)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, tarfile.TarError):
        # No raw exception details, paths or command output: may contain sensitive data.
        parser.exit(1, 'Backup/recovery failed. Inspect prerequisites privately; do not start a partial restore or reuse its target.\n')


if __name__ == '__main__':
    main()
