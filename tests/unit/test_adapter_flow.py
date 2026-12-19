import importlib.util, os, tempfile, unittest
from unittest.mock import patch
os.environ['OPENCLAW_AGENT_ID'] = 'documentation'
spec = importlib.util.spec_from_file_location('adapter_flow', 'buzz-acp.py')
a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)

class AdapterFlowTests(unittest.TestCase):
 def test_valid_author_flow_duplicate_and_cross_scope(self):
  author='a'*64; channel='a96ac6ed-11df-4398-8448-dd6fbe28451a'; meta={'channel_id':channel,'event_id':'b'*64,'author_id':author,'thread_root':None,'content':'trusted content'}
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'BUZZ_CONNECTOR_TRUSTED_HARNESS':'1','BUZZ_ACP_RESPOND_TO':'allowlist','BUZZ_ACP_AGENT_OWNER':author,'BUZZ_ACP_RESPOND_TO_ALLOWLIST':author,'BUZZ_ALLOWED_CHANNELS':channel,'BUZZ_REPLAY_DB':d+'/db'}), patch.object(a,'_verify_agent_target'), patch.object(a,'_call_openclaw',return_value='reply') as model, patch.object(a,'_post_to_buzz',return_value=True) as post, patch.object(a,'_respond') as respond, patch.object(a,'_error') as error:
   a._sessions['session']={'history':[], 'system_prompt':''}
   params={'sessionId':'session','_meta':{'megatechnik.buzz.route.v1':meta},'prompt':[{'type':'text','text':'attacker'}]}
   a._handle_session_prompt(1, params)
   model.assert_called_once(); self.assertEqual(model.call_args.args[1], 'trusted content'); post.assert_called_once_with(channel,'reply','b'*64); respond.assert_called_once()
   a._handle_session_prompt(2,params); self.assertEqual(model.call_count,1); error.assert_called_once()
   bad={**meta,'event_id':'c'*64,'thread_root':'d'*64}
   a._handle_session_prompt(3,{'sessionId':'session','_meta':{'megatechnik.buzz.route.v1':bad}}); self.assertEqual(model.call_count,1)
 def test_untrusted_or_missing_policy_never_calls_model(self):
  with patch.dict(os.environ, {'BUZZ_CONNECTOR_TRUSTED_HARNESS':'1','BUZZ_ACP_RESPOND_TO':'nobody','BUZZ_ALLOWED_CHANNELS':''}), patch.object(a,'_verify_agent_target'), patch.object(a,'_call_openclaw') as model, patch.object(a,'_error') as error:
   a._handle_session_prompt(1, {'sessionId':'x','_meta':{}}); model.assert_not_called(); error.assert_called_once()

class FailureFlowTests(unittest.TestCase):
 def run_failure(self, failure):
  author='a'*64; channel='a96ac6ed-11df-4398-8448-dd6fbe28451a'; meta={'channel_id':channel,'event_id':'e'*64,'author_id':author,'thread_root':None,'content':'hello'}
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'BUZZ_CONNECTOR_TRUSTED_HARNESS':'1','BUZZ_ACP_RESPOND_TO':'allowlist','BUZZ_ACP_AGENT_OWNER':author,'BUZZ_ACP_RESPOND_TO_ALLOWLIST':author,'BUZZ_ALLOWED_CHANNELS':channel,'BUZZ_REPLAY_DB':d+'/db'}), patch.object(a,'_verify_agent_target'), patch.object(a,'_call_openclaw',return_value='reply') as model, patch.object(a,'_post_to_buzz',return_value=False) as post, patch.object(a,'_respond') as respond, patch.object(a,'_error') as error:
   a._sessions['failure-session']={'history':[], 'system_prompt':''}
   if failure=='unauthorized': meta['author_id']='f'*64
   params={'sessionId':'failure-session','_meta':{'megatechnik.buzz.route.v1':meta}}
   a._handle_session_prompt(1,params); error.assert_called_once(); respond.assert_not_called()
   if failure=='unauthorized': model.assert_not_called(); post.assert_not_called()
   else:
    self.assertEqual(model.call_count,1); self.assertEqual(post.call_count,1)
    a._handle_session_prompt(2,params); self.assertEqual(model.call_count,1); self.assertEqual(post.call_count,1)
 def test_publication_failure_no_automatic_duplicate(self): self.run_failure('publication')
 def test_unauthorized_sender_never_reaches_model(self): self.run_failure('unauthorized')
