from datetime import date
from typing import Annotated, Literal, Optional
from uuid import UUID
import logging
from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field, StrictBool
from ..services import support_tables as service
from ..services.support_catalog import CATALOG, get_table


class Snapshot(BaseModel):
    ad_user: Optional[str] = Field(None, max_length=500)
    role: Optional[str] = Field(None, max_length=500)
    role_descr: Optional[str] = Field(None, max_length=500)
    unit_id: Optional[str] = Field(None, max_length=500)
    rls_type: Optional[str] = Field(None, max_length=500)
    dt_created: Optional[date] = None
    source_system: Optional[str] = Field(None, max_length=500)
    timestamp: Optional[date] = None
    is_deleted: Optional[StrictBool] = None

    class Config:
        extra = 'forbid'


class SupportRow(Snapshot):
    role: str = Field(..., min_length=1, max_length=500)
    is_deleted: StrictBool = False


class Edit(BaseModel):
    action: Literal['insert', 'update']
    before: Optional[Snapshot] = None
    after: SupportRow
    reason: str = Field(..., min_length=5, max_length=500)
    operation_id: UUID
    confirmation: str = ''
    additional_roles: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=19)

    class Config:
        extra = 'forbid'


class Restore(BaseModel):
    operation_id: UUID
    backup_hash: str = Field(..., pattern=r'^[a-f0-9]{64}$')
    current_hash: str = Field(..., pattern=r'^[a-f0-9]{64}$')
    reason: str = Field(..., min_length=5, max_length=500)
    confirmation: str

    class Config:
        extra = 'forbid'


def build_support_router(get_user, get_engine):
    router = APIRouter(prefix='/api/support', tags=['support'])

    def authorized(request):
        user = get_user(request)
        if user.role not in {'support', 'admin'}:
            raise HTTPException(403, 'Инструмент доступен поддержке и администраторам')
        return user

    def checked(table):
        if table not in CATALOG:
            raise HTTPException(404, 'Таблица не разрешена для редактирования')

    def run(callback):
        try:
            return callback()
        except service.EditConflict as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        except HTTPException:
            raise
        except Exception:
            logging.getLogger('uvicorn.error').exception('[SUPPORT] PROD operation failed')
            raise HTTPException(503, 'PROD временно недоступен или нет прав на таблицу, бэкап или журнал. Изменение не подтверждено; повторяйте с тем же номером операции') from None

    @router.get('/tables')
    def tables(request: Request):
        authorized(request)
        return {'environment': 'PROD', 'items': [
            {'id': key, **config, 'description': 'Заполнение и изменение записей',
             'actions': ['insert', 'update', 'restore']} for key, config in CATALOG.items()]}


    @router.get('/tables/{table}')
    def rows(table: str, request: Request, search: str = Query('', max_length=150), offset: int = Query(0, ge=0, le=100000)):
        authorized(request); checked(table)
        return run(lambda: get_table(table).list_rows(get_engine(), search.strip(), offset))

    @router.get('/tables/{table}/history')
    def history(table: str, request: Request):
        authorized(request); checked(table)
        return run(lambda: {'items': get_table(table).history(get_engine())})

    @router.get('/tables/{table}/backup')
    def backup(table: str, request: Request):
        authorized(request); checked(table)
        return run(lambda: get_table(table).backup_preview(get_engine()))

    @router.post('/tables/{table}/restore')
    def restore(table: str, payload: Restore, request: Request):
        user = authorized(request); checked(table)
        if len(payload.reason.strip()) < 5:
            raise HTTPException(400, 'Укажите причину восстановления')
        return run(lambda: get_table(table).restore(get_engine(), operation_id=str(payload.operation_id), user=user,
            backup_hash=payload.backup_hash, current_hash=payload.current_hash,
            reason=payload.reason.strip(), confirmation=payload.confirmation))

    def args(payload, table):
        config = CATALOG[table]
        fields = config['fields']
        for row in (payload.after, payload.before):
            if row and (row.model_fields_set - set(fields)):
                raise ValueError('Поля не соответствуют выбранной таблице')
        after = {key: value for key, value in payload.after.model_dump().items() if key in fields}
        for key, value in after.items():
            if isinstance(value, str):
                after[key] = value.strip()
                if any(ord(char)<32 for char in after[key]):
                    raise ValueError('В полях не допускаются управляющие символы')
        if config['kind'] == 'users':
            required = ('ad_user', 'role')
        else:
            required = ('role', 'source_system')
            if 'source_system' not in payload.after.model_fields_set:
                after['source_system'] = '0'
            if 'dt_created' not in payload.after.model_fields_set and payload.action == 'insert':
                after['dt_created'] = date.today()
        if any(not after.get(key) for key in required) or len(payload.reason.strip()) < 5:
            raise ValueError('Заполните обязательные поля и причину изменения')
        before = {key: value for key, value in payload.before.model_dump().items() if key in fields} if payload.before else None
        return before, after

    @router.post('/tables/{table}/preview')
    def preview(table: str, payload: Edit, request: Request):
        authorized(request); checked(table)
        def execute():
            before, after = args(payload, table)
            return get_table(table).preview(get_engine(), payload.action, before, after, additional_roles=payload.additional_roles)
        return run(execute)

    @router.post('/tables/{table}/apply')
    def apply(table: str, payload: Edit, request: Request):
        user = authorized(request); checked(table)
        def execute():
            before, after = args(payload, table)
            return get_table(table).apply(get_engine(), operation_id=str(payload.operation_id), user=user,
                action=payload.action, before=before, after=after, reason=payload.reason.strip(), confirmation=payload.confirmation,
                additional_roles=payload.additional_roles)
        return run(execute)
    return router
