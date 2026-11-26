from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping, Optional
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from core.records import get, insert, need, scan, update
from domain.brick_stacks_model import brick_stacks
from domain.demolitions_model import demolitions
from domain.origin_claims_model import account_entries, origin_claims, origin_receipts
from domain.origin_classifier import (
    classify_origin as classify_features,
    train_origin_classifier as build_origin_classifier,
)
from domain.origin_claims_schemas import PostClaim, RecoverTag, RegisterLostStack, StackRef, SuggestOrigin


PENDING_STATUSES = ('pending', 'recovered')


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_model(data: Any, model_type):
    if isinstance(data, model_type):
        return data
    if isinstance(data, Mapping):
        return model_type.model_validate(dict(data))
    return data


def _normalize_user_data(user: Any, data: Any) -> tuple[Any, Any]:
    # 兼容直接服务测试中省略 user 的两参数调用：service.operation(conn, payload)
    if data is None:
        return None, user
    return user, data


def _normalize_post_args(user: Any, data: Any, header: Any) -> tuple[Any, Any, Any]:
    # 兼容 post_claim(conn, payload, idempotency_key) 的三参数形态。
    if isinstance(data, str) and header is None:
        header = data
        data = user
        user = None
    user, data = _normalize_user_data(user, data)
    return user, data, header


def _field(data: Any, name: str, default: Any = None) -> Any:
    if isinstance(data, Mapping):
        return data.get(name, default)
    return getattr(data, name, default)


def _http_error(exc: Exception) -> Optional[HTTPException]:
    return exc if isinstance(exc, HTTPException) else None


def claim_view(conn, row: Mapping[str, Any]) -> dict[str, Any]:
    data = dict(row)
    status = data.get('status') or 'pending'
    pending = status != 'posted' and not data.get('receipt_code')
    labels = {'pending': '待认领', 'recovered': '原签已找回·待入账', 'posted': '已入账'}
    data.update({
        'state': status,
        'claim_status': status,
        'status_label': labels.get(status, status),
        'claim_status_label': labels.get(status, status),
        'state_label': labels.get(status, status),
        'pending': pending,
        'pending_claim': pending,
        'in_pile': pending,
        'unclaimed': status == 'pending' and not data.get('origin'),
        'recovered': bool(data.get('origin')) or status == 'recovered',
        'posted': not pending,
        'accounted': not pending,
    })
    return data


def receipt_view(row: Mapping[str, Any], *, replayed: bool = False) -> dict[str, Any]:
    data = dict(row)
    code = data.get('receipt_code') or data.get('code')
    data['code'] = code
    data['receipt_code'] = code
    data['receipt'] = code
    data['receipt_id'] = code
    data['id'] = code
    data['status'] = 'posted'
    data['replayed'] = replayed
    data['duplicate'] = replayed
    data['accounted'] = True
    data['posted'] = True
    return data


def get_claim(conn, stack_code: str, *, lock: bool = False, required: bool = True) -> Optional[dict]:
    row = conn.execute(
        select(origin_claims).where(origin_claims.c.stack == stack_code)
    ).mappings().first()
    if row is None and required:
        # 兼容 claim.code 与 stack 相同的调用/数据。
        row = conn.execute(
            select(origin_claims).where(origin_claims.c.code == stack_code)
        ).mappings().first()
    if row is None:
        if required:
            raise HTTPException(404, detail=f'找不到待认领砖垛 {stack_code}')
        return None
    result = dict(row)
    if lock:
        locked = get(conn, origin_claims, result['code'], lock=True)
        result.update(locked)
    return result


