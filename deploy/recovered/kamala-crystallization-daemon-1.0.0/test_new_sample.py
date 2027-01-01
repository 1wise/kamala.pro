import argparse
import importlib.machinery, importlib.util
import json, os, pathlib, sqlite3, subprocess, sys, tempfile, threading, unittest
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from unittest.mock import patch
from PIL import Image
HERE=pathlib.Path(__file__).parent
loader=importlib.machinery.SourceFileLoader('sample',str(HERE/'kamala-nueva-muestra'))
spec=importlib.util.spec_from_loader(loader.name,loader)
m=importlib.util.module_from_spec(spec);loader.exec_module(m)
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.root=pathlib.Path(self.t.name)
        self.state=self.root/'state'; self.state.mkdir()
        self.config=self.root/'config.json'; self.public=self.root/'state.json'; self.backups=self.root/'backup'
        im=Image.new('L',(100,100),127); buf=BytesIO();im.save(buf,format='JPEG'); data=buf.getvalue()
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200);self.send_header('Content-Type','image/jpeg');self.send_header('Content-Length',str(len(data)));self.end_headers(); self.wfile.write(data)
            def log_message(self,*args):pass
        self.server=HTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        cfg={'source':f'http://127.0.0.1:{self.server.server_port}/','sample_id':'OLD','material':'test','condition_code':'A','phase':0,'roi':[0,0,100,100],'north_deg':15,'mirrored':False}
        self.config.write_text(json.dumps(cfg))
        self.capture(self.state,self.config,True);self.capture(self.state,self.config,False)
        self.public.write_bytes((self.state/'state.json').read_bytes()); (self.state/'state.json').unlink()
        self.public.with_suffix('.json.bak').write_bytes(b'previous public backup')
        self.original={p:p.read_bytes() for p in [self.config,self.public,self.public.with_suffix('.json.bak'),self.state/'reference.png',self.state/'history.sqlite3',self.state/'latest.jpg']}
        self.cmds=[]
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.t.cleanup()
    def capture(self,stage,config,ref):
        subprocess.run([sys.executable,str(HERE/'crystallization_feed.py'),'--config',str(config),'--state-dir',str(stage),'--output',str(stage/'state.json')]+(['--reference'] if ref else []),check=True,env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
    def command(self,*args,**kw):
        self.cmds.append(args); return subprocess.CompletedProcess(args,0,stdout='inactive\n')
    def switch(self,capture=None,phase=0,sample='NEW',same=False,atomic=None):
        a=argparse.Namespace(sample=sample,phase=phase,material=None,condition=None,same_id=same,ready=True)
        with patch.object(m,'run',self.command),patch.object(m,'capture',capture or self.capture),patch.object(m,'restore_labels',lambda paths:None),patch.object(m,'atomic_bytes',atomic or m.atomic_bytes):
            m.switch(a,os.getuid(),os.getgid(),self.config,self.state,self.public,self.backups)
    def assert_unchanged(self):
        for p,v in self.original.items():self.assertEqual(p.read_bytes(),v,p)
        self.assertNotIn(('systemctl','start',m.TIMER),self.cmds)
    def test_success(self):
        self.switch()
        cfg=json.loads(self.config.read_text());self.assertEqual(cfg['north_deg'],15); self.assertEqual(cfg['sample_id'],'NEW')
        rows=json.loads(self.public.read_text())['observations'];self.assertEqual([(r['sample_id'],r['phase']) for r in rows],[('NEW',0)])
        self.assertEqual(m.read_id(self.state/'history.sqlite3',''),'NEW');self.assertFalse(self.public.with_suffix('.json.bak').exists())
        d=next(self.backups.glob('muestra-OLD-*'))
        self.assertEqual((d/'history.sqlite3').read_bytes(),self.original[self.state/'history.sqlite3'])
        self.assertEqual((d/'state.json.bak').read_bytes(),b'previous public backup')
        self.assertIn(('systemctl','start',m.TIMER),self.cmds)
    def test_capture_failure(self):
        def fail(*args):raise RuntimeError('camera offline')
        with self.assertRaises(RuntimeError):self.switch(capture=fail)
        self.assert_unchanged()
    def test_partial_failure(self):
        orig=m.atomic_bytes; failed=[False]
        def fail(data,dest,*args):
            if dest==self.public and not failed[0]:
                failed[0]=True;raise OSError('simulated publication failure')
            return orig(data,dest,*args)
        with self.assertRaises(OSError):self.switch(atomic=fail)
        self.assert_unchanged()
    def test_same_id(self):
        with self.assertRaises(ValueError):self.switch(sample='OLD')
        self.assert_unchanged()
if __name__=='__main__':unittest.main()
