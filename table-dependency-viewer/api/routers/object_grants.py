import logging
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query, BackgroundTasks
from pydantic import BaseModel,Field,model_validator

class ObjectRef(BaseModel):
    schema_name:str=Field(min_length=1,max_length=128)
    table_name:str=Field(min_length=1,max_length=500)
    class Config:extra='forbid'
class AccessChange(ObjectRef):
    grantee:str=Field(min_length=1,max_length=500)
    action:Literal['grant','revoke']
class Preview(BaseModel):
    objects:list[ObjectRef]|None=Field(None,min_length=1,max_length=30)
    grantee:str|None=Field(None,min_length=1,max_length=500)
    action:Literal['grant','revoke']|None=None
    changes:list[AccessChange]|None=Field(None,min_length=1,max_length=60)
    reason:str=Field(min_length=5,max_length=500)
    direction:str=Field(min_length=1,max_length=500)
    @model_validator(mode='after')
    def one_format(self):
        legacy=(self.objects,self.grantee,self.action)
        if self.changes is not None:
            if any(value is not None for value in legacy):raise ValueError('Передайте отдельные строки changes без общих объектов/получателя/действия')
        elif any(value is None for value in legacy):raise ValueError('Укажите объект, получателя и действие для каждой строки')
        return self
    class Config:extra='forbid'
class Apply(BaseModel):
    operation_id:UUID
    class Config:extra='forbid'

def build_grants_router(get_user,get_service):
    router=APIRouter(prefix='/api/object-grants',tags=['object-grants'])
    def authorized(request):
        user=get_user(request)
        if getattr(user,'role',None) not in {'support','admin'}:
            raise HTTPException(403,'Доступ к данным разрешён только поддержке и администраторам')
        return user
    def run(callback):
        try:return callback()
        except HTTPException:raise
        except ValueError as error:raise HTTPException(400,str(error)) from error
        except Exception:
            logging.getLogger('uvicorn.error').exception('[GRANTS] request failed')
            raise HTTPException(503,'Не удалось выполнить запрос; проверьте задачу перед повторным созданием') from None
    @router.get('/objects')
    def objects(request:Request,search:str=Query('',max_length=150)):
        authorized(request);return run(lambda:get_service().objects(search))
    @router.get('/roles')
    def roles(request:Request,search:str=Query('',max_length=150)):
        authorized(request);return run(lambda:get_service().roles(search))
    @router.get('/current')
    def current(request:Request,schema_name:str=Query(min_length=1,max_length=128),table_name:str=Query(min_length=1,max_length=500)):
        authorized(request);return run(lambda:get_service().current_grants(schema_name,table_name))
    @router.post('/preview')
    def preview(payload:Preview,request:Request):
        user=authorized(request)
        if len(payload.reason.strip())<5 or not payload.direction.strip():raise HTTPException(400,'Укажите направление и описание')
        changes=[row.model_dump() for row in payload.changes] if payload.changes is not None else None
        return run(lambda:get_service().preview(user,
            [obj.model_dump() for obj in payload.objects] if payload.objects else None,
            payload.grantee,payload.action,payload.reason.strip(),payload.direction.strip(),changes=changes))
    @router.post('/apply')
    def apply(payload:Apply,request:Request,background_tasks:BackgroundTasks):
        user=authorized(request);service=get_service();operation=str(payload.operation_id)
        result=run(lambda:service.apply(user,operation))
        if service.delivery and (result.get('delivery') or {}).get('stage')=='queued':
            background_tasks.add_task(service.deliver,user,operation)
        return result
    @router.post('/deliver')
    def deliver(payload:Apply,request:Request,background_tasks:BackgroundTasks):
        user=authorized(request);service=get_service();operation=str(payload.operation_id)
        status=run(lambda:service.status(user,operation))
        if status['state']!='done':raise HTTPException(400,'Сначала завершите создание задачи и MR')
        if service.delivery:background_tasks.add_task(service.deliver,user,operation)
        return status
    @router.get('/requests/{operation_id}')
    def status(operation_id:UUID,request:Request):
        user=authorized(request);return run(lambda:get_service().status(user,str(operation_id)))
    return router
