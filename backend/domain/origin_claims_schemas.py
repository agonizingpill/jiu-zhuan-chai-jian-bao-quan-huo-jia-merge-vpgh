from typing import Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, FiniteFloat


class FlexibleModel(BaseModel):
    model_config = ConfigDict(extra='ignore', populate_by_name=True)


def flatten_payload(payload):
    """允许 {'code': ..., 'measurements': {'length': ...}} 形式的请求。"""
    if not isinstance(payload, dict):
        return payload
    result = dict(payload)
    for key in ('measurements', 'measured', 'measurement', 'values', 'metrics', 'features', 'data'):
        nested = payload.get(key)
        if isinstance(nested, dict):
            for name, value in nested.items():
                if result.get(name) in (None, ''):
                    result[name] = value
    return result


class RegisterLostStack(FlexibleModel):
    code: str = Field(
        min_length=1, max_length=64,
        validation_alias=AliasChoices(
            'code', 'stack', 'stack_code', 'stack-code', 'stack_no', 'stack-no',
            'stack_number', 'brick_stack', 'brick-stack', 'id'),
    )
    length: FiniteFloat = Field(validation_alias=AliasChoices('length', 'brick_length', 'length_mm'))
    perforation: FiniteFloat = Field(validation_alias=AliasChoices(
        'perforation', 'porosity', 'void_ratio', 'perforation_ratio'))
    pieces: int = Field(validation_alias=AliasChoices(
        'pieces', 'piece_count', 'brick_count', 'bricks', 'count', 'quantity'))
    wet: Optional[FiniteFloat] = None
    note: Optional[str] = None


class StackRef(FlexibleModel):
    stack: str = Field(
        min_length=1, max_length=64,
        validation_alias=AliasChoices(
            'stack', 'code', 'stack_code', 'stack-code', 'stack_no', 'stack-no',
            'stack_number', 'brick_stack', 'brick-stack'),
    )


class SuggestOrigin(StackRef):
    pass


class RecoverTag(StackRef):
    origin: Optional[str] = Field(
        default=None, min_length=1, max_length=160,
        validation_alias=AliasChoices(
            'origin', 'origin_code', 'demolition', 'demolition_code',
            'voucher', 'source', 'source_code', 'tag_code'),
    )
    recovered: bool = True
    note: Optional[str] = None


class PostClaim(StackRef):
    origin: Optional[str] = Field(
        default=None, min_length=1, max_length=160,
        validation_alias=AliasChoices(
            'origin', 'origin_code', 'demolition', 'demolition_code',
            'voucher', 'source', 'source_code', 'tag_code'),
    )
    idempotency_key: Optional[str] = Field(
        default=None, min_length=1, max_length=160,
        validation_alias=AliasChoices(
            'idempotency_key', 'idempotency-key', 'idempotencyKey',
            'key', 'request_key', 'request-key', 'dedup_key'),
    )
    receipt_code: Optional[str] = Field(
        default=None, min_length=1, max_length=160,
        validation_alias=AliasChoices('receipt_code', 'receipt-code', 'receipt', 'receipt_id', 'receipt-id', 'receipt_no'),
    )
    note: Optional[str] = None
    use_suggestion: bool = False