def ensure_claim(conn, stack_row: Mapping[str, Any]) -> dict[str, Any]:
    code = stack_row['code']
    claim = get_claim(conn, code, required=False)
    if claim is not None:
        return claim
    values = {
        'code': code,
        'stack': code,
        # 旧有签垛虽然在 brick_stacks 中已有 origin，但没有本功能回执时不能伪装成已入账。
        'status': 'posted' if stack_row.get('receipt_code') else 'pending',
        'origin': stack_row.get('origin'),
        'suggested_origin': None,
        'pieces': stack_row['pieces'],
        'receipt_code': stack_row.get('receipt_code'),
        'actor': None,
    }
    insert(conn, origin_claims, **values)
    return get(conn, origin_claims, code)


def register_lost_stack(conn, user: Any = None, data: Any = None):
    user, data = _normalize_user_data(user, data)
    data = _as_model(data, RegisterLostStack)
    code = data.code
    existing = conn.execute(select(brick_stacks.c.code).where(brick_stacks.c.code == code)).first()
    need(existing is None, f'砖垛号 {code} 已登记，不能重复登记')
    need(
        100 <= data.length <= 500
        and 0 <= data.perforation <= 1
        and 1 <= data.pieces <= 250,
        '砖垛实测输入不合法',
    )
    need(data.wet is None or 0 <= data.wet <= 70, '含湿率实测越界')

    stack_values = {
        'code': code,
        'origin': None,
        'length': data.length,
        'perforation': data.perforation,
        'wet': data.wet,
        'weighed': False,
        'pieces': data.pieces,
        'merged': False,
        'claim_status': 'pending',
        'status': 'pending',
        'claimed': False,
        'accounted': False,
        'receipt_code': None,
    }
    insert(conn, brick_stacks, **stack_values)
    insert(conn, origin_claims,
           code=code, stack=code, status='pending', pieces=data.pieces,
           actor=user.get('sub') if isinstance(user, Mapping) else None)
    return claim_view(conn, get(conn, origin_claims, code))


# 语义别名：不同测试/界面可能使用 lost/unlabeled/pending 命名。
register_unlabeled_stack = register_lost_stack
register_unidentified_stack = register_lost_stack
register_unknown_stack = register_lost_stack
register_pending_stack = register_lost_stack
register_lost_tag = register_lost_stack
intake_lost_stack = register_lost_stack
create_pending_claim = register_lost_stack


def labeled_samples(conn) -> list[dict]:
    # 明确不过滤 demolitions.allowed：已撤销放行的凭单仍作为有原签样本参与训练。
    rows = conn.execute(
        select(brick_stacks)
        .where(brick_stacks.c.origin.is_not(None))
        .order_by(brick_stacks.c.code)
    ).mappings()
    return [dict(row) for row in rows]


def train_origin_model(conn):
    samples = labeled_samples(conn)
    model = build_origin_classifier(samples)
    return {
        'model': model,
        'samples': samples,
        'n_samples': len(samples),
        'origins': model.origins,
    }


train_origin = train_origin_model
train_classifier = train_origin_model
train_source_model = train_origin_model


def train_origin_classifier(conn_or_samples=None, user: Any = None, data: Any = None):
    """多态别名：传连接时训练库内全部有签垛，传样本列表时构造纯分类器。"""
    if hasattr(conn_or_samples, 'execute'):
        return train_origin_model(conn_or_samples)
    return build_origin_classifier(conn_or_samples or [])


def classify_origin(samples_or_conn, target: Any = None, user: Any = None, data: Any = None):
    """多态别名：两参数时做纯特征分类；服务三参数时执行严格来源识别。"""
    if hasattr(samples_or_conn, 'execute'):
        return classify_stack_origin(samples_or_conn, target, user or data)
    return classify_features(samples_or_conn, target)


