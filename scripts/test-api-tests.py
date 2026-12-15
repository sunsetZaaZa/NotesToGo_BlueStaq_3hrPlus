#!/usr/bin/env python3
"""Runner host tests against a stub, not Notes service qualification."""
import importlib.util
import json
import threading
import unittest
import uuid
import subprocess
import sys
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import Mock

spec=importlib.util.spec_from_file_location('runner',Path(__file__).with_name('api-tests.py'))
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def handle_case(self):
        self.rfile.read(int(self.headers.get('Content-Length','0')))
        path=urlsplit(self.path).path
        if path.startswith('/api/v1/'):
            status=401;payload=b'{"error":{"code":"INVALID_ACCESS_TOKEN"}}'
        elif path=='/health/live' and self.command=='GET':status=500;payload=b'{}'
        elif path.startswith('/health/'):
            status=200;payload=json.dumps({'status':path.split('/')[-1]}).encode()
        elif path=='/openapi.json':status=200;payload=b'{"openapi":"3.1.0"}'
        elif path=='/docs/init.js':status=200;payload=b'SwaggerUIBundle'
        else:status=200;payload=b'swagger-ui'
        self.send_response(status);self.send_header('Content-Length',str(len(payload)));self.send_header('X-Request-Id',str(uuid.uuid4()));self.end_headers()
        if self.command!='HEAD':self.wfile.write(payload)
    do_GET=do_POST=do_HEAD=do_PUT=do_DELETE=do_PATCH=handle_case

class RunnerTests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(len(r.select([],[],True)),127)
        self.assertEqual(r.select(['getNote'],['notes'],False),['getNote']+[x for x in r.GROUPS['Notes'] if x!='getNote'])
        with self.assertRaises(ValueError):r.select(['missing'],[],False)
    def test_all_contract_cases_continue_after_failure(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            results=r.suite(r.Client(f'http://127.0.0.1:{server.server_port}',5),list(r.OPS),'contract',{},False,emit=lambda _:None)
            self.assertEqual(len(results),127)
            self.assertEqual([(x['operation'],x['status']) for x in results if x['status']!='PASS'],[('getLiveness','FAIL')])
            self.assertEqual(results[-1]['status'],'PASS')
        finally:server.shutdown();server.server_close();thread.join()
    def test_both_blocked_and_unexpected_failure_continue(self):
        def execute(client,ident,mode,*args):
            if mode=='success':raise r.Blocked('no user')
            if ident=='getLiveness':raise ArithmeticError('secret not in report')
        results=r.suite(None,list(r.OPS),'both',{},False,execute_one=execute,emit=lambda _:None)
        self.assertEqual(len(results),127+sum(x['authenticated'] for x in r.OPS.values()))
        self.assertEqual(results[0]['status'],'FAIL');self.assertEqual(results[0]['detail'],'ArithmeticError during request or fixture')
        self.assertEqual(sum(x['status']=='BLOCKED' for x in results),sum(x['authenticated'] for x in r.OPS.values()))
    def test_auto_auth_failure_is_blocked_and_contract_continues(self):
        tokens=Mock();tokens.get.side_effect=r.AuthUnavailable('Provision failed')
        def run(client,ident,mode,provider,disabled):
            if mode=='success':
                r.Fixture(client,provider,Path(directory)).token('A')
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            results=r.suite(None,['getProfile','getLiveness'],'both',tokens,False,execute_one=run,emit=lambda _:None)
        self.assertEqual([x['status'] for x in results],['PASS','BLOCKED','PASS'])
        self.assertEqual(results[1]['detail'],'Provision failed')

    def test_auto_auth_origin_guard(self):
        for base in ('https://example.invalid','http://localhost:8080','http://127.0.0.1:8082'):
            result=subprocess.run([sys.executable,str(Path(__file__).with_name('api-tests.py')),'--test','getProfile','--mode','success','--auto-auth'],env={**os.environ,'NOTES_BASE_URL':base},capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn('default local development origin',result.stderr)

    def test_missing_token(self):
        result=r.suite(None,['getProfile'],'success',{},False,emit=lambda _:None)
        self.assertEqual(result[0]['status'],'BLOCKED')

if __name__=='__main__':unittest.main()
