#!/usr/bin/env python3
"""Objective artifact checks plus required review attestations; no semantic inference."""
import argparse, hashlib, json, pathlib, struct, sys

def image_size(p):
    with p.open('rb') as f:
        h=f.read(24)
        if h.startswith(b'\x89PNG\r\n\x1a\n') and h[12:16]==b'IHDR' and len(h)==24:
            return 'png',struct.unpack('>II',h[16:24])
        if h[:6] in (b'GIF87a',b'GIF89a') and len(h)>=10:
            return 'gif',struct.unpack('<HH',h[6:10])
        if h[:2]==b'\xff\xd8':
            f.seek(2)
            while True:
                b=f.read(1)
                if not b: break
                if b!=b'\xff': continue
                m=f.read(1)
                while m==b'\xff': m=f.read(1)
                if not m or m in (b'\xd9',b'\xda'): break
                if m==b'\x01' or 0xd0<=m[0]<=0xd7: continue
                raw=f.read(2)
                if len(raw)!=2: break
                n=int.from_bytes(raw,'big')
                if n<2: break
                if m[0] in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
                    b=f.read(5)
                    if len(b)!=5: break
                    return 'jpeg',(int.from_bytes(b[3:5],'big'),int.from_bytes(b[1:3],'big'))
                f.seek(n-2,1)
    raise ValueError('unsupported or invalid image header')

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(65536),b''): h.update(block)
    return h.hexdigest()

def validate(c,m,root):
    root=pathlib.Path(root).resolve(); errors=[]; unknown=[]; observations=[]
    def require(ok,msg):
        if not ok: errors.append(msg)
    items=c['items']; actual=m['items']; count=c['count']
    require(isinstance(count,int) and not isinstance(count,bool) and count>0,'invalid count')
    require(len(items)==count,'contract count mismatch')
    require(len(actual)==count,'delivered count mismatch')
    ids=[i['id'] for i in items]; paths=[i['path'] for i in items]
    require(len(set(ids))==len(ids),'duplicate contract ID')
    require(len(set(paths))==len(paths),'duplicate contract path')
    require([i['id'] for i in actual]==ids,'delivered ID/order mismatch')
    require([i['path'] for i in actual]==paths,'delivered path/order mismatch')
    require(root.is_dir(),'output directory missing')
    found={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() or p.is_symlink()}
    require(found==set(paths),f'actual file inventory mismatch: missing={sorted(set(paths)-found)}, extra={sorted(found-set(paths))}')
    ordered=c.get('ordered_source',False); last=0; hashes=set()
    for i,a in zip(items,actual):
        ident=i['id']; path=i['path']; p=root/path; resolved=p.resolve()
        if pathlib.PurePath(path).is_absolute() or '..' in pathlib.PurePath(path).parts or root not in resolved.parents or p.is_symlink():
            errors.append(f'{ident}: unsafe path'); continue
        if ordered:
            span=i.get('source_span'); source=c.get('source_text','')
            valid=isinstance(span,list) and len(span)==2 and all(type(x)==int for x in span) and last<=span[0]<span[1]<=len(source)
            require(valid,f'{ident}: invalid or out-of-order source span')
            if valid: last=span[1]
        if not p.is_file() or p.stat().st_size==0:
            errors.append(f'{ident}: missing or empty file'); continue
        h=digest(p); require(h==a.get('sha256'),f'{ident}: observed hash mismatch')
        require(h not in hashes,f'{ident}: duplicate file content'); hashes.add(h)
        if i.get('protected_sha256'): require(h==i['protected_sha256'],f'{ident}: protected file changed')
        if i['kind']=='image':
            try:
                fmt,(w,hh)=image_size(p); require(w>0 and hh>0,f'{ident}: invalid dimensions')
                ext=p.suffix.lower(); require(ext in {'png':['.png'],'jpeg':['.jpg','.jpeg'],'gif':['.gif']}[fmt],f'{ident}: extension does not match header')
                if 'dimensions' in i: require([w,hh]==i['dimensions'],f'{ident}: dimensions mismatch')
                if 'ratio' in i:
                    x,y=i['ratio']; require(x>0 and y>0 and w*y==hh*x,f'{ident}: aspect ratio mismatch')
                observations.append({'id':ident,'dimensions':[w,hh],'header_format':fmt,'sha256':h})
            except (ValueError,OSError,struct.error) as e: errors.append(f'{ident}: {e}')
        elif i['kind']!='file': errors.append(f'{ident}: unsupported kind')
        checks=set(i.get('checks',[]))
        if i['kind']=='image': checks.add('independent_image')
        if ordered: checks.update(('source_order','source_fidelity'))
        if i.get('required_text'): checks.add('text_accuracy')
        for check in sorted(checks):
            r=a.get('reviews',{}).get(check,{})
            if r.get('status')=='fail': errors.append(f'{ident}: review failed: {check}')
            elif r.get('status')!='pass' or not isinstance(r.get('evidence'),str) or not r['evidence'].strip(): unknown.append(f'{ident}: review unverified: {check}')
    return {'status':'FAIL' if errors else 'UNVERIFIED' if unknown else 'PASS','errors':errors,'unverified':unknown,'observations':observations,'limitations':'Image headers and review attestations only; no full decode or semantic/visual proof.'}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--contract',required=True); ap.add_argument('--manifest',required=True); ap.add_argument('--output-dir',required=True); a=ap.parse_args()
    try:
        c=json.loads(pathlib.Path(a.contract).read_text(encoding='utf-8')); m=json.loads(pathlib.Path(a.manifest).read_text(encoding='utf-8')); result=validate(c,m,a.output_dir)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
        result={'status':'UNVERIFIED','errors':[f'invalid inputs: {e}']}
    print(json.dumps(result,ensure_ascii=False,indent=2)); return {'PASS':0,'FAIL':1,'UNVERIFIED':2}[result['status']]
if __name__=='__main__': sys.exit(main())
