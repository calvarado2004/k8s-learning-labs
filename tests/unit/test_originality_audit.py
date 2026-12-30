"""The provenance/branding audit must stay green."""
from __future__ import annotations

from tools import audit_originality


def test_originality_audit_passes():
    assert audit_originality.main() == 0