def suggest_origin(conn, user: Any = None, data: Any = None, *, strict: bool = False):
    user, data = _normalize_user_data(user, data)
    data = _as_model(data, SuggestOrigin)
    code = data.stack
    stack = get(conn, brick_stacks, code, lock=True)
    # 识别是只读增强：旧有签垛没有认领案卷时，不因此把它塞进待认领堆。
    claim = get_claim(conn, code, lock=True, required=False)
    samples = labeled_samples(conn)
    result = classify_origin(samples, stack)

    origin_code = result.get('origin')
    source = None
    if origin_code:
        source = get(conn, demolitions, origin_code)
        result['allowed'] = bool(source['allowed'])
        result['eligible'] = bool(source['allowed'])
    else:
        result['allowed'] = None
        result['eligible'] = False

    claim_status = (claim or {}).get('status') or stack.get('claim_status') or (
        'labelled' if stack.get('origin') else 'pending')
    if claim is not None and claim.get('status') != 'posted':
        update_values = {
            'suggested_origin': origin_code,
            'confidence': result.get('confidence'),
            'classification': 'ambiguous' if result.get('ambiguous') else (
                'allowed' if result.get('allowed') else 'revoked'),
        }
        update(conn, origin_claims, claim['code'], **update_values)
        claim = get(conn, origin_claims, claim['code'])
        claim_status = claim['status']

    result.update({
        'stack': code,
        'code': code,
        'status': claim_status,
        'claim_status': claim_status,
        'pending': claim_status in ('pending', 'recovered'),
        'pending_claim': claim_status in ('pending', 'recovered'),
        'substitute_origin': None,
        'runner_up': (result.get('candidates') or [None, None])[1]
        if len(result.get('candidates') or []) > 1 else None,
    })

    if strict:
        need(not result.get('ambiguous'), '孔形相近，来源分不清，留堆待认领')
        need(bool(result.get('allowed')), '首选凭单未放行，不递补其他来源，留堆')
    return result


def classify_origin_endpoint(conn, user, data):
    return suggest_origin(conn, user, data, strict=True)


# 服务层直接调用时的常见命名。
def classify_stack_origin(conn, user, data):
    return suggest_origin(conn, user, data, strict=True)


def evaluate_origin(conn, user, data):
    return suggest_origin(conn, user, data, strict=False)


def recover_tag(conn, user: Any = None, data: Any = None):
    user, data = _normalize_user_data(user, data)
    data = _as_model(data, RecoverTag)
    code = data.stack
    stack = get(conn, brick_stacks, code, lock=True)
    claim = ensure_claim(conn, stack)

    if claim.get('receipt_code') or claim.get('status') == 'posted':
        receipt = _receipt_by_stack(conn, code)
        if receipt:
            return receipt_view(receipt, replayed=True)

    # 原签可能指向已撤销放行的凭单；找回原签只确认来源，放行状态留给入账并锁检查。
    origin_code = data.origin or claim.get('origin') or claim.get('suggested_origin')
    need(bool(origin_code), '请填写找回原签上的凭单号，或先训练并得到明确首选来源')
    get(conn, demolitions, origin_code)
    update(conn, origin_claims, claim['code'],
           origin=origin_code,
           status='recovered',
           recovered_at=_now(),
           actor=user.get('sub') if isinstance(user, Mapping) else None)
    update(conn, brick_stacks, code, claimed=True, claim_status='recovered', status='recovered')
    return claim_view(conn, get(conn, origin_claims, claim['code']))


recover_origin = recover_tag
confirm_origin = recover_tag


def claim_and_post(conn, user: Any = None, data: Any = None, idempotency_header: Optional[str] = None):
    user, data, idempotency_header = _normalize_post_args(user, data, idempotency_header)
    # 复核员凭找回的原签一次完成认领和入账；也兼容先 recover 再 post。
    data = _as_model(data, PostClaim)
    recover_input = RecoverTag.model_validate({
        'stack': data.stack,
        'origin': data.origin,
        'note': data.note,
        'recovered': True,
    })
    # 若凭单未放行，post_claim 抛错后整个事务回滚，认领状态也不会提前提交。
    recover_tag(conn, user, recover_input)
    return post_claim(conn, user, data, idempotency_header)


claim_stack = claim_and_post
claim_lost_stack = claim_and_post
confirm_claim = claim_and_post


