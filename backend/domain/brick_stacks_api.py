from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from core.records import scan
from domain import brick_stacks_service as service
from domain import origin_claims_service as claims_service
from domain.brick_stacks_model import brick_stacks
from domain.brick_stacks_schemas import SurveyStack, ConfirmMoisture
from domain.origin_claims_schemas import PostClaim, RecoverTag, RegisterLostStack, StackRef, flatten_payload

router = APIRouter()


def _stack_view(row):
    data = dict(row)
    status = data.get('claim_status') or data.get('status') or ('labelled' if data.get('origin') else 'pending')
    pending = status in ('pending', 'recovered') and not data.get('receipt_code')
    labels = {'pending': '待认领', 'recovered': '原签已找回·待入账', 'posted': '已入账', 'labelled': '有原签'}
    data.setdefault('status', status)
    data['claim_status'] = status
    data['claim_status_label'] = labels.get(status, status)
    data['status_label'] = labels.get(status, status)
    data['state'] = status
    data['pending_claim'] = pending
    data['in_pile'] = pending
    data['unclaimed'] = status == 'pending' and not data.get('origin')
    return data


@router.get('/brick_stacks')
def list_brick_stacks(user=Depends(actor)):
    with transaction() as conn:
        return [_stack_view(row) for row in scan(conn, brick_stacks)]


@router.get('/brick_stacks/pending')
@router.get('/brick_stacks/pending-claims')
@router.get('/brick_stacks/pending_claims')
@router.get('/brick_stacks/lost')
def pending_brick_stacks(user=Depends(actor)):
    with transaction() as conn:
        return claims_service.pending_stack_views(conn)


@router.get('/brick_stacks/pending-pile')
@router.get('/brick_stacks/pending/summary')
def pending_brick_stack_summary(user=Depends(actor)):
    with transaction() as conn:
        return claims_service.pending_pile(conn)


@router.post('/brick_stacks/survey-stack')
def survey_stack(data: SurveyStack, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.survey_stack(conn, user, data)
        record(conn, user, 'brick_stacks.survey_stack')
        return output


@router.post('/brick_stacks/register-lost')
@router.post('/brick_stacks/register-lost-tag')
@router.post('/brick_stacks/register-lost-stack')
@router.post('/brick_stacks/register-tagless-stack')
@router.post('/brick_stacks/register-unidentified')
@router.post('/brick_stacks/register-unidentified-stack')
@router.post('/brick_stacks/register-unlabeled')
@router.post('/brick_stacks/register-unlabeled-stack')
@router.post('/brick_stacks/register-pending')
@router.post('/brick_stacks/lost-stack')
@router.post('/brick_stacks/lost-tag')
def register_lost_stack(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = RegisterLostStack.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.register_lost_stack(conn, user, data)
        record(conn, user, 'brick_stacks.register_lost_stack')
        return output


@router.post('/brick_stacks/suggest-origin')
def suggest_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.classify_origin(conn, user, data)
        record(conn, user, 'brick_stacks.suggest_origin')
        return output


@router.post('/brick_stacks/predict-origin')
@router.post('/brick_stacks/evaluate-origin')
@router.post('/brick_stacks/preview-origin')
def evaluate_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.suggest_origin(conn, user, data)
        record(conn, user, 'brick_stacks.evaluate_origin')
        return output


@router.post('/brick_stacks/train-origin')
@router.post('/brick_stacks/train-origin-classifier')
@router.post('/brick_stacks/train-classifier')
def train_origin(body: Optional[dict] = Body(default=None), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        result = claims_service.train_origin_model(conn)
        output = {key: value for key, value in result.items() if key not in ('model', 'samples')}
        output['status'] = 'ready'
        record(conn, user, 'brick_stacks.train_origin')
        return output


@router.post('/brick_stacks/classify-origin')
@router.post('/brick_stacks/classify-stack-origin')
def classify_origin(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    data = StackRef.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.classify_origin(conn, user, data)
        record(conn, user, 'brick_stacks.classify_origin')
        return output


@router.post('/brick_stacks/recover-tag')
@router.post('/brick_stacks/find-tag')
@router.post('/brick_stacks/recover-origin')
@router.post('/brick_stacks/confirm-origin')
def recover_tag(body: dict = Body(default_factory=dict), user=Depends(actor)):
    allow(user, ('reviewer',))
    data = RecoverTag.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = service.recover_tag(conn, user, data)
        record(conn, user, 'brick_stacks.recover_tag')
        return output


@router.post('/brick_stacks/claim-stack')
@router.post('/brick_stacks/claim-lost')
@router.post('/brick_stacks/claim-origin')
@router.post('/brick_stacks/claim-lost-stack')
def claim_stack(
    body: dict = Body(default_factory=dict),
    user=Depends(actor),
    idempotency_key: Optional[str] = Header(default=None, alias='Idempotency-Key'),
):
    allow(user, ('reviewer',))
    data = PostClaim.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = claims_service.claim_and_post(conn, user, data, idempotency_key)
        record(conn, user, 'brick_stacks.claim_stack')
        return output


@router.post('/brick_stacks/post')
@router.post('/brick_stacks/post-receipt')
@router.post('/brick_stacks/post-claim')
@router.post('/brick_stacks/account')
@router.post('/brick_stacks/account-claim')
@router.post('/brick_stacks/issue-receipt')
@router.post('/brick_stacks/post-to-ledger')
def post_receipt(
    body: dict = Body(default_factory=dict),
    user=Depends(actor),
    idempotency_key: Optional[str] = Header(default=None, alias='Idempotency-Key'),
):
    allow(user, ('reviewer',))
    data = PostClaim.model_validate(flatten_payload(body))
    with transaction() as conn:
        output = claims_service.post_claim(conn, user, data, idempotency_key)
        record(conn, user, 'brick_stacks.post_receipt')
        return output


@router.get('/brick_stacks/receipt')
def get_receipt_query(
    key: Optional[str] = None,
    stack: Optional[str] = None,
    code: Optional[str] = None,
    receipt_code: Optional[str] = None,
    user=Depends(actor),
):
    value = key or receipt_code or code or stack
    if not value:
        raise HTTPException(400, detail='请提供回执号或垛号')
    with transaction() as conn:
        return claims_service.get_receipt(conn, value)


@router.get('/brick_stacks/receipts/{key}')
@router.get('/brick_stacks/receipt/{key}')
def get_receipt(key: str, user=Depends(actor)):
    with transaction() as conn:
        return claims_service.get_receipt(conn, key)


@router.post('/brick_stacks/confirm-moisture')
def confirm_moisture(data: ConfirmMoisture, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.confirm_moisture(conn, user, data)
        record(conn, user, 'brick_stacks.confirm_moisture')
        return output
