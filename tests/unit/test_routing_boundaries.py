import unittest

from routing_metadata import validate_harness_payload


class RoutingBoundaryTests(unittest.TestCase):
    def test_untrusted_routing_changes_are_rejected(self):
        author = 'a' * 64
        channel = 'a96ac6ed-11df-4398-8448-dd6fbe28451a'
        base = {'channel_id': channel, 'event_id': 'b' * 64,
                'author_id': author, 'thread_root': None, 'content': 'hello'}
        cases = [
            {'channel_id': 'b96ac6ed-11df-4398-8448-dd6fbe28451a'},
            {'channel_id': channel.upper()},
            {'author_id': 'c' * 64},
            {'event_id': 'b' * 63 + '\n'},
            {'thread_root': 'd' * 63 + '\n'},
            {'content': '\n\t '},
        ]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_harness_payload({**base, **change}, {author}, {channel})
