from sqlalchemy import select

from core.queueing import submit, result
from core.records import get, insert, need, scan, update
from domain.demolitions_model import demolitions
from domain.brick_stacks_model import brick_stacks
from domain.rack_candidates_model import rack_candidates
from domain.rack_merges_model import rack_merges
from domain import origin_claims_service


def survey_stack(conn, user, data):
    # 掉了来源签时可以不填 origin：先进入待认领堆，不能按有签垛直接放行。
    origin = getattr(data, 'origin', None)
    if isinstance(data, dict):
        origin = data.get('origin')
    sentinel_origins = {
        '', 'none', 'null', 'unknown', 'lost', 'tag_lost', 'lost_tag',
        'pending', 'unlabeled', 'unidentified', '待认领', '掉签', '来源不详', '无', '未知',
    }
    if isinstance(origin, str) and origin.strip().lower() in sentinel_origins:
        origin = None
    if origin is None:
        return origin_claims_service.register_lost_stack(conn, user, data)

    src=get(conn,demolitions,origin)
    need(src['allowed'],'来源地不在保全范围')
    wet = getattr(data, 'wet', None) if not isinstance(data, dict) else data.get('wet')
    need(
        100 <= data.length <= 500
        and 0 <= data.perforation <= 1
        and wet is not None and 0 <= wet <= 70
        and 1 <= data.pieces <= 250,
        '砖垛实测输入不合法',
    )
    payload = data.model_dump() if hasattr(data, 'model_dump') else dict(data)
    payload = {key: value for key, value in payload.items() if key in brick_stacks.c.keys()}
    return insert(conn,brick_stacks,**payload,weighed=False,merged=False,
                  claim_status='labelled', status='labelled', claimed=True, accounted=True)


def register_lost_stack(conn, user, data):
    return origin_claims_service.register_lost_stack(conn, user, data)


def suggest_origin(conn, user, data):
    return origin_claims_service.suggest_origin(conn, user, data, strict=False)


def classify_origin(conn, user, data):
    return origin_claims_service.classify_stack_origin(conn, user, data)


def recover_tag(conn, user, data):
    return origin_claims_service.recover_tag(conn, user, data)


def post_receipt(conn, user, data):
    return origin_claims_service.post_claim(conn, user, data)


def claim_stack(conn, user, data, idempotency_key=None):
    return origin_claims_service.claim_and_post(conn, user, data, idempotency_key)


def confirm_moisture(conn, user, data):
    row=get(conn,brick_stacks,data.stack,lock=True)
    need(not row['merged'] and 0<=data.wet<=70,'该砖垛已归档或实测越界')
    return update(conn,brick_stacks,data.stack,wet=data.wet,weighed=True)
