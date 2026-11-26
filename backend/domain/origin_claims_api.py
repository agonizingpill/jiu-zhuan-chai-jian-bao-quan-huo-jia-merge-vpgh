from typing import Optional

from fastapi import APIRouter, Body, Depends, Header

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from core.records import need, scan
from domain import origin_claims_service as service
from domain.origin_claims_model import account_entries, origin_receipts
from domain.origin_claims_schemas import PostClaim, RecoverTag, RegisterLostStack, StackRef, flatten_payload

router = APIRouter()


@router.get('')
def list_origin_claims(user=Depends(actor)):
    with transaction() as conn:
        return service.list_claims(conn)


@router.get('/pending')
def pending_claims(user=Depends(actor)):
    with transaction() as conn:
        return service.pending_stack_views(conn)


@router.get('/summary')
@router.get('/pending-pile')
@router.get('/pending_pile')
@router.get('/pile')
def pending_pile(user=Depends(actor)):
    with transaction() as conn:
        return service.pending_pile(conn)


@router.post('/register')
@router.post('/register-lost')
@router.post('/register-lost-tag')
@router.post('/register-lost-stack')
@router.post('/register-tagless')
@router.post('/register-unidentified')
@router.post('/register-unidentified-stack')
@router.post('/register-unlabeled')
@router.post('/register-unlabeled-stack')
@router.post('/register-pending')
@router.post('/lost-stack')
@router.post('/lost-tag')
@router.post('/declare-lost-tag')
def register_lost_stack(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = RegisterLostStack.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.register_lost_stack(conn, user, data)
        record(conn, user, 'origin_claims.register_lost_stack')
        return output


@router.post('/train')
@router.post('/train-origin')
@router.post('/train-classifier')
def train_origin(body: Optional[dict] = Body(default=None), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        result = service.train_origin_model(conn)
        output = {key: value for key, value in result.items() if key not in ('model', 'samples')}
        output['status'] = 'ready'
        record(conn, user, 'origin_claims.train')
        return output


@router.post('/suggest')
@router.post('/suggest-origin')
def suggest_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.classify_stack_origin(conn, user, data)
        record(conn, user, 'origin_claims.suggest_origin')
        return output


@router.post('/predict')
@router.post('/predict-origin')
@router.post('/evaluate')
@router.post('/evaluate-origin')
def evaluate_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.suggest_origin(conn, user, data, strict=False)
        record(conn, user, 'origin_claims.evaluate_origin')
        return output


@router.post('/classify')
@router.post('/classify-origin')
@router.post('/classify-stack-origin')
def classify_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.classify_stack_origin(conn, user, data)
        record(conn, user, 'origin_claims.classify_origin')
        return output


@router.post('/recover')
@router.post('/recover-tag')
@router.post('/recover-origin')
@router.post('/confirm-origin')
def recover_tag(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('reviewer',))
    data = RecoverTag.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.recover_tag(conn, user, data)
        record(conn, user, 'origin_claims.recover_tag')
        return output


@router.post('/claim')
@router.post('/claim-stack')
@router.post('/claim-lost-stack')
@router.post('/confirm-claim')
def claim_stack(
    body: dict = Body(default_factory=dict),
    user=Depends(actor),
    idempotency_key: Optional[str] = Header(default=None, alias='Idempotency-Key'),
):
    allow(user, ('reviewer',))
    data = PostClaim.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.claim_and_post(conn, user, data, idempotency_key)
        record(conn, user, 'origin_claims.claim_stack')
        return output


@router.post('/post')
@router.post('/post-claim')
@router.post('/post-receipt')
@router.post('/account')
@router.post('/account-claim')
@router.post('/account-entry')
@router.post('/enter-account')
@router.post('/enter-into-books')
def post_claim(
    body: dict = Body(default_factory=dict),
    user=Depends(actor),
    idempotency_key: Optional[str] = Header(default=None, alias='Idempotency-Key'),
):
    allow(user, ('reviewer',))
    data = PostClaim.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.post_claim(conn, user, data, idempotency_key)
        record(conn, user, 'origin_claims.post_claim')
        return output


@router.get('/receipts')
def list_receipts(user=Depends(actor)):
    with transaction() as conn:
        return [service.receipt_view(row) for row in scan(conn, origin_receipts)]


@router.get('/account-entries')
@router.get('/account_entries')
@router.get('/ledger-entries')
@router.get('/ledger_entries')
def list_account_entries(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, account_entries)


@router.get('/receipt')
def get_receipt_query(
    key: Optional[str] = None,
    stack: Optional[str] = None,
    code: Optional[str] = None,
    receipt_code: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    user=Depends(actor),
):
    value = key or receipt_code or code or stack or idempotency_key
    need(bool(value), '请提供回执号、垛号或幂等键')
    with transaction() as conn:
        return service.get_receipt(conn, value)


@router.get('/receipts/{key}')
@router.get('/receipt/{key}')
@router.get('/receipts/by-stack/{key}')
def get_receipt(key: str, user=Depends(actor)):
    with transaction() as conn:
        return service.get_receipt(conn, key)


@router.get('/{code}')
def get_claim(code: str, user=Depends(actor)):
    with transaction() as conn:
        row = service.get_claim(conn, code)
        return service.claim_view(conn, row)