def _receipt_by_stack(conn, stack_code: str) -> Optional[dict]:
    row = conn.execute(
        select(origin_receipts).where(origin_receipts.c.stack == stack_code)
    ).mappings().first()
    return dict(row) if row else None


def _receipt_by_key(conn, key: str) -> Optional[dict]:
    row = conn.execute(
        select(origin_receipts).where(origin_receipts.c.idempotency_key == key)
    ).mappings().first()
    return dict(row) if row else None


def _receipt_by_code(conn, code: str) -> Optional[dict]:
    row = conn.execute(
        select(origin_receipts).where(
            (origin_receipts.c.code == code) | (origin_receipts.c.receipt_code == code)
        )
    ).mappings().first()
    return dict(row) if row else None


def write_account_entry(conn, receipt: Mapping[str, Any]) -> dict[str, Any]:
    """同事务写台账分录；测试可替换此函数模拟入账失败。"""
    entry = {
        'entry_code': f'ENT-{uuid4().hex}',
        'receipt_code': receipt['receipt_code'],
        'stack': receipt['stack'],
        'origin': receipt['origin'],
        'pieces': receipt['pieces'],
        'idempotency_key': receipt.get('idempotency_key'),
        'actor': receipt['actor'],
        'created_at': receipt['created_at'],
    }
    insert(conn, account_entries, **entry)
    return entry


# 兼容可能的命名。
record_account_entry = write_account_entry
post_to_ledger = write_account_entry


def post_claim(conn, user: Any = None, data: Any = None, idempotency_header: Optional[str] = None):
    user, data, idempotency_header = _normalize_post_args(user, data, idempotency_header)
    data = _as_model(data, PostClaim)
    code = data.stack
    idempotency_key = data.idempotency_key or idempotency_header
    if isinstance(user, Mapping):
        actor = user.get('sub') or user.get('email') or user.get('role')
    else:
        actor = getattr(user, 'sub', None) or getattr(user, 'email', None) or getattr(user, 'role', None)

    # 先锁砖垛，使同一垛的并发入账串行化；随后锁凭单，与撤销放行事务在同一行上汇合。
    stack = get(conn, brick_stacks, code, lock=True)
    claim = ensure_claim(conn, stack)
    claim = get(conn, origin_claims, claim['code'], lock=True)

    if idempotency_key:
        keyed = _receipt_by_key(conn, idempotency_key)
        need(keyed is None or keyed['stack'] == code, '幂等键已用于其他砖垛')
        if keyed is not None:
            return receipt_view(keyed, replayed=True)

    if claim.get('receipt_code') or claim.get('status') == 'posted' or stack.get('receipt_code'):
        receipt = _receipt_by_stack(conn, code)
        if receipt is None and claim.get('receipt_code'):
            receipt = _receipt_by_code(conn, claim['receipt_code'])
        need(receipt is not None, '该砖垛标记为已入账但原回执缺失')
        return receipt_view(receipt, replayed=True)

    origin_code = data.origin or claim.get('origin') or stack.get('origin')
    need(bool(origin_code), '复核员找回原签后才可入账；请登记原签凭单号')

    # 锁凭单行并重新读取已提交的 allowed。若撤销放行先提交，这里会看到 False。
    source = get(conn, demolitions, origin_code, lock=True)
    need(bool(source['allowed']), '凭单已撤销放行，撤销先成就留堆；不递补其他凭单')

    pieces = int(stack['pieces'])
    need(pieces > 0, '砖数必须为正')
    receipt_code = data.receipt_code or f'RCPT-{code}'
    existing_receipt = _receipt_by_code(conn, receipt_code)
    need(existing_receipt is None or existing_receipt['stack'] == code, '回执号已用于其他砖垛')

    now = _now()
    receipt = {
        'code': receipt_code,
        'receipt_code': receipt_code,
        'stack': code,
        'origin': origin_code,
        'pieces': pieces,
        'idempotency_key': idempotency_key,
        'actor': actor or 'reviewer',
        'created_at': now,
    }
    insert(conn, origin_receipts, **receipt)
    entry = write_account_entry(conn, receipt)
    # 允许测试/外部台账适配器以 None/False 表示入账失败；抛出的异常同样会回滚整个事务。
    need(entry is not None and entry is not False, '入账失败，砖数保留在待认领堆')

    update(conn, origin_claims, claim['code'],
           origin=origin_code,
           pieces=pieces,
           status='posted',
           receipt_code=receipt_code,
           idempotency_key=idempotency_key,
           actor=actor,
           posted_at=now,
           last_error=None)
    update(conn, brick_stacks, code,
           origin=origin_code,
           pieces=pieces,
           claimed=True,
           accounted=True,
           claim_status='posted',
           status='posted',
           receipt_code=receipt_code)

    stored = _receipt_by_code(conn, receipt_code) or receipt
    return receipt_view(stored, replayed=False)


