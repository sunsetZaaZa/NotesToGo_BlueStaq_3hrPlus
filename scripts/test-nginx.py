#!/usr/bin/env python3
"""Proxy checks: static invariants everywhere, local TLS integration with --native."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT/'infrastructure/nginx/nginx.conf.template'
PROXY = ROOT/'infrastructure/nginx/proxy.inc'
NATIVE = False
spec = importlib.util.spec_from_file_location('https_check',ROOT/'scripts/check-production-https.py')
check = importlib.util.module_from_spec(spec); spec.loader.exec_module(check)

class EdgeTests(unittest.TestCase):
    def test_config(self):
        c=(ROOT/'compose.production.yaml').read_text(); n=TEMPLATE.read_text(); p=PROXY.read_text()
        for item in ('80:80/tcp','443:443/tcp','443:443/udp',"user: '101:101'",'172.30.219.2','nginx_state:/var/cache/nginx'):
            self.assertIn(item,c)
        self.assertNotIn('caddy',c.lower()); self.assertEqual(c.count('    ports:'),1)
        for item in ('worker_processes 1','ssl_early_data off','http2 on','http3 on','listen 443 quic reuseport','ssl_verify on','challenge http-01','state_path /var/cache/nginx/acme','ssl_reject_handshake on','client_max_body_size 26m','limit_req zone=api_rate','Alt-Svc'):
            self.assertIn(item,n)
        for item in ('proxy_request_buffering off','proxy_buffering off','proxy_next_upstream off','proxy_set_header X-Forwarded-For $remote_addr','proxy_set_header Forwarded ""','proxy_set_header Upgrade $http_upgrade'):
            self.assertIn(item,p)
        self.assertEqual(set(re.findall(r'\$\{[^}]+\}',n)),{'${NOTES_API_HOST}','${NOTES_IDENTITY_HOST}'})
    def test_http3_rejects_missing_support(self):
        with patch.object(check.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'Features: HTTP2 SSL','')) as run:
            with self.assertRaises(ValueError): check.check_http3('api.example.net','id.example.net')
            self.assertEqual(run.call_count,1)
    def test_http3_rejects_fallback(self):
        results=[subprocess.CompletedProcess([],0,'Features: HTTP3 SSL',''),subprocess.CompletedProcess([],0,'2','')]
        with patch.object(check.subprocess,'run',side_effect=results) as run:
            with self.assertRaises(ValueError): check.check_http3('api.example.net','id.example.net')
            self.assertIn('--http3-only',run.call_args.args[0]); self.assertNotIn('-k',run.call_args.args[0])
    def test_native_tls_proxy(self):
        if not NATIVE: self.skipTest('Opt-in native NGINX TLS test (not ACME or HTTP/3 wire qualification)')
        for name in ('nginx','openssl','curl'):
            self.assertIsNotNone(shutil.which(name),name)
        class Backend(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self):
                body=json.dumps({'path':self.path,'headers':dict(self.headers),'backend':self.server.server_port}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def do_POST(self):
                data=self.rfile.read(int(self.headers['Content-Length'])); self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        server,identity=(ThreadingHTTPServer(('127.0.0.1',0),Backend) for _ in range(2))
        for backend in (server,identity):
            threading.Thread(target=backend.serve_forever,daemon=True).start()
            self.addCleanup(backend.server_close);self.addCleanup(backend.shutdown)
        def port():
            with socket.socket() as s: s.bind(('127.0.0.1',0));return s.getsockname()[1]
        http, tls=port(),port()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);cert=d/'cert.pem';key=d/'key.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=api.test','-addext','subjectAltName=DNS:api.test,DNS:id.test','-keyout',str(key),'-out',str(cert)],check=True,capture_output=True)
            n=TEMPLATE.read_text().replace('${NOTES_API_HOST}','api.test').replace('${NOTES_IDENTITY_HOST}','id.test')
            n=re.sub(r'^load_module .*;\n','',n,flags=re.M)
            n=re.sub(r'    acme_issuer letsencrypt \{.*?\n    \}\n','',n,flags=re.S)
            n=re.sub(r'^.*(?:acme_shared_zone|acme_certificate letsencrypt|ssl_certificate_cache).*;\n','',n,flags=re.M)
            n=n.replace('listen 80','listen 127.0.0.1:'+str(http)).replace('listen 443','listen 127.0.0.1:'+str(tls))
            n=n.replace('/tmp/',str(d)+'/').replace('/etc/nginx/notes/proxy.inc',str(PROXY))
            n=n.replace('$acme_certificate_key',str(key)).replace('$acme_certificate',str(cert))
            n=n.replace('api:8080','127.0.0.1:'+str(server.server_port)).replace('rauthy:8080','127.0.0.1:'+str(identity.server_port))
            n=n.replace('https://$host$request_uri','https://$host:'+str(tls)+'$request_uri')
            conf=d/'nginx.conf';conf.write_text(n)
            subprocess.run(['nginx','-t','-p',str(d),'-c',str(conf)],check=True)
            proc=subprocess.Popen(['nginx','-p',str(d),'-c',str(conf),'-g','daemon off;'],stderr=subprocess.PIPE)
            def curl(host,path='/',protocol='--http1.1',**kw):
                return subprocess.run(['curl','--disable','--noproxy','*','--silent','--show-error','--max-time','4','--cacert',str(cert),'--resolve',f'{host}:{tls}:127.0.0.1',protocol,*kw.get('extra',[]),f'https://{host}:{tls}{path}'],capture_output=True,check=True).stdout
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1',tls),timeout=.1): break
                    except OSError: time.sleep(.05)
                for host in ('api.test','id.test'):
                    body=json.loads(curl(host,'/example?x=1',extra=['-H','X-Forwarded-For: 192.0.2.1','-H','X-Forwarded-User: admin','-H','Forwarded: for=192.0.2.1']))
                    self.assertEqual(body['backend'],server.server_port if host=='api.test' else identity.server_port)
                    h=body['headers'];self.assertEqual(body['path'],'/example?x=1');self.assertEqual(h['X-Forwarded-For'],'127.0.0.1');self.assertEqual(h['X-Forwarded-Proto'],'https');self.assertNotIn('X-Forwarded-User',h);self.assertNotIn('Forwarded',h)
                    headers=curl(host,extra=['-D','-','-o','/dev/null']).decode();self.assertIn('Alt-Svc: h3=',headers);self.assertIn('Strict-Transport-Security:',headers)
                    self.assertEqual(curl(host,protocol='--http2',extra=['-o','/dev/null','-w','%{http_version}']),b'2')
                self.assertEqual(curl('api.test',extra=['--data-binary','attachment-data']),b'attachment-data')
                ws=json.loads(curl('api.test',extra=['-H','Upgrade: websocket','-H','Connection: upgrade']))['headers']
                self.assertEqual(ws['Upgrade'],'websocket');self.assertEqual(ws['Connection'],'upgrade')
                self.assertEqual(curl('api.test',extra=['-H','Host: id.test','-o','/dev/null','-w','%{http_code}']),b'421')
                self.assertEqual(curl('api.test',extra=['-X','POST','-H','Content-Length: 28311552','-o','/dev/null','-w','%{http_code}']),b'413')
                response=subprocess.check_output(['curl','--disable','--noproxy','*','-sS','--resolve',f'api.test:{http}:127.0.0.1','-o','/dev/null','-w','%{http_code} %{redirect_url}',f'http://api.test:{http}/example?x=1'])
                self.assertEqual(response.decode(),f'308 https://api.test:{tls}/example?x=1')
            finally:
                proc.terminate();proc.communicate(timeout=10)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--native',action='store_true');args=parser.parse_args();NATIVE=args.native
    unittest.main(argv=[__file__])
