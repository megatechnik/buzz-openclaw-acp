"""Validation for the experimental trusted-harness metadata extension.

The adapter invokes this validator, but it does not authenticate the transport.
Only a directly spawned, trusted harness may supply metadata; deployment must
not rely on validation alone to establish provenance.
"""
import re
import uuid
from dataclasses import dataclass

_HEX = re.compile(r"[0-9a-f]{64}\Z")

@dataclass(frozen=True)
class Route:
    channel_id: str
    event_id: str
    author_id: str
    thread_root: str | None


def validate_route(value, allowed_authors):
    """Reject absent, ambiguous, malformed or unauthorized routing data.

    The author allowlist must be independently configured and is never read
    from the incoming request. Validation alone does not establish provenance.
    """
    if not isinstance(value, dict):
        raise ValueError('missing route')
    required = {'channel_id', 'event_id', 'author_id', 'thread_root'}
    if set(value) != required:
        raise ValueError('invalid route fields')
    channel = value['channel_id']
    if not isinstance(channel, str):
        raise ValueError('invalid channel')
    try:
        if str(uuid.UUID(channel)) != channel:
            raise ValueError('noncanonical channel')
    except (ValueError, AttributeError) as exc:
        raise ValueError('invalid channel') from exc
    for key in ('event_id', 'author_id'):
        if not isinstance(value[key], str) or not _HEX.fullmatch(value[key]):
            raise ValueError('invalid identity or event')
    root = value['thread_root']
    if root is not None and (not isinstance(root, str) or not _HEX.fullmatch(root)):
        raise ValueError('invalid thread root')
    if value['author_id'] not in allowed_authors:
        raise ValueError('unauthorized author')
    return Route(channel, value['event_id'], value['author_id'], root)


def validate_single_event_batch(batch, allowed_authors, allowed_channels):
    """Conservative precondition for the proposed direct-child harness contract.

    This only validates structure and policy; caller must establish provenance.
    Reject cancelled/merged and multi-event turns rather than choosing an author.
    """
    if not isinstance(batch, dict) or set(batch) != {'channel_id', 'thread_root', 'events', 'cancelled_events'}:
        raise ValueError('invalid batch fields')
    if batch['cancelled_events'] != [] or not isinstance(batch['events'], list) or len(batch['events']) != 1:
        raise ValueError('ambiguous batch')
    event = batch['events'][0]
    if not isinstance(event, dict) or set(event) != {'event_id', 'author_id'}:
        raise ValueError('invalid event fields')
    route = validate_route({'channel_id': batch['channel_id'], 'thread_root': batch['thread_root'], **event}, allowed_authors)
    if route.channel_id not in allowed_channels:
        raise ValueError('unauthorized channel')
    return route


def validate_harness_payload(value, allowed_authors, allowed_channels):
    """Validate opt-in harness metadata; caller must authenticate its source."""
    if not isinstance(value, dict) or set(value) != {'channel_id', 'event_id', 'author_id', 'thread_root', 'content'}:
        raise ValueError('invalid harness payload')
    content = value['content']
    if not isinstance(content, str) or not content.strip() or len(content.encode('utf-8')) > 524288:
        raise ValueError('invalid message content')
    route = validate_route({k: value[k] for k in ('channel_id', 'event_id', 'author_id', 'thread_root')}, allowed_authors)
    if route.channel_id not in allowed_channels:
        raise ValueError('unauthorized channel')
    return route, content


def parse_access_policy(mode, owner, allowlist, channels):
    """Parse locally configured public identities and channel IDs; fail closed."""
    if mode not in {'owner-only', 'allowlist', 'anyone', 'nobody'}:
        raise ValueError('invalid access mode')
    def key(value):
        if not isinstance(value, str) or not _HEX.fullmatch(value):
            raise ValueError('invalid public key')
        return value
    author_set = set()
    if mode in {'owner-only', 'allowlist'}:
        author_set.add(key(owner))
    if mode == 'allowlist':
        if not allowlist:
            raise ValueError('allowlist must not be empty')
        author_set.update(key(value) for value in allowlist)
    channel_set = set()
    for value in channels:
        if not isinstance(value, str):
            raise ValueError('invalid channel')
        try:
            if str(uuid.UUID(value)) != value:
                raise ValueError('noncanonical channel')
        except (ValueError, AttributeError) as exc:
            raise ValueError('invalid channel') from exc
        channel_set.add(value)
    if not channel_set:
        raise ValueError('at least one channel required')
    return mode, frozenset(author_set), frozenset(channel_set)
