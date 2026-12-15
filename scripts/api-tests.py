#!/usr/bin/env python3
"""Selectable, non-fail-fast live API tests. No test result is inferred from a static contract."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import time
import uuid
from collections import Counter
from urllib.parse import quote, urlsplit
from auto_auth import AutoAuth, AuthUnavailable, API_BASE
from contextlib import nullcontext

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('api_example',ROOT/'scripts/api-example.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
OPS=api.OPS
GROUPS={f['name']:[i['name'] for i in f['item']] for f in json.loads((ROOT/'api-clients/postman/Notes-Service.postman_collection.json').read_text())['item']}
DUMMY='11111111-1111-4111-8111-111111111111'
FIXTURE_BYTES=b'Notes Service isolated attachment test\n'

class Blocked(Exception):
    """Missing a required testing prerequisite, not a passing test."""


def require(condition, message):
    if not condition: raise RuntimeError(message)


def select(tests, collections, all_ops):
    selected=[]
    for ident in tests:
        if ident not in OPS: raise ValueError('Unknown test: '+ident)
        selected.append(ident)
    for name in collections:
        key=next((k for k in GROUPS if k.casefold()==name.casefold()),None)
        if key is None: raise ValueError('Unknown collection: '+name)
        selected.extend(GROUPS[key])
    if all_ops: selected.extend(OPS)
    return list(dict.fromkeys(selected))


def values_for(op, **extra):
    # Valid but nonexistent identifiers for anonymous checks. Never use actual resource IDs.
    names=api.PLACEHOLDER.findall(op['path']+' '+str(op['query'])+' '+str(op['body']))
    values={name:DUMMY for name in names}
    values.update(asset='init.js',query='database',expectedVersion='1',version='1',fromVersion='1',toVersion='2',invitationToken='a'*64)
    values.update({k:str(v) for k,v in extra.items()})
    return values


def template(op, values):
    def replace(text, encode=False):
        return api.PLACEHOLDER.sub(lambda m:quote(values[m[1]],safe='') if encode else values[m[1]],text)
    path=replace(op['path'],True)
    query={k:replace(v) for k,v in op['query'].items()}
    text=op['body']
    if text:
        text=re.sub(r'"\{\{(\w+)\}\}"',lambda m:json.dumps(values[m[1]]),text)
        text=re.sub(r'\{\{expectedVersion\}\}',lambda m:str(int(values['expectedVersion'])),text)
        body=json.loads(text)
    else: body=None
    return path,query,body


class Client:
    def __init__(self,base,timeout): self.base,self.timeout=api.base_url(base),timeout
    def request(self,method,path,token=None,*,expected=(200,),body=None,query=None,file=None,raw=False):
        status,data=api.call(method,path,token,base=self.base,query=query,body=body,file=file,timeout=self.timeout,check_headers=True)
        require(status in expected,f'HTTP {status}; expected {"/".join(map(str,expected))} ({method} {path.split("/")[2] if path.startswith("/api/") else "public"})')
        if method=='HEAD' or status==204:
            require(not data,'Unexpected response body')
            return None
        if raw: return data
        try: return json.loads(data)
        except (ValueError,UnicodeError): raise RuntimeError('Expected a JSON response') from None


class Fixture:
    """Create fresh resources for ONE positive test. No IDs from external input."""
    def __init__(self,client,tokens,tmp):
        self.client,self.tokens,self.tmp=client,tokens,tmp
        self.prefix='api-test-'+uuid.uuid4().hex
        self.file=tmp/'fixture.txt';self.file.write_bytes(FIXTURE_BYTES)
        self.users={}
    def token(self,actor):
        try: value=self.tokens.get(actor)
        except AuthUnavailable as e: raise Blocked(str(e)) from None
        if not value: raise Blocked('Set NOTES_ACCESS_TOKEN_'+actor+' for a disposable Rauthy user')
        return value
    def req(self,method,path,actor='A',expected=(200,),**kw):
        token=self.token(actor)
        return self.client.request(method,'/api/v1'+path,token,expected=expected,**kw)
    def user(self,actor):
        if actor not in self.users:
            profile=self.req('GET','/users/me',actor)
            uid=profile['id'];uuid.UUID(uid)
            require(uid not in self.users.values(),'Test accounts must be distinct')
            self.users[actor]=uid
        return self.users[actor]
    def create(self,path,body):
        result=self.req('POST',path,expected=(201,),body=body)
        uuid.UUID(result['id']);return result
    def note(self): return self.create('/notes',{'title':self.prefix,'contentFormat':'plain_text','contentSchemaVersion':1,'content':{'text':self.prefix}})
    def collection(self): return self.create('/collections',{'name':self.prefix})
    def team(self): return self.create('/teams',{'name':self.prefix})
    def tag(self): return self.create('/tags',{'label':self.prefix})
    def version(self,path): return self.req('GET',path)['version']
    def invite(self,team,accept=False):
        self.user('A'); user=self.user('B')
        invite=self.create('/teams/'+team+'/invitations',{'targetUserId':user,'role':'member'})
        if accept:self.req('POST','/team-invitations/accept','B',body={'token':invite['token']})
        return invite
    def share(self,path):
        self.user('A');user=self.user('B')
        return self.create(path+'/shares',{'recipients':[{'userId':user,'permissions':{'read':True,'edit':True,'readHistory':True}}]})
    def upload(self,note):
        return self.req('POST','/notes/'+note['id']+'/attachments',expected=(201,),query={'expectedVersion':note['version']},file=self.file)
    def delete(self,path,version):
        self.req('DELETE',path,expected=(204,),query={'expectedVersion':version})
        return version+1

    def positive(self,ident,op):
        # Only the operation under test determines setup; every test can be selected on its own.
        uid=self.user('A')
        raw=op['path'];required=api.PLACEHOLDER.findall(raw+' '+str(op['query'])+' '+str(op['body']))
        values=values_for(op,query=self.prefix); actor='A'; version=1
        n=c=t=tag=share=invite=None
        if 'noteId' in required or 'attachmentId' in required or ident=='purgeTrash':
            n=self.note(); values['noteId']=n['id']; np='/notes/'+n['id']; version=n['version']
        if 'collectionId' in required:
            c=self.collection();values['collectionId']=c['id'];cp='/collections/'+c['id'];version=c['version']
        if 'teamId' in required or ident=='acceptInvitation':
            t=self.team();values['teamId']=t['id'];tp='/teams/'+t['id'];version=t['version']
        if 'tagId' in required:
            tag=self.tag();values['tagId']=tag['id']
        if 'shareId' in required:
            n=self.note();np='/notes/'+n['id'];share=self.share(np);values['shareId']=share['id'];version=share['version']
            values['grantId']=share['recipients'][0]['grantId']
        if 'userId' in required:
            values['userId']=self.user('B')
        if ident=='updateProfile':version=self.version('/users/me')
        if ident in ('changeRole','removeMember','transferOwnership'):
            self.invite(t['id'],True);version=self.version(tp)
        if ident in ('revokeInvitation','acceptInvitation'):
            invite=self.invite(t['id']);values['inviteId']=invite['id'];values['invitationToken']=invite['token']
            if ident=='acceptInvitation':actor='B'
        if ident.startswith('compareRevisions'):
            version=self.req('PATCH',np,body={'expectedVersion':version,'title':self.prefix+' v2'})['version'];values['toVersion']=str(version)
        if ident=='restoreRevision':
            version=self.req('PATCH',np,body={'expectedVersion':version,'title':self.prefix+' v2'})['version']
        if ident in ('restoreNote','restoreCollection','purgeTrash'):
            path=np if ident!='restoreCollection' else cp
            version=self.delete(path,version)
            if ident=='purgeTrash':values['trashId']=n['id']
        if ident in ('unarchiveNote','unarchiveCollection'):
            path=np if ident=='unarchiveNote' else cp
            version=self.req('POST',path+'/archive',body={'expectedVersion':version})['version']
        if ident=='removeNoteTag':
            version=self.req('POST',np+'/tags',body={'tagId':tag['id'],'expectedVersion':version})['version']
        if ident.startswith('clear') and ident.endswith(('Favorite','Pin')):
            path=np if 'Note' in ident else cp
            flag='favorite' if ident.endswith('Favorite') else 'pin'
            self.req('PUT',path+'/'+flag,expected=(204,))
        if ident=='addShareRecipients': values['userId']=self.user('C')
        if ident=='leaveShareGrant': actor='B'
        if ident.startswith('listIncomingShares') or ident.startswith('listOutgoingShares'):
            n=self.note();self.share('/notes/'+n['id'])
            if ident.startswith('listIncomingShares'):actor='B'
        if ident.startswith('searchResources'): self.note()
        if ident.startswith('listFavorites') or ident.startswith('listPins'):
            n=self.note();self.req('PUT','/notes/'+n['id']+('/favorite' if ident.startswith('listFavorites') else '/pin'),expected=(204,))
        if 'attachmentId' in required:
            attachment=self.upload(n);values['attachmentId']=attachment['id'];version=self.version(np)
        values['expectedVersion']=str(version)
        path,query,body=template(op,values)
        if ident.startswith('directory'):query['exact']=uid
        if body is not None:
            for key in ('name','title','label','displayName'):
                if key in body:body[key]=self.prefix+' changed'
            if ident=='moveNote':body['collectionId']=self.collection()['id']
            if ident=='moveCollection':body['parentId']=self.collection()['id']
            if ident=='replaceShareRecipients':body['recipients'][0]['permissions']['edit']=False
        result=self.client.request(op['method'],path,self.token(actor),expected=tuple(op['success']),query=query,body=body,file=self.file if op['multipart'] else None,raw=ident=='downloadAttachment')
        if ident=='downloadAttachment':require(result==FIXTURE_BYTES,'Downloaded bytes differ')
        elif op['method']!='HEAD' and op['success']!=[204]:
            require(isinstance(result,dict),'Expected response object')
            if op['success']==[201]:uuid.UUID(result['id'])
            if ident=='getNote':require(result['id']==n['id'] and result['content']['text']==self.prefix,'Note round-trip mismatch')
            if ident=='getCollection':require(result['id']==c['id'],'Collection ID mismatch')
            if ident=='getTeam':require(result['id']==t['id'],'Team ID mismatch')
            if ident=='searchResources':require(any(x.get('name')==self.prefix or x.get('title')==self.prefix for x in result['items']),'Fresh fixture not returned in search')


def execute(client,ident,mode,tokens,docs_disabled):
    op=OPS[ident]
    with tempfile.TemporaryDirectory(prefix='notes-api-test-') as td:
        tmp=Path(td);file=tmp/'fixture.txt';file.write_bytes(FIXTURE_BYTES)
        if not op['authenticated'] or mode=='contract':
            path,query,body=template(op,values_for(op))
            docs=path.startswith('/docs') or path=='/openapi.json'
            expected=(401,) if op['authenticated'] else (404,) if docs and docs_disabled else tuple(op['success'])
            data=client.request(op['method'],path,expected=expected,query=query,body=body,file=file if op['multipart'] else None,raw=docs)
            if not op['authenticated'] and path.startswith('/health/') and op['method']=='GET':require(data=={'status':'live' if path.endswith('/live') else 'ready'},'Health state mismatch')
            if op['authenticated'] and op['method']!='HEAD':require(data.get('error',{}).get('code') =='INVALID_ACCESS_TOKEN','Authentication error envelope mismatch')
            if docs and not docs_disabled and op['method']=='GET':
                if path=='/openapi.json':require(json.loads(data).get('openapi','').startswith('3.1.'),'OpenAPI version mismatch')
                elif path=='/docs/init.js':require(b'SwaggerUIBundle' in data,'Swagger initialization missing')
                else:require(b'swagger-ui' in data,'Swagger UI marker missing')
            return
        Fixture(client,tokens,tmp).positive(ident,op)


def suite(client,selected,mode,tokens,docs_disabled,execute_one=execute,emit=print):
    results=[]
    for ident in selected:
        modes=['contract','success'] if mode=='both' and OPS[ident]['authenticated'] else [mode if mode!='both' else 'contract']
        for case in modes:
            start=time.monotonic();status='PASS';detail=''
            try:execute_one(client,ident,case,tokens,docs_disabled)
            except Blocked as e:status='BLOCKED';detail=str(e)
            except Exception as e:
                status='FAIL'
                # Do not echo arbitrary server response, token, or fixture IDs.
                detail=str(e) if type(e) is RuntimeError else type(e).__name__+' during request or fixture'
            elapsed=round(time.monotonic()-start,3)
            result={'operation':ident,'mode':case,'status':status,'seconds':elapsed,'detail':detail}
            results.append(result);emit(f'{status:7} {case:8} {ident} ({elapsed:.3f}s)'+(' - '+detail if detail else ''))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--list',action='store_true');p.add_argument('--test',action='append',default=[],metavar='OPERATION');p.add_argument('--collection','--series',action='append',default=[],metavar='NAME');p.add_argument('--all',action='store_true')
    p.add_argument('--mode',choices=['contract','success','both'],default='contract',help='contract = public/anonymous tests; success = isolated authenticated fixtures; both = both')
    p.add_argument('--disposable',action='store_true',help='Required for manual authenticated tests; creates/modifies disposable data')
    p.add_argument('--auto-auth',action='store_true',help='Create disposable local accounts and obtain/renew real PKCE tokens (implies --disposable)')
    p.add_argument('--docs-disabled',action='store_true',help='Expect 404 for documentation operations')
    p.add_argument('--timeout',type=int,default=20);p.add_argument('--report',type=Path,help='Write a NEW JSON report without secrets')
    a=p.parse_args()
    if a.list:
        for group,idents in GROUPS.items():print(group+'\n  '+'\n  '.join(idents))
        return 0
    try:
        selected=select(a.test,a.collection,a.all)
        if not selected:raise ValueError('Choose --test, --collection/--series or --all (see --list)')
        if not 1<=a.timeout<=150:raise ValueError('Timeout must be 1–150 seconds per HTTP request')
        base=api.base_url(os.environ.get('NOTES_BASE_URL','http://127.0.0.1:8080'))
        if a.auto_auth and (a.mode=='contract' or base!=API_BASE):
            raise ValueError('--auto-auth requires success/both and the default local development origin')
        if a.mode!='contract' and any(OPS[k]['authenticated'] for k in selected):
            if not (a.disposable or a.auto_auth) or urlsplit(base).hostname not in ('127.0.0.1','localhost','::1'):
                raise ValueError('Authenticated fixture tests require --disposable and loopback; never run them on real data')
        if a.report and (a.report.exists() or a.report.is_symlink()):raise ValueError('Report must be a new file')
    except ValueError as e:p.error(str(e))
    tokens={key:os.environ.get('NOTES_ACCESS_TOKEN_'+key) for key in 'ABC'}
    tokens['A']=tokens['A'] or os.environ.get('NOTES_ACCESS_TOKEN')
    provider=AutoAuth(emit=lambda line: print(line,flush=True)) if a.auto_auth else nullcontext(tokens)
    with provider as active_tokens:
        results=suite(Client(base,a.timeout),selected,a.mode,active_tokens,a.docs_disabled,emit=lambda line: print(line,flush=True))
    counts=Counter(x['status'] for x in results)
    print(f'TOTAL {len(results)} | PASS {counts["PASS"]} | FAIL {counts["FAIL"]} | BLOCKED {counts["BLOCKED"]}')
    if a.report:
        with a.report.open('x',encoding='utf-8') as f:json.dump({'counts':dict(counts),'results':results},f,indent=2);f.write('\n')
    return int(bool(counts['FAIL'] or counts['BLOCKED']))

if __name__=='__main__':raise SystemExit(main())
