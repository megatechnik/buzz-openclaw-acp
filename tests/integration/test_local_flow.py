import http.server, json, os, subprocess, sys, tempfile, threading, unittest

class Gateway(http.server.BaseHTTPRequestHandler):
 requests=[]
 def do_GET(self):
  self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(b'{"data":[{"id":"openclaw/test-agent"}]}')
 def do_POST(self):
  length=int(self.headers['Content-Length']); body=json.loads(self.rfile.read(length)); self.requests.append((body,dict(self.headers)))
  self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
  self.wfile.write(b'data: {"choices":[{"delta":{"content":"test reply"}}]}\n\ndata: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
 def log_message(self,*a): pass

class LocalFlow(unittest.TestCase):
 def test_valid_author_response_and_duplicate(self):
  with tempfile.TemporaryDirectory() as d:
   cli=os.path.join(d,'buzz'); sent=os.path.join(d,'sent')
   with open(cli,'w') as f: f.write('#!/bin/sh\ncat > "$TEST_SENT"\n')
   os.chmod(cli,0o700)
   srv=http.server.HTTPServer(('127.0.0.1',0),Gateway); thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start(); Gateway.requests=[]
   author='a'*64; channel='a96ac6ed-11df-4398-8448-dd6fbe28451a'; meta={'channel_id':channel,'event_id':'b'*64,'author_id':author,'thread_root':None,'content':'hello'}
   env={**os.environ,'OPENCLAW_AGENT_ID':'test-agent','OPENCLAW_URL':f'http://127.0.0.1:{srv.server_port}','BUZZ_CONNECTOR_TRUSTED_HARNESS':'1','BUZZ_ACP_RESPOND_TO':'allowlist','BUZZ_ACP_AGENT_OWNER':author,'BUZZ_ACP_RESPOND_TO_ALLOWLIST':author,'BUZZ_ALLOWED_CHANNELS':channel,'BUZZ_REPLAY_DB':d+'/db','BUZZ_CLI':cli,'TEST_SENT':sent}
   p=subprocess.Popen([sys.executable,'-u','buzz-acp.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
   def request(id,method,params):
    p.stdin.write(json.dumps({'jsonrpc':'2.0','id':id,'method':method,'params':params})+'\n');p.stdin.flush()
    while True:
     obj=json.loads(p.stdout.readline())
     if obj.get('id')==id:return obj
   try:
    sid=request(1,'session/new',{})['result']['sessionId']
    params={'sessionId':sid,'_meta':{'megatechnik.buzz.route.v1':meta},'prompt':[{'type':'text','text':'spoofed'}]}
    self.assertEqual(request(2,'session/prompt',params)['result']['stopReason'],'end_turn')
    self.assertIn('error',request(3,'session/prompt',params))
    self.assertEqual(len(Gateway.requests),1);self.assertEqual(Gateway.requests[0][0]['messages'][0]['content'],'hello')
    with open(sent) as f:self.assertEqual(f.read(),'test reply')
   finally:
    p.stdin.close();p.wait(timeout=5);p.stdout.close();p.stderr.close();srv.shutdown();srv.server_close();thread.join()
