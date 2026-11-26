from domain.origin_claims_service import *  # noqa: F401,F403
from domain.origin_claims_service import (  # noqa: F401
    account_claim,
    list_claims,
    pending_pile,
    post_claim,
    recover_tag,
    register_lost_stack,
)

create_claim = register_lost_stack
confirm_recovered_tag = recover_tag
settle_claim = account_claim
