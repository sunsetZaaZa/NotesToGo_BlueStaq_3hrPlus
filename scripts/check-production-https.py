#!/usr/bin/env python3
"""External HTTPS smoke for the deployed candidate, using the system trust store. Not full qualification."""
import argparse
import importlib.util
import json
from pathlib import Path
import time
import subprocess
import tempfile
import urllib.error
import urllib.request

spec=importlib.util.spec_from_file_location('preflight',Path(__file__).with_name('production-preflight.py'))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

def request(url, headers=None):
    try:
        response=OPENER.open(urllib.request.Request(url,headers=headers or {}),timeout=10)
    except urllib.error.HTTPError as e:
        response=e
    with response:
        data=response.read(262145)
        if len(data)>262144: raise ValueError('oversized response')
        return response.status,response.headers,data

def require(ok, message):
    if not ok: raise ValueError(message)

def check(api, identity):
    for host in (api,identity):
        status,headers,_=request('http://'+host+'/')
        require(status in (301,302,307,308) and headers.get('Location')=='https://'+host+'/', 'HTTP upgrade missing')
    base='https://'+api; issuer='https://'+identity+'/auth/v1/'
    status,headers,data=request(issuer+'.well-known/openid-configuration')
    require(status==200 and headers.get('Strict-Transport-Security'), 'HTTPS discovery/HSTS failed')
    require('h3=' in headers.get('Alt-Svc',''), 'Identity HTTP/3 advertisement missing')
    doc=json.loads(data)
    require(doc.get('issuer')==issuer and doc.get('authorization_endpoint')==issuer+'oidc/authorize' and doc.get('token_endpoint')==issuer+'oidc/token', 'Discovery issuer/endpoint mismatch')
    jwks=doc.get('jwks_uri','')
    require(jwks.startswith(issuer) and not any(c in jwks for c in '?#'), 'JWKS endpoint mismatch')
    status,_,data=request(jwks)
    require(status==200 and any(k.get('kty')=='OKP' and k.get('crv')=='Ed25519' for k in json.loads(data)['keys']), 'Ed25519 JWKS missing')
    for path,state in (('/health/live','live'),('/health/ready','ready')):
        status,headers,data=request(base+path)
        require(status==200 and json.loads(data)=={'status':state} and headers.get('Strict-Transport-Security'), 'Health/HSTS failed')
        require('h3=' in headers.get('Alt-Svc',''), 'API HTTP/3 advertisement missing')
    for headers in ({},{'Authorization':'Bearer invalid','X-Forwarded-User':'admin','X-Real-IP':'127.0.0.1'}):
        status,resp,_=request(base+'/api/v1/identity',headers)
        require(status==401 and resp.get('WWW-Authenticate')=='Bearer', 'Authentication boundary failed')
    for path in ('/docs','/docs/','/openapi.json'):
        require(request(base+path)[0]==404,'Production docs must not be public')

def check_http3(api, identity):
    # Never allow fallback or insecure trust. An advertisement alone is not QUIC evidence.
    version = subprocess.run(['curl','--version'],capture_output=True,text=True,check=True).stdout
    require(any('HTTP3' in line.split() for line in version.splitlines() if line.startswith('Features:')), 'curl lacks HTTP3 support')
    issuer='https://'+identity+'/auth/v1/'
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'body'
        for url, expected in [('https://'+api+'/health/ready',{'status':'ready'}),(issuer+'.well-known/openid-configuration',None)]:
            result=subprocess.run(['curl','--disable','--noproxy','*','--http3-only','--fail','--silent','--show-error','--max-time','20','--max-filesize','262144','--output',str(path),'--write-out','%{http_version}',url],capture_output=True,text=True)
            require(result.returncode==0 and result.stdout.strip()=='3', 'HTTP/3-only probe failed')
            data=json.loads(path.read_bytes())
            require(data==expected if expected is not None else data.get('issuer')==issuer, 'HTTP/3 response mismatch')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-host',required=True);parser.add_argument('--identity-host',required=True)
    parser.add_argument('--require-http3',action='store_true',help='Require real QUIC requests using HTTP3-capable curl')
    args=parser.parse_args()
    if not p.hostname(args.api_host) or not p.hostname(args.identity_host) or args.api_host==args.identity_host:
        parser.error('Require distinct public hostnames')
    deadline=time.monotonic()+180
    while True:
        try:
            check(args.api_host,args.identity_host)
            print('PASS: HTTPS, redirects, canonical discovery/JWKS, health, auth denial, private docs and Alt-Svc (not QUIC or login qualification)')
            if args.require_http3:
                try:
                    check_http3(args.api_host,args.identity_host)
                except (OSError,ValueError,subprocess.CalledProcessError):
                    print('FAIL or blocked: HTTP/3-only probe (requires HTTP3-capable curl and reachable UDP 443)');return 1
                print('PASS: actual HTTP/3-only API and identity requests')
            return 0
        except (OSError,ValueError,KeyError,TypeError):
            if time.monotonic()>=deadline:
                print('FAIL: production HTTPS smoke; inspect the deployment privately');return 1
            time.sleep(3)

if __name__=='__main__': raise SystemExit(main())
