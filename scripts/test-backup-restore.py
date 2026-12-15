#!/usr/bin/env python3
"""Host-side backup verification tests. No Docker, database or live restore claimed."""
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('backup', Path(__file__).with_name('backup-restore.py'))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def make_tar(path, extra=None):
    with tarfile.open(path, 'w') as archive:
        root = tarfile.TarInfo('.')
        root.type = tarfile.DIRTYPE
        root.mode = 0o700
        archive.addfile(root)
        data = tarfile.TarInfo('./fixture')
        data.size = 3
        data.mode = 0o600
        archive.addfile(data, io.BytesIO(b'abc'))
        if extra is not None:
            archive.addfile(extra, io.BytesIO(b''))


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in b.FILES:
            path = self.root / name
            if name.endswith('.tar'):
                make_tar(path)
            else:
                path.write_bytes(b'A'*43+b'=\n' if name.endswith('encryption_key') else b'a'*64+b'\n')
        self.data = {'format': 1, 'mode': 'cold-compose', 'project': 'source', 'tree': 'b'*40,
                     'compose_sha256': 'c'*64, 'images': {s:'sha256:'+'d'*64 for s in b.IMAGES}}
        self.write_manifest()

    def write_manifest(self):
        self.data['files'] = {n: {'bytes': (self.root/n).stat().st_size, 'sha256': b.digest(self.root/n)} for n in b.FILES if (self.root/n).exists()}
        (self.root/'manifest.json').write_text(json.dumps(self.data))

    def test_complete_backup(self):
        self.assertEqual(b.verify(self.root), self.data)

    def test_production_backup_format_and_mode_guard(self):
        import runpy
        fixture=runpy.run_path(str(Path(__file__).with_name('test-production-preflight.py')))['VALUES']
        for name in b.PROD_FILES-b.FILES:
            path=self.root/name
            if name.endswith('.tar'):
                make_tar(path)
            elif name == 'production.env':
                path.write_text('\n'.join(k+'='+v for k,v in fixture.items())+'\n')
        self.data.update(format=4,mode='cold-compose-production',project='notes-prod-source',images={s:'sha256:'+'d'*64 for s in b.PROD_IMAGES})
        self.data['files']={n:{'bytes':(self.root/n).stat().st_size,'sha256':b.digest(self.root/n)} for n in b.PROD_FILES}
        (self.root/'manifest.json').write_text(json.dumps(self.data))
        self.assertEqual(b.verify(self.root),self.data)
        self.data['format']=3
        (self.root/'manifest.json').write_text(json.dumps(self.data))
        with self.assertRaises(ValueError): b.verify(self.root)
        self.data['format']=4
        (self.root/'manifest.json').write_text(json.dumps(self.data))
        target=b.Compose('other')
        with patch.object(target,'docker') as docker, self.assertRaises(ValueError): b.restore(target,self.root)
        docker.assert_not_called()
        with self.assertRaises(ValueError): b.Compose('notes-prod-source')
        self.assertIn('compose.production.yaml',str(b.Compose('notes-prod-other',True).prefix))

    def test_corruption(self):
        p = self.root/'postgres_data.tar'
        with p.open('ab') as f:
            f.write(b'corrupt')
        with self.assertRaises(ValueError): b.verify(self.root)

    def test_missing_and_extra_files(self):
        (self.root/'rauthy_config.tar').unlink()
        with self.assertRaises(ValueError): b.verify(self.root)
        make_tar(self.root/'rauthy_config.tar')
        (self.root/'unlisted').touch()
        with self.assertRaises(ValueError): b.verify(self.root)

    def test_traversal_even_with_valid_hash(self):
        for name in ('../outside', '/etc/unsafe', './a/../../outside', './a\\b', './fixture'):
            make_tar(self.root/'attachment_data.tar', tarfile.TarInfo(name))
            self.write_manifest()
            with self.subTest(name=name), self.assertRaises(ValueError): b.verify(self.root)

    def test_unsupported_member_even_with_valid_hash(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE):
            m = tarfile.TarInfo('./unsupported'); m.type = kind; m.linkname = 'fixture'
            make_tar(self.root/'attachment_data.tar', m)
            self.write_manifest()
            with self.subTest(kind=kind), self.assertRaises(ValueError): b.verify(self.root)

    def test_invalid_secret_with_valid_hash(self):
        (self.root/'secret-rauthy_encryption_key').write_text('wrong\n')
        self.write_manifest()
        with self.assertRaises(ValueError): b.verify(self.root)

    def test_restore_rejects_same_project_before_docker(self):
        project = b.Compose('source')
        with patch.object(project, 'docker') as docker, self.assertRaises(ValueError):
            b.restore(project, self.root)
        docker.assert_not_called()

    def test_restore_rejects_existing_target(self):
        project = b.Compose('other')
        with patch.object(b, 'source_tree', return_value=self.data['tree']), patch.object(b, 'digest', side_effect=lambda p:self.data['compose_sha256'] if p.name=='compose.yaml' else __import__('hashlib').sha256(p.read_bytes()).hexdigest()), patch.object(project,'containers',return_value=['existing']), patch.object(project,'command') as command:
            with self.assertRaises(ValueError): b.restore(project, self.root)
            command.assert_not_called()

    def test_project_name_injection(self):
        for name in ('', '--help', 'a/b', 'a,b', 'a x', 'A'):
            with self.assertRaises(ValueError): b.Compose(name)


if __name__ == '__main__': unittest.main()
