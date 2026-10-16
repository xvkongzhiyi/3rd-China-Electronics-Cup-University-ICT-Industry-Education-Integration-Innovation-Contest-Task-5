"""Manage private model profiles. Never prints keys or performs inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = {'MODEL_PROVIDER','MODEL_NAME','MODEL_VERSION','MODEL_BASE_URL','MODEL_REASONING_EFFORT',
          'MODEL_EVALUATION_PROXY_FOR','VISION_ENABLED'}


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['list','check','activate'])
    p.add_argument('profile',nargs='?');args=p.parse_args()
    private=ROOT/'.private';path=private/'model-profiles.json'
    profiles=json.loads(path.read_text(encoding='utf-8'))
    if args.action=='list':
        print(json.dumps({name:{k:v for k,v in values.items() if k in PUBLIC} for name,values in profiles.items()},ensure_ascii=False,indent=2));return
    values=profiles[args.profile]
    if args.action=='check':
        if values['MODEL_PROVIDER']!='openai_compatible':raise SystemExit('Use a real extraction job to verify Codex access')
        base=values['MODEL_BASE_URL'].rstrip('/')
        if not base.startswith('https://'):raise SystemExit('HTTPS required')
        result={'profile':args.profile,'base_url':base,'inference_calls':0,'model_identity_verified':False}
        try:
            with httpx.Client(timeout=30,follow_redirects=False) as c:
                r=c.get(base+'/models',headers={'Authorization':'Bearer '+values['MODEL_API_KEY']})
                result['http_status']=r.status_code
                if r.status_code==200:
                    ids=[v.get('id') for v in r.json().get('data',[]) if isinstance(v,dict)]
                    result['requested_model_listed']=values['MODEL_NAME'] in ids
                    result['matching_models']=[v for v in ids if isinstance(v,str) and 'deepseek' in v.lower()]
                else:result['requested_model_listed']=None
        except Exception as exc:result['error_type']=type(exc).__name__
        (ROOT/'artifacts/target-connectivity.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False));return
    # Activation is always explicit; no automatic provider fallback.
    env=ROOT/'.env';before=env.read_text(encoding='utf-8')
    saved=private/('before-'+hashlib.sha256(before.encode()).hexdigest()[:12]+'.env')
    if not saved.exists():saved.write_text(before,encoding='utf-8');saved.chmod(0o600)
    lines=[line for line in before.splitlines() if line.split('=',1)[0] not in values]
    lines += [k+'='+('true' if v is True else 'false' if v is False else str(v)) for k,v in values.items()]
    temp=env.with_suffix('.tmp');temp.write_text('\n'.join(lines)+'\n',encoding='utf-8');temp.chmod(0o600)
    os.replace(temp,env)
    print(json.dumps({'activated':args.profile,'restart_required':True,'model':values['MODEL_NAME']},ensure_ascii=False))


if __name__=='__main__':main()
