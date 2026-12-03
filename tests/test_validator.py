import copy, hashlib, importlib.util, pathlib, struct, tempfile, unittest, zlib
spec=importlib.util.spec_from_file_location('validate',pathlib.Path(__file__).resolve().parents[1]/'scripts'/'validate.py'); v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
def png(w,h,color):
    def chunk(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes(color)*w)*h))+chunk(b'IEND',b'')
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.root=pathlib.Path(self.t.name); self.c={'count':9,'ordered_source':True,'source_text':'123456789','items':[]}; self.m={'items':[]}
        for n in range(9):
            id=str(n+1).zfill(2); name=id+'.png'; data=png(3,4,(n,0,0)); (self.root/name).write_bytes(data)
            self.c['items'].append({'id':id,'path':name,'kind':'image','ratio':[3,4],'source_span':[n,n+1]})
            self.m['items'].append({'id':id,'path':name,'sha256':hashlib.sha256(data).hexdigest(),'reviews':{k:{'status':'pass','evidence':'synthetic fixture attestation'} for k in ['independent_image','source_fidelity','source_order']}})
    def result(self): return v.validate(self.c,self.m,self.root)['status']
    def update(self,n,data):
        (self.root/self.m['items'][n]['path']).write_bytes(data); self.m['items'][n]['sha256']=hashlib.sha256(data).hexdigest()
    def test_valid_nine(self): self.assertEqual(self.result(),'PASS')
    def test_single_collage_instead_of_nine(self):
        for i in self.c['items'][1:]: (self.root/i['path']).unlink()
        self.m['items']=self.m['items'][:1]; self.assertEqual(self.result(),'FAIL')
    def test_collage_among_nine_review_fail(self): self.m['items'][2]['reviews']['independent_image']['status']='fail'; self.assertEqual(self.result(),'FAIL')
    def test_swapped_order(self): self.m['items'][0],self.m['items'][1]=self.m['items'][1],self.m['items'][0]; self.assertEqual(self.result(),'FAIL')
    def test_swapped_source_spans(self): self.c['items'][0]['source_span']=[2,3]; self.assertEqual(self.result(),'FAIL')
    def test_wrong_semantics_review(self): self.m['items'][1]['reviews']['source_fidelity']['status']='fail'; self.assertEqual(self.result(),'FAIL')
    def test_missing_review(self): del self.m['items'][0]['reviews']['source_order']; self.assertEqual(self.result(),'UNVERIFIED')
    def test_empty_review_evidence(self): self.m['items'][0]['reviews']['source_order']['evidence']=' '; self.assertEqual(self.result(),'UNVERIFIED')
    def test_wrong_ratio(self): self.update(0,png(4,3,(1,2,3))); self.assertEqual(self.result(),'FAIL')
    def test_extra_file(self): (self.root/'extra.txt').write_text('x'); self.assertEqual(self.result(),'FAIL')
    def test_empty(self): self.update(0,b''); self.assertEqual(self.result(),'FAIL')
    def test_duplicate(self): self.update(1,(self.root/'01.png').read_bytes()); self.assertEqual(self.result(),'FAIL')
    def test_protected_revision(self): self.c['items'][0]['protected_sha256']=self.m['items'][0]['sha256']; self.update(0,png(3,4,(255,0,0))); self.assertEqual(self.result(),'FAIL')
    def test_hash_mismatch(self): self.m['items'][0]['sha256']='wrong'; self.assertEqual(self.result(),'FAIL')
    def test_fake_image(self): self.update(0,b'not an image'); self.assertEqual(self.result(),'FAIL')
    def test_path_escape(self): self.c['items'][0]['path']='../outside.png'; self.m['items'][0]['path']='../outside.png'; self.assertEqual(self.result(),'FAIL')
    def test_wrong_exact_dimensions(self): self.c['items'][0]['dimensions']=[1080,1440]; self.assertEqual(self.result(),'FAIL')
    def test_required_text_unverified(self): self.c['items'][0]['required_text']='原文'; self.assertEqual(self.result(),'UNVERIFIED')
if __name__=='__main__': unittest.main()
