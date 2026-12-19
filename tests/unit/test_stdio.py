import json, os, subprocess, sys, unittest

class StdioTests(unittest.TestCase):
 def test_initialize_then_untrusted_request_fails_closed(self):
  env = {**os.environ, 'OPENCLAW_AGENT_ID':'test-agent'}
  env.pop('BUZZ_CONNECTOR_TRUSTED_HARNESS',None)
  proc = subprocess.Popen([sys.executable,'-u','buzz-acp.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
  try:
   proc.stdin.write(json.dumps({'jsonrpc':'2.0','id':1,'method':'initialize','params':{}})+'\n'); proc.stdin.flush()
   initial=json.loads(proc.stdout.readline()); self.assertEqual(initial['id'],1); self.assertIn('result',initial)
   proc.stdin.write(json.dumps({'jsonrpc':'2.0','id':2,'method':'session/prompt','params':{'sessionId':'x','prompt':[{'type':'text','text':'hello'}]}})+'\n'); proc.stdin.flush()
   rejected=json.loads(proc.stdout.readline()); self.assertEqual(rejected['id'],2); self.assertIn('error',rejected)
  finally:
   proc.stdin.close(); proc.wait(timeout=5); proc.stdout.close(); proc.stderr.close()
  self.assertEqual(proc.returncode,0)
