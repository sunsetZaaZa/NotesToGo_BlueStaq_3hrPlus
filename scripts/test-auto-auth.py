#!/usr/bin/env python3
"""Host regression and optional real Chromium against a simulated identity provider.
This is NOT Rauthy or Notes service runtime qualification.
"""
import argparse
import base64
import hashlib
import json
import os
import sys
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlsplit

import auto_auth as a


class ProviderTests(unittest.TestCase):
    def test_callback_state_and_origin(self):
        self.assertEqual(a.callback_code(a.REDIRECT+'?state=s&code=c','s'),'c')
        for suffix in ['?state=x&code=c','?state=s&code=c&code=d','?state=s&code=','?state=s&error=denied','?state=s&code=c#x']:
            with self.subTest(suffix=suffix), self.assertRaises(a.AuthUnavailable):
                a.callback_code(a.REDIRECT+suffix,'s')
        with self.assertRaises(a.AuthUnavailable): a.callback_code('https://example.invalid/callback?state=s&code=c','s')

    def test_discovery_rejects_external_endpoint(self):
        with patch.object(a,'fetch_json',return_value={'issuer':a.ISSUER,'authorization_endpoint':a.ISSUER+'oidc/authorize','token_endpoint':'https://outside.invalid/token'}):
            with self.assertRaises(a.AuthUnavailable): a.discovery()

    def test_lazy_provision_and_renew_same_identity(self):
        now=[100]; browser=Mock()
        with patch.object(a,'discovery',return_value={}), patch.object(a,'register') as reg, patch.object(a,'login',side_effect=[('one',400,('a','1')),('two',700,('a','1')),('three',700,('b','2'))]) as log:
            with a.AutoAuth(browser_factory=lambda:browser,clock=lambda:now[0]) as auth:
                self.assertEqual(len({e for e,p in auth.accounts.values()}),3)
                self.assertEqual(len({p for e,p in auth.accounts.values()}),3)
                self.assertTrue(all(e.endswith('@notes.invalid') for e,p in auth.accounts.values()))
                self.assertEqual(reg.call_count,0)
                self.assertEqual(auth.get('A'),'one');self.assertEqual(auth.get('A'),'one')
                now[0]=341
                self.assertEqual(auth.get('A'),'two');self.assertEqual(auth.get('B'),'three')
                self.assertEqual(reg.call_count,2);self.assertEqual(log.call_count,3)
            browser.close.assert_called_once();self.assertFalse(auth.accounts);self.assertFalse(auth.tokens)

    def test_duplicate_and_changed_subject_denied(self):
        now=[100]
        with patch.object(a,'discovery',return_value={}), patch.object(a,'register'), patch.object(a,'login',side_effect=[('one',400,('a','1')),('two',400,('a','2')),('three',700,('changed','1'))]):
            with a.AutoAuth(browser_factory=Mock,clock=lambda:now[0]) as auth:
                auth.get('A')
                with self.assertRaises(a.AuthUnavailable):auth.get('B')
                now[0]=341
                with self.assertRaises(a.AuthUnavailable):auth.get('A')

    def test_provision_failure_redacted_and_other_actor_continues(self):
        with patch.object(a,'discovery',return_value={}), patch.object(a,'register',side_effect=[ValueError('password SECRET'),None]) as reg, patch.object(a,'login',return_value=('ok',400,('b','2'))):
            with a.AutoAuth(browser_factory=Mock,clock=lambda:100) as auth:
                for _ in range(2):
                    with self.assertRaises(a.AuthUnavailable) as caught:auth.get('A')
                    self.assertNotIn('SECRET',str(caught.exception))
                self.assertEqual(auth.get('B'),'ok');self.assertEqual(reg.call_count,2)

    def test_diagnostics_never_include_payload_or_url(self):
        page=Mock()
        diag=a.BrowserDiagnostics(page)
        diag.response(Mock(url=a.ISSUER+'users/register?secret=SECRET',status=403,request=Mock(method='GET')))
        diag.response(Mock(url=a.ISSUER+'some-asset/SECRET',status=404,request=Mock(method='GET')))
        diag.response(Mock(url='https://outside.invalid/SECRET',status=500,request=Mock(method='POST')))
        class TimeoutError(Exception):pass
        with self.assertRaises(a.AuthUnavailable) as caught:
            with diag.step('registration email field'):
                raise TimeoutError('password=SECRET')
        msg=str(caught.exception)
        self.assertIn('registration email field: timed out',msg)
        self.assertIn('registration_GET=403',msg)
        self.assertIn('other_http_errors=1',msg)
        self.assertNotIn('SECRET',msg)
        self.assertNotIn('500',msg)

    def test_navigation_rejects_http_error_before_waiting_for_fields(self):
        page=Mock();page.goto.return_value=Mock(ok=False,url=a.ISSUER+'users/register',status=403,request=Mock(method='GET'))
        diag=a.BrowserDiagnostics(page)
        with self.assertRaisesRegex(a.AuthUnavailable,'page navigation: identity page did not return success'):
            diag.navigate(a.ISSUER+'users/register')
        page.locator.assert_not_called()

    def test_spow_upstream_vector(self):
        # Published SPOW 0.7 verification example, with a historical test clock.
        challenge = '1:20:1702684559:OyYuEP70pUiTa3NK:KLk3tEG+Kn79ROObaRMLptwWzYs4OFSfm0FACdAgQ9g:'
        self.assertEqual(a.solve_pow(challenge, wall_clock=lambda:1702684500), challenge+'79715')

    def test_spow_limits_and_expiry(self):
        challenge = '1:10:1702684559:OyYuEP70pUiTa3NK:KLk3tEG+Kn79ROObaRMLptwWzYs4OFSfm0FACdAgQ9g:'
        for malformed in ('SECRET', challenge.replace('1:10:', '2:10:'), challenge.replace('1:10:', '1:99:'), challenge+'0'):
            with self.assertRaises(a.AuthUnavailable) as caught:
                a.solve_pow(malformed, wall_clock=lambda:1702684500)
            self.assertNotIn('SECRET', str(caught.exception))
        with self.assertRaisesRegex(a.AuthUnavailable,'expired'):
            a.solve_pow(challenge, wall_clock=lambda:1702684560)
        with self.assertRaisesRegex(a.AuthUnavailable,'budget exhausted'):
            a.solve_pow(challenge, wall_clock=lambda:1702684500, max_attempts=0)
        with self.assertRaisesRegex(a.AuthUnavailable,'budget exhausted'):
            a.solve_pow(challenge, wall_clock=lambda:1702684500, max_seconds=0)

    def test_registration_rejects_terms_and_non_disposable_accounts(self):
        with patch.object(a,'registration_request',return_value=(200,b'terms')) as req:
            with self.assertRaisesRegex(a.AuthUnavailable,'unexpected disposable identifier'):
                a.register('existing@notes.invalid','SECRET')
            req.assert_not_called()
            with self.assertRaisesRegex(a.AuthUnavailable,'automatic acceptance prohibited'):
                a.register('api-test-'+'a'*24+'-a@notes.invalid','SECRET')
            self.assertEqual(req.call_count,1)

    def test_registration_api_real_http(self):
        with local_provider() as server:
            email='api-test-'+'a'*24+'-a@notes.invalid'; pwd=a.password()
            a.register(email,pwd)
            self.assertEqual(server.users,{email:pwd})
            self.assertEqual(server.registration_calls,1)
            self.assertEqual(server.registration_gets,0)
            self.assertEqual(server.pow_calls,1)
            self.assertEqual(len(server.challenges),0)
            with self.assertRaisesRegex(a.AuthUnavailable,'HTTP 400'):
                a.register(email,pwd)
            self.assertEqual(server.users,{email:pwd})
            with self.assertRaisesRegex(a.AuthUnavailable,'HTTP 400'):
                a.register('api-test-'+'b'*24+'-b@notes.invalid','weak')
            self.assertEqual(len(server.users),1)

    def test_registration_api_no_redirect_and_no_external_origin(self):
        with local_provider() as server:
            server.redirect_registration=True
            with self.assertRaisesRegex(a.AuthUnavailable,'HTTP 307') as caught:
                a.register('api-test-'+'c'*24+'-c@notes.invalid',a.password())
            self.assertNotIn('SECRET',str(caught.exception))
            self.assertEqual(server.registration_calls,1)
            self.assertFalse(server.users)
        with patch.object(a,'ISSUER','https://example.invalid/auth/v1/'):
            with self.assertRaisesRegex(a.AuthUnavailable,'local development issuer'):
                a.registration_request('terms','tos/latest')

    def test_start_failure_is_cached(self):
        with patch.object(a,'discovery',side_effect=a.AuthUnavailable('not ready')) as discover:
            with a.AutoAuth(browser_factory=Mock) as auth:
                for actor in 'ABC':
                    with self.assertRaises(a.AuthUnavailable):auth.get(actor)
                discover.assert_called_once()


