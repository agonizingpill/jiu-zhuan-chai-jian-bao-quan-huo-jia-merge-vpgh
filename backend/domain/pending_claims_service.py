from domain.origin_claims_service import *  # noqa: F401,F403
from domain.origin_claims_service import pending_pile, register_lost_stack

register_pending_claim = register_lost_stack
pile_summary = pending_pile
