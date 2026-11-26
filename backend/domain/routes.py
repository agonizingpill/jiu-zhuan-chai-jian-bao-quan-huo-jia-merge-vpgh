from domain.demolitions_api import router as demolitions
from domain.brick_stacks_api import router as brick_stacks
from domain.rack_candidates_api import router as rack_candidates
from domain.rack_merges_api import router as rack_merges
from domain.origin_claims_api import router as origin_claims

routers = (demolitions, brick_stacks, rack_candidates, rack_merges)

# 同一套待认领/入账流程保留业务别名，方便堆场、掉签本和认领台入口复用。
origin_claim_prefixes = (
    '/origin_claims',
    '/origin-claims',
    '/claims',
    '/pending_claims',
    '/pending-claims',
    '/lost_tags',
    '/lost-tags',
    '/lost_stacks',
    '/lost-stacks',
    '/unlabeled_stacks',
    '/unlabeled-stacks',
    '/unidentified_stacks',
    '/unidentified-stacks',
    '/unknown_stacks',
    '/tagless_stacks',
    '/tagless-stacks',
    '/lost_origins',
    '/lost-origins',
    '/origin_tags',
    '/origin-tags',
    '/stack_origins',
    '/stack-origins',
    '/yard',
    '/stack_yard',
    '/stack-yard',
)


def install_routes(app):
    for router in routers:
        app.include_router(router)
    for prefix in origin_claim_prefixes:
        app.include_router(origin_claims, prefix=prefix)
