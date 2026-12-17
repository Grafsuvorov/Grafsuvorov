import logging
from typing import Annotated, Literal
from datetime import date
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field


class TaskParameters(BaseModel):
    summary: str = Field('', max_length=500)
    description: str = Field('', max_length=5000)
    release_date: date | None = None
    release_slot: str = Field('', max_length=64, pattern=r'^(?:[A-Z][A-Z0-9_]*-\d+)?$')
    parent_issue: str = Field('', max_length=64, pattern=r'^(?:[A-Z][A-Z0-9_]*-\d+)?$')
    linked_issues: list[Annotated[str, Field(max_length=64, pattern=r'^[A-Z][A-Z0-9_]*-\d+$')]] = Field(default_factory=list, max_length=50)
    class Config:
        extra='forbid'


class KeyPreview(BaseModel):
    mode: Literal['khd','ohd'] = 'khd'
    schema_name: str = Field(..., min_length=1, max_length=128)
    table_name: str = Field(..., min_length=1, max_length=500)
    keys: list[Annotated[str, Field(min_length=1,max_length=500)]] = Field(..., min_length=1, max_length=64)
    reason: str = Field(..., min_length=5, max_length=1000)
    direction: str = Field(..., min_length=1, max_length=500)
    task_context: TaskParameters = Field(default_factory=TaskParameters)
    class Config:
        extra='forbid'


class KeyApply(BaseModel):
    operation_id: UUID
    class Config:
        extra='forbid'


def build_key_change_router(get_user, get_service):
    router=APIRouter(prefix='/api/key-changes',tags=['key-changes'])
    def run(callback):
        try:return callback()
        except HTTPException:raise
        except ValueError as error:raise HTTPException(400,str(error)) from error
        except Exception:
            logging.getLogger('uvicorn.error').exception('[KEY CHANGE] operation failed')
            raise HTTPException(503,'Операция не подтверждена. Сохраните номер операции и проверьте её статус перед повторным созданием') from None
    @router.get('/tables')
    def tables(request:Request,mode:Literal['khd','ohd']='khd',search:str=Query('',max_length=150)):
        get_user(request)
        return run(lambda:get_service().tables(mode,search))
    @router.get('/table')
    def table(request:Request,mode:Literal['khd','ohd']='khd',schema_name:str=Query(...,min_length=1,max_length=128),table_name:str=Query(...,min_length=1,max_length=500)):
        get_user(request)
        return run(lambda:get_service().inspect(mode,schema_name.strip(),table_name.strip()))
    @router.post('/preview')
    def preview(payload:KeyPreview,request:Request):
        user=get_user(request)
        if len(payload.reason.strip())<5 or not payload.direction.strip():
            raise HTTPException(400,'Заполните причину и направление')
        return run(lambda:get_service().preview(user,payload.mode,payload.schema_name.strip(),payload.table_name.strip(),
            payload.keys,payload.reason.strip(),payload.direction.strip(),task_context=payload.task_context.model_dump(mode='json')))
    @router.post('/apply')
    def apply(payload:KeyApply,request:Request):
        user=get_user(request)
        return run(lambda:get_service().apply(user,str(payload.operation_id)))
    @router.get('/requests/{operation_id}')
    def status(operation_id:UUID,request:Request):
        user=get_user(request)
        return run(lambda:get_service().status(user,str(operation_id)))
    return router