# Synthetic HTTP provider and API. Checks REST registration and proof validation,
# separate browser login contexts, PKCE, one-use code and HTTP token exchange.
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,body,kind='application/json'):
        if isinstance(body,dict):body=json.dumps(body)
        raw=body.encode();self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path.endswith('/.well-known/openid-configuration'):
            return self.reply(200,{'issuer':a.ISSUER,'authorization_endpoint':a.ISSUER+'oidc/authorize','token_endpoint':a.ISSUER+'oidc/token'})
        if path=='/health/ready':return self.reply(200,{'status':'ready'})
        if path=='/api/v1/identity' or path=='/api/v1/users/me':
            actor=self.server.tokens.get(self.headers.get('Authorization','').removeprefix('Bearer '))
            if not actor:return self.reply(401,{})
            return self.reply(200,{'issuer':a.ISSUER,'subject':actor} if path.endswith('identity') else {'id':str(uuid.uuid5(uuid.NAMESPACE_URL,actor))})
        if path.endswith('/users/register'):
            self.server.registration_gets+=1
            return self.reply(500,'Registration frontend deliberately broken','text/plain')
        if path.endswith('/tos/latest'):
            return self.reply(204,'')
        if path.endswith('/oidc/authorize'):
            return self.reply(200,'''<form><input name="email" type="email" required><input name="password" type="password" hidden><button type="submit">Login</button></form><script>let f=document.querySelector('form');f.onsubmit=async e=>{e.preventDefault();if(f.password.hidden){f.password.hidden=false;return;}let r=await fetch(location.pathname+location.search,{method:'POST',body:new URLSearchParams(new FormData(f))});if(r.ok){location.href=(await r.json()).location}}</script>''','text/html')
        return self.reply(404,{})
    def do_POST(self):
        path=urlsplit(self.path).path; q=parse_qs(urlsplit(self.path).query)
        raw=self.rfile.read(int(self.headers.get('Content-Length','0')))
        if path.endswith('/pow'):
            self.server.pow_calls+=1
            salt=base64.b64encode(uuid.uuid4().bytes[:12]).decode()
            signed=base64.b64encode(hashlib.sha256(salt.encode()).digest()).decode().rstrip('=')
            challenge=f'1:12:{int(time.time())+60}:{salt}:{signed}:'
            self.server.challenges.add(challenge)
            return self.reply(200,challenge,'text/plain')
        if path.endswith('/users/register'):
            self.server.registration_calls+=1
            if self.server.redirect_registration:
                self.send_response(307);self.send_header('Location',self.path+'?SECRET');self.send_header('Content-Length','0');self.end_headers();return
            if self.headers.get('Content-Type')!='application/json':return self.reply(415,{})
            form=json.loads(raw);email=form.get('email','');pwd=form.get('password','');proof=form.get('pow','')
            prefix,_,counter=proof.rpartition(':');prefix+=':'
            if (prefix not in self.server.challenges or not counter.isdecimal() or
                int.from_bytes(hashlib.sha256(proof.encode()).digest(),'big') >> (256-12)):
                return self.reply(400,{})
            self.server.challenges.remove(prefix)
            if (email in self.server.users or not email.endswith('@notes.invalid') or len(pwd)<16 or
                form.get('given_name')!='Notes' or form.get('family_name')!='Test'):
                return self.reply(400,{'message':'SECRET'})
            self.server.users[email]=pwd;return self.reply(201,'')
        form=parse_qs(raw.decode());get=lambda k:form.get(k,[''])[0]
        if path.endswith('/oidc/authorize'):
            email=get('email')
            if self.server.users.get(email)!=get('password') or q.get('code_challenge_method')!=['S256']:return self.reply(401,{})
            code=uuid.uuid4().hex; self.server.codes[code]=(email,q['code_challenge'][0]);return self.reply(200,{'location':a.REDIRECT+'?code='+code+'&state='+q['state'][0]})
        if path.endswith('/oidc/token'):
            email,challenge=self.server.codes.pop(get('code'),('',''))
            if not email or get('client_id')!=a.CLIENT or get('redirect_uri')!=a.REDIRECT or get('grant_type')!='authorization_code' or a.b64(hashlib.sha256(get('code_verifier').encode()).digest())!=challenge:return self.reply(400,{})
            token=uuid.uuid4().hex;self.server.tokens[token]=email;return self.reply(200,{'access_token':token,'token_type':'Bearer','expires_in':300})
        return self.reply(404,{})


