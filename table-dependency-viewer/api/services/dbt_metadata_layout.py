"""Locate legacy/entity registries, follow relation.path safely, plan atomic relocations."""
import json
import os
import base64
from urllib.parse import quote
import posixpath
import yaml
from . import prototype_review_dbt as paths
from .gitlab_delivery import file_content
from .entity_dev_meta import _gitlab_json_request


class MetadataRepository:
    def __init__(self, *, project, token, ref, api_url=None, ssl_verify=None, read_file=None, request=None, parse_yaml=None):
        self.options = {'project':project,'token':token}
        if api_url is not None:self.options['api_url']=api_url
        if ssl_verify is not None:self.options['ssl_verify']=ssl_verify
        self.ref=ref
        self.read_file=read_file or file_content
        self.request=request or _gitlab_json_request
        self.parse_yaml=parse_yaml
        self.cache={};self.trees={}
        self.root=str(paths.DBT_REGISTRY_ROOT or 'dbt_greenplum_elt/models_metadata').strip('/')

    def read(self, path):
        if path not in self.cache:
            self.cache[path]=self.read_file(file_path=path,ref=self.ref,**self.options)
        return self.cache[path]

    def guard_actions(self, actions):
        options={'api_url':os.getenv('GITLAB_API_URL',''),'ssl_verify':os.getenv('GITLAB_SSL_VERIFY','true').lower() not in {'0','false','no','off'},**self.options}
        for action in actions:
            if action['action'] not in {'update','delete'}:continue
            path=action['file_path']
            meta=self.request(path='repository/files/'+quote(path,safe=''),method='GET',query={'ref':self.ref},**options)
            if not isinstance(meta,dict) or not meta.get('last_commit_id'):
                raise ValueError('Не удалось проверить ревизию файла перед переносом: '+path)
            current=meta.get('content') or ''
            if meta.get('encoding')=='base64':current=base64.b64decode(current).decode('utf-8')
            if current!=self.read(path):raise ValueError('Файл изменился во время подготовки переноса: '+path)
            action['last_commit_id']=meta['last_commit_id']

    def tree(self, schema):
        directory=posixpath.join(self.root,schema.lower())
        if directory in self.trees:return self.trees[directory]
        result=[];page=1
        while True:
            try:
                request_options={'api_url':os.getenv('GITLAB_API_URL',''),'ssl_verify':os.getenv('GITLAB_SSL_VERIFY','true').lower() not in {'0','false','no','off'},**self.options}
                batch=self.request(path='repository/tree',method='GET',query={'path':directory,'ref':self.ref,'recursive':'true','per_page':100,'page':page},**request_options)
            except ValueError as error:
                if 'GitLab вернул 404' in str(error):break
                raise
            if not isinstance(batch,list):raise ValueError('GitLab вернул некорректное дерево dbt metadata')
            result.extend(item['path'] for item in batch if item.get('type')=='blob' and str(item.get('path','')).startswith(directory+'/'))
            if len(batch)<100:break
            page+=1
        self.trees[directory]=list(dict.fromkeys(result))
        return self.trees[directory]

    def resolve(self, path, schema, table):
        visited=set()
        while True:
            if path in visited or len(visited)>=20:raise ValueError('Циклическая ссылка relation.path: '+path)
            visited.add(path)
            content=self.read(path)
            if content is None:raise ValueError('Файл relation.path не найден: '+path)
            value=(self.parse_yaml or yaml.safe_load)(content) or {}
            relation=value.get('relation') if isinstance(value,dict) else None
            if not isinstance(relation,dict):raise ValueError('Некорректный relation в '+path)
            if 'path' not in relation:
                if str(relation.get('schema_name','')).casefold()!=schema.casefold() or str(relation.get('table_name','')).casefold()!=table.casefold():
                    raise ValueError('Имя relation не совпадает с выбранной таблицей: '+path)
                return {'path':path,'content':content,'registry':value,'visited':visited}
            reference=relation['path']
            if not isinstance(reference,str) or not reference or '\\' in reference or reference.startswith('/') or any(part in {'','..','.'} for part in reference.split('/')):
                raise ValueError('Некорректная ссылка relation.path: '+str(reference))
            if reference.split('/')[0].casefold()!=schema.casefold() or not reference.endswith(('.yml','.yaml')):
                raise ValueError('relation.path должна указывать на YAML той же схемы: '+reference)
            path=posixpath.join(self.root,reference)

    def find(self, schema, table, hints=()):
        legacy=paths.dbt_registry_path(schema,table)
        candidates=[legacy,*[paths.dbt_registry_path(schema,table,name) for name in paths.sorted_entity_names(hints)]]
        for path in candidates:
            if self.read(path) is not None:return self.resolve(path,schema,table)
        basename=posixpath.basename(legacy).casefold().rsplit('.',1)[0]
        for path in sorted(self.tree(schema)):
            if posixpath.basename(path).casefold() in {basename+'.yml',basename+'.yaml'} and self.read(path) is not None:
                return self.resolve(path,schema,table)
        return None

    def object_files(self, schema, table):
        legacy=paths.dbt_registry_path(schema,table);stem=posixpath.basename(legacy).rsplit('.',1)[0]
        paths_found={legacy,paths.dbt_model_sql_path(schema,table)}
        paths_found.update(path for path in self.tree(schema) if posixpath.basename(path).casefold() in {stem.casefold()+'.yml',stem.casefold()+'.yaml',stem.casefold()+'.sql'})
        result={}; configurations={}
        for path in sorted(paths_found):
            content=self.read(path)
            if content is None:continue
            if path.endswith(('.yml','.yaml')):
                resolved=self.resolve(path,schema,table)
                relation={key:value for key,value in resolved['registry']['relation'].items() if key not in {'entity','tags'}}
                fingerprint=json.dumps({**resolved['registry'],'relation':relation},sort_keys=True,default=str)
                configurations[resolved['path']]=fingerprint
                # Never remove a colliding or unrelated object by filename alone.
                for linked in resolved['visited']:
                    result[linked]=self.read(linked)
            result[path]=content
        if len(set(configurations.values()))>1:
            raise ValueError('Найдены противоречащие YAML одной таблицы; согласуйте их перед переносом: '+', '.join(configurations))
        return result


