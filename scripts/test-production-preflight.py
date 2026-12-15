#!/usr/bin/env python3
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('preflight',Path(__file__).with_name('production-preflight.py'))
p=importlib.util.module_from_spec(spec); spec.loader.exec_module(p)
VALUES=dict(NOTES_API_HOST='notes.test-ops.net',NOTES_IDENTITY_HOST='id.test-ops.net',NOTES_ADMIN_EMAIL='operator@notes.invalid')

class ProductionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.root=Path(temp.name)
        self.env=self.root/'.env.production'; self.secrets=self.root/'secrets'; self.secrets.mkdir(mode=0o700)
        self.write_env()
        for name in p.SECRETS:
            f=self.secrets/name; f.write_bytes(b'A'*43+b'=\n' if name=='rauthy_encryption_key' else b'a'*64+b'\n'); f.chmod(0o600)
    def write_env(self, **overrides):
        self.env.write_text('\n'.join(k+'='+v for k,v in (VALUES|overrides).items())+'\n',encoding='ascii')
    def test_valid(self):
        self.assertEqual(p.parse_env(self.env),VALUES); p.check_secrets(self.secrets)
    def test_placeholder_or_same_host(self):
        for host in ('notes.example.com','localhost','bad..net','-bad.net','id.test-ops.net','http://bad.net','bad.net:443'):
            self.write_env(NOTES_API_HOST=host)
            with self.subTest(host=host), self.assertRaises(ValueError): p.parse_env(self.env)
    def test_reject_obsolete_smtp_config(self):
        self.write_env(NOTES_SMTP_HOST='smtp.test-ops.net')
        with self.assertRaises(ValueError): p.parse_env(self.env)
    def test_duplicate_or_expansion(self):
        for extra in ('NOTES_API_HOST=other.net','UNEXPECTED=abc','NOTES_API_HOST=${HOME}'):
            self.write_env(); self.env.write_text(self.env.read_text()+extra+'\n')
            with self.assertRaises(ValueError): p.parse_env(self.env)
    def test_secret_format(self):
        for bad in (b"a'b",b'bad\nnew',b'$SECRETS',b''):
            (self.secrets/'rauthy_db_password').write_bytes(bad)
            with self.assertRaises(ValueError): p.check_secrets(self.secrets)
    @unittest.skipUnless(os.name=='posix','POSIX mode check')
    def test_permissions(self):
        (self.secrets/'rauthy_db_password').chmod(0o644)
        with self.assertRaises(ValueError): p.check_secrets(self.secrets)
    def test_project(self):
        self.assertIn('notes-prod-demo',p.compose_args('notes-prod-demo'))
        for name in ('notes-dev','notes-prod-','../notes-prod-x'):
            with self.assertRaises(ValueError): p.compose_args(name)
    @unittest.skipUnless(os.name=='posix' and shutil.which('bash'),'Requires Bash on POSIX')
    def test_render_config_and_refuse_changed_issuer(self):
        import tomllib
        config=self.root/'config'; config.mkdir(); data=self.root/'data'; data.mkdir()
        source=(p.ROOT/'infrastructure/rauthy/configure-production.sh').read_text()
        # Simulate mounted directories without Docker or root. Skip chown, keep all validations.
        source=source.replace('/run/secrets/',str(self.secrets)+'/').replace('/config/',str(config)+'/').replace('chmod 0755 /config','chmod 0755 '+str(config)).replace('chown 10001:10001 "$file" /data',':').replace('chmod 0700 /data','chmod 0700 '+str(data))
        script=self.root/'render.sh'; script.write_text(source)
        env=os.environ|VALUES
        def render(**kwargs): return subprocess.run(['bash',str(script)],env=env|kwargs,capture_output=True)
        r=render(); self.assertEqual(r.returncode,0,r.stderr.decode()); target=config/'config.toml'; before=target.read_bytes()
        parsed=tomllib.loads(before.decode()); self.assertEqual(parsed['server']['trusted_proxies'],['172.30.219.2/32']); self.assertTrue(parsed['server']['proxy_mode']); self.assertEqual(parsed['webauthn']['rp_origin'],'https://id.test-ops.net'); self.assertEqual(parsed['email'],{'smtp_conn_mode':'test'}); self.assertEqual(parsed['user_registration'],{'enable':True,'domain_restriction':['notes.invalid'],'danger_reg_acc_init_immediate':True,'reject_plus_subaddressing':True}); self.assertIs(parsed['user_values']['self_service_email_change_deny'],True)
        self.assertEqual(render().returncode,0); self.assertEqual(before,target.read_bytes()); self.assertNotEqual(render(NOTES_IDENTITY_HOST='other.test-ops.net').returncode,0); self.assertEqual(before,target.read_bytes())

    @unittest.skipUnless(os.name=='posix' and shutil.which('bash'),'Requires Bash on POSIX')
    def test_render_dev_config_and_repair_existing_volume(self):
        import tomllib
        config=self.root/'config'; config.mkdir(); data=self.root/'data'; data.mkdir()
        source=(p.ROOT/'infrastructure/rauthy/configure.sh').read_text()
        source=source.replace('/run/secrets/',str(self.secrets)+'/').replace('/config/',str(config)+'/').replace('chmod 0755 /config','chmod 0755 '+str(config)).replace('chown 10001:10001 "$file" /data',':').replace('chmod 0700 /data','chmod 0700 '+str(data))
        script=self.root/'render-dev.sh'; script.write_text(source)
        def render(): return subprocess.run(['bash',str(script)],capture_output=True)
        result=render(); self.assertEqual(result.returncode,0,result.stderr.decode())
        target=config/'config.toml'; before=target.read_bytes(); parsed=tomllib.loads(before.decode())
        self.assertEqual(parsed['user_registration'],{'enable':True,'domain_restriction':['notes.invalid'],'danger_reg_acc_init_immediate':True,'reject_plus_subaddressing':True})
        self.assertIs(parsed['user_values']['self_service_email_change_deny'],True)
        self.assertEqual(parsed['email'],{'smtp_conn_mode':'test'})
        self.assertEqual(parsed['server']['pub_url'],'localhost:8081')
        # Simulate the old persisted configuration without touching its encryption key.
        target.chmod(0o600)
        target.write_bytes(before.replace(b'reject_plus_subaddressing = true\n[user_values]\nself_service_email_change_deny = true\n',b''))
        self.assertEqual(render().returncode,0); self.assertEqual(before,target.read_bytes())
        (self.secrets/'rauthy_encryption_key').write_bytes(b'B'*43+b'=\n')
        self.assertNotEqual(render().returncode,0); self.assertEqual(before,target.read_bytes())

if __name__=='__main__': unittest.main()
