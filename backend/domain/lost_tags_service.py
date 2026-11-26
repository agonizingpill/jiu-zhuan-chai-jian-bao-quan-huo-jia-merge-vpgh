from domain.origin_claims_service import *  # noqa: F401,F403
from domain.origin_claims_service import (  # noqa: F401
    classify_stack_origin,
    post_claim,
    recover_tag,
    register_lost_stack,
    suggest_origin,
)

register_tagless_stack = register_lost_stack
register_dropped_tag_stack = register_lost_stack
claim_lost_stack = recover_tag
post_lost_stack = post_claim