def reference_yaml(schema, table, primary):
    target=paths.dbt_registry_path(schema,table,primary)
    relative=posixpath.relpath(target,str(paths.DBT_REGISTRY_ROOT or 'dbt_greenplum_elt/models_metadata').strip('/'))
    return 'relation:\n  path: '+relative+'\n'


def registry_layout(schema, table, entities, content):
    names=paths.sorted_entity_names(entities)
    if not names:raise ValueError('Для размещения файлов dbt укажите сущность '+schema+'.'+table)
    primary=names[0]
    result={paths.dbt_registry_path(schema,table,primary):content}
    result.update({paths.dbt_registry_path(schema,table,name):reference_yaml(schema,table,primary) for name in names[1:]})
    return primary,result


def relocate_sqls(schema, table, primary, existing):
    """Keep all distinct algorithms under the primary entity, never discard SQL."""
    by_owner={}
    for path,content in sorted(existing.items()):
        if not path.endswith('.sql'):continue
        parts=path.split('/')
        owner=parts[-2] if parts[-2].casefold()!=schema.casefold() else primary
        if owner in by_owner and by_owner[owner]!=content:
            raise ValueError('Найдены разные SQL одной сущности при переносе: '+owner)
        by_owner[owner]=content
    if not by_owner:return {}
    content=by_owner.get(primary,next(iter(by_owner.values())))
    main=paths.dbt_model_sql_path(schema,table,primary)
    directory,filename=main.rsplit('/',1)
    result={main:content}
    for owner,other in by_owner.items():
        if other.strip()!=content.strip():
            name=paths.sorted_entity_names([owner])[0]
            result[posixpath.join(directory,'_variants',name,filename)]=other
    return result


def key_migration_files(repository, schema, table, found):
    relation=found['registry']['relation']
    entities=paths.sorted_entity_names(relation.get('entity'))
    if not entities:
        raise ValueError('В старом dbt YAML не указана сущность. Сначала заполните её в Prototype Review для '+schema+'.'+table)
    primary,desired=registry_layout(schema,table,entities,found['content'])
    existing=repository.object_files(schema,table)
    if not (schema.lower() in {'stg','dict_stg'} and relation.get('source')):
        desired.update(relocate_sqls(schema,table,primary,existing))
    main=paths.dbt_registry_path(schema,table,primary)
    files=[{'repository':'dbt','path':path,'before':repository.read(path),
            'kind':'dbt' if path==main else 'copy','template':content,'after':content}
           for path,content in sorted(desired.items())]
    files.extend({'repository':'dbt','path':path,'before':content,'kind':'delete'}
                 for path,content in sorted(existing.items()) if path not in desired)
    return files
