import unittest
from routing_metadata import validate_route

class RouteTests(unittest.TestCase):
    def setUp(self):
        self.author = 'a' * 64
        self.route = {'channel_id': 'a96ac6ed-11df-4398-8448-dd6fbe28451a', 'event_id': 'b'*64, 'author_id': self.author, 'thread_root': None}
    def test_valid(self):
        self.assertEqual(validate_route(self.route, {self.author}).event_id, 'b'*64)
    def test_unauthorized(self):
        with self.assertRaises(ValueError): validate_route(self.route, set())
    def test_rejects_bad_fields(self):
        for change in ({'channel_id': 'bad'}, {'event_id': 'b'*63}, {'thread_root': 'x'*64}, {'author_id': None}, {'extra': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_route({**self.route, **change}, {self.author})
    def test_rejects_missing(self):
        with self.assertRaises(ValueError): validate_route({}, {self.author})

class BatchPolicyTests(unittest.TestCase):
    def setUp(self):
        self.author = 'a'*64
        self.channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        self.event = {'event_id': 'b'*64, 'author_id': self.author}
        self.batch = {'channel_id': self.channel, 'thread_root': None, 'events': [self.event], 'cancelled_events': []}
    def validate(self, batch, authors=None, channels=None):
        from routing_metadata import validate_single_event_batch
        return validate_single_event_batch(batch, {self.author} if authors is None else authors, {self.channel} if channels is None else channels)
    def test_valid_single_event(self):
        self.assertEqual(self.validate(self.batch).event_id, 'b'*64)
    def test_mixed_authors_or_multiple_events_rejected(self):
        for events in ([], [self.event, self.event], [self.event, {'event_id': 'c'*64, 'author_id': 'd'*64}]):
            with self.subTest(events=events), self.assertRaises(ValueError): self.validate({**self.batch, 'events': events})
    def test_cancelled_batch_rejected(self):
        with self.assertRaises(ValueError): self.validate({**self.batch, 'cancelled_events': [self.event]})
    def test_channel_and_author_policy(self):
        with self.assertRaises(ValueError): self.validate(self.batch, channels=set())
        with self.assertRaises(ValueError): self.validate(self.batch, authors=set())
    def test_extra_metadata_rejected(self):
        with self.assertRaises(ValueError): self.validate({**self.batch, 'untrusted': True})

class HarnessPayloadTests(unittest.TestCase):
    def test_validate_separate_signed_content_and_permissions(self):
        from routing_metadata import validate_harness_payload
        author = 'a' * 64
        channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        payload = {'channel_id': channel, 'event_id': 'b'*64, 'author_id': author, 'thread_root': None, 'content': 'hello'}
        route, content = validate_harness_payload(payload, {author}, {channel})
        self.assertEqual((route.channel_id, content), (channel, 'hello'))
        for bad in ({**payload, 'content': ''}, {**payload, 'content': 'a'*524289}, {**payload, 'content': None}, {**payload, 'extra': 1}):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                validate_harness_payload(bad, {author}, {channel})
        with self.assertRaises(ValueError): validate_harness_payload(payload, set(), {channel})
        with self.assertRaises(ValueError): validate_harness_payload(payload, {author}, set())

class AccessPolicyConfigTests(unittest.TestCase):
    def test_explicit_and_fail_closed_configuration(self):
        from routing_metadata import parse_access_policy
        channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        owner, member = 'a'*64, 'b'*64
        mode, authors, channels = parse_access_policy('allowlist', owner, [member], [channel])
        self.assertEqual((mode, authors, channels), ('allowlist', {owner, member}, {channel}))
        for args in [('allowlist', owner, [], [channel]), ('owner-only', '', [], [channel]), ('anyone', '', [], []), ('bad', owner, [], [channel]), ('allowlist', owner, ['bad'], [channel])]:
            with self.subTest(args=args), self.assertRaises(ValueError): parse_access_policy(*args)
