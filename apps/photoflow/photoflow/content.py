"""Streaming content checks with explicit stability checks."""

import hashlib

from .ports import ChangedError

# @spec SPEC-002#REQ-002 @spec SPEC-002#REQ-003 @adr ADR-002#DEC-002
BLOCK = 1024 * 1024


# @spec SPEC-002#REQ-001 @adr ADR-002#DEC-001
def stable(fs, path, expected):
    if fs.stat(path) != expected:
        raise ChangedError(f'file changed during processing: {path}')


# @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
def fingerprint(fs, path, expected=None):
    before = fs.stat(path)
    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    if expected is not None and before != expected:
        raise ChangedError(f'file changed during processing: {path}')
    full = hashlib.sha256()
    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    with fs.open_binary(path) as stream:
        # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-002
        prefix = stream.read(1024)
        full.update(prefix)
        # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-002
        while block := stream.read(BLOCK):
            full.update(block)
    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    stable(fs, path, before)
    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-002
    return full.hexdigest(), hashlib.sha256(prefix).hexdigest()


# @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
def same_bytes(fs, left, right):
    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    before_left, before_right = fs.stat(left), fs.stat(right)
    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    with fs.open_binary(left) as a, fs.open_binary(right) as b:
        # @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
        while True:
            a_block, b_block = a.read(BLOCK), b.read(BLOCK)
            result = a_block == b_block
            if not result or not a_block:
                break
    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    stable(fs, left, before_left)
    stable(fs, right, before_right)
    # @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    return result