from contextlib import contextmanager

@contextmanager
def local_provider():
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.users={};server.codes={};server.tokens={};server.challenges=set()
    server.pow_calls=server.registration_calls=server.registration_gets=0
    server.redirect_registration=False
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with patch.object(a,'ISSUER',base+'/auth/v1/'),patch.object(a,'API_BASE',base):
            yield server
    finally:server.shutdown();server.server_close();thread.join()


class BrowserTests(unittest.TestCase):
    def test_registration_login_renewal(self):
        from playwright.sync_api import sync_playwright
        with local_provider() as server, sync_playwright() as p:
            now=[time.monotonic()]
            options={'headless':True,'args':['--no-proxy-server']}
            if os.environ.get('NOTES_TEST_CHROMIUM'):options['executable_path']=os.environ['NOTES_TEST_CHROMIUM']
            with a.AutoAuth(browser_factory=lambda:p.chromium.launch(**options),clock=lambda:now[0]) as auth:
                tokens=[auth.get(x) for x in 'ABC'];self.assertEqual(len(set(tokens)),3);self.assertEqual(len(server.users),3)
                identity=auth.identities['A'];auth.tokens['A']=(tokens[0],now[0]+30)
                self.assertNotEqual(auth.get('A'),tokens[0]);self.assertEqual(auth.identities['A'],identity);self.assertEqual(len(server.users),3)
            self.assertEqual(len(server.codes),0)
            self.assertEqual(server.registration_gets,0)
            self.assertEqual(server.registration_calls,3)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--browser',action='store_true');args=parser.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(ProviderTests)
    if args.browser:suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(BrowserTests))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