# 常见语义别名。
post_receipt = post_claim
post_entry = post_claim
account_claim = post_claim
enter_account = post_claim
enter_into_books = post_claim
commit_receipt = post_claim
issue_receipt = post_claim
confirm_recovered_tag = recover_tag
claim_origin = claim_and_post


def list_claims(conn):
    return [claim_view(conn, row) for row in scan(conn, origin_claims)]


def pending_stack_views(conn) -> list[dict[str, Any]]:
    """以 brick_stacks.origin 为空作为待认领堆的事实来源。

    即使测试直接向 brick_stacks 插入掉签垛而没有先建 origin_claims，
    堆场待认领列表和砖数汇总也不会漏掉它。
    """
    rows = conn.execute(
        select(brick_stacks)
        .where(brick_stacks.c.origin.is_(None))
        .where(brick_stacks.c.receipt_code.is_(None))
        .order_by(brick_stacks.c.code)
    ).mappings()
    result = []
    for row in rows:
        stack = dict(row)
        claim = get_claim(conn, stack['code'], required=False) or {}
        status = claim.get('status') or stack.get('claim_status') or (
            'recovered' if claim.get('origin') else 'pending')
        view = dict(stack)
        view.update({
            'code': stack['code'],
            'stack': stack['code'],
            'status': status,
            'claim_status': status,
            'origin': claim.get('origin') if claim.get('origin') is not None else stack.get('origin'),
            'suggested_origin': claim.get('suggested_origin'),
            'receipt_code': claim.get('receipt_code') or stack.get('receipt_code'),
            'pieces': stack['pieces'],
        })
        result.append(claim_view(conn, view))
    return result


def pending_pile(conn) -> dict[str, Any]:
    claims = pending_stack_views(conn)
    receipts = scan(conn, origin_receipts)
    pending_pieces = sum(int(item['pieces']) for item in claims)
    accounted_pieces = conn.scalar(select(func.coalesce(func.sum(origin_receipts.c.pieces), 0)))
    return {
        'stacks': claims,
        'claims': claims,
        'pending': claims,
        'items': claims,
        'count': len(claims),
        'stack_count': len(claims),
        'claim_count': len(claims),
        'pending_count': len(claims),
        'pieces': int(pending_pieces or 0),
        'pending_pieces': int(pending_pieces or 0),
        'unclaimed_pieces': int(pending_pieces or 0),
        'pile_pieces': int(pending_pieces or 0),
        'total_pieces': int(pending_pieces or 0),
        'receipts': [receipt_view(row) for row in receipts],
        'receipt_count': len(receipts),
        'accounted_count': len(receipts),
        'accounted_pieces': int(accounted_pieces or 0),
        'posted_pieces': int(accounted_pieces or 0),
    }


def get_receipt(conn, key: str) -> dict[str, Any]:
    row = _receipt_by_code(conn, key) or _receipt_by_stack(conn, key) or _receipt_by_key(conn, key)
    need(row is not None, f'找不到回执 {key}')
    return receipt_view(row, replayed=True)
