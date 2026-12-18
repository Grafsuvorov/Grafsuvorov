import logging
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel,Field,StrictBool

class ObjectRef(BaseModel):
    schema_name:str=Field(min_length=1,max_length=128)
    table_name:str=Field(min_length=1,max_length=500)
    class Config:extra='forbid'
class Preview(BaseModel):
    objects:list[ObjectRef]=Field(min_length=1,max_length=30)
    grantee:str=Field(min_length=1,max_length=500)
    action:Literal['grant','revoke']
    reason:str=Field(min_length=5,max_length=500)
    class Config:extra='forbid'
class Apply(BaseModel):
    operation_id:UUID
    class Config:extra='forbid'

class Reconcile(Apply):
    confirm_not_created:StrictBool=False

def build_grants_router(get_user,get_service):
    router=APIRouter(prefix='/api/object-grants',tags=['object-grants'])
    def run(callback):
        try:return callback()
        except HTTPException:raise
        except ValueError as error:raise HTTPException(400,str(error)) from error
        except Exception:
            logging.getLogger('uvicorn.error').exception('[GRANTS] request failed')
            raise HTTPException(503,'Не удалось выполнить операцию; сохраните её номер для проверки статуса') from None
    @router.get('/objects')
    def objects(request:Request,search:str=Query('',max_length=150)):
        get_user(request);return run(lambda:get_service().objects(search))
    @router.get('/roles')
    def roles(request:Request,search:str=Query('',max_length=150)):
        get_user(request);return run(lambda:get_service().roles(search))
    @router.post('/preview')
    def preview(payload:Preview,request:Request):
        user=get_user(request)
        if len(payload.reason.strip())<5 or not payload.grantee.strip():raise HTTPException(400,'Укажите роль и причину')
        return run(lambda:get_service().preview(user,[obj.model_dump() for obj in payload.objects],payload.grantee.strip(),payload.action,payload.reason.strip()))
    @router.post('/apply')
    def apply(payload:Apply,request:Request):
        user=get_user(request);return run(lambda:get_service().apply(user,str(payload.operation_id)))
    @router.post('/reconcile')
    def reconcile(payload:Reconcile,request:Request):
        user=get_user(request)
        return run(lambda:get_service().reconcile(user,str(payload.operation_id),payload.confirm_not_created))
    @router.get('/requests/{operation_id}')
    def status(operation_id:UUID,request:Request):
        user=get_user(request);return run(lambda:get_service().status(user,str(operation_id)))
    return router
