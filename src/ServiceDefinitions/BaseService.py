import inspect
import uuid
import datetime
import typing
import sqlalchemy
import traceback
from uoishelpers.dataloaders.IDLoader import IDLoader

from .ServiceContext  import ServiceContext

T = typing.TypeVar("T", bound=IDLoader)

class ServiceExceptionWithCode(Exception):
    def __init__(self, msg: str, code: typing.Union[str, int] = "unknown"):
        super().__init__(msg)
        self.code = code

class BaseCreateProtocol(typing.Protocol):
    id: uuid.UUID
    
    rbacobject_id: uuid.UUID
    createdby_id: uuid.UUID

class TreeCreateProtocol(typing.Protocol):
    id: uuid.UUID
    path: str
    parent_id: uuid.UUID
    children: list["TreeCreateProtocol"]
    rbacobject_id: uuid.UUID
    createdby_id: uuid.UUID

class BaseUpdateProtocol(typing.Protocol):
    id: uuid.UUID
    lastchange: datetime.datetime
    
    rbacobject_id: uuid.UUID
    changedby_id: uuid.UUID

class BaseDeleteProtocol(typing.Protocol):
    id: uuid.UUID
    lastchange: datetime.datetime
    
    rbacobject_id: uuid.UUID


async def maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


def filter_kwargs_for_callable(callable_, kwargs: dict):
    target = callable_
    if inspect.isclass(callable_):
        target = callable_.__init__

    signature = inspect.signature(target)
    parameters = signature.parameters

    accepts_kwargs = any(
        p.kind == inspect.Parameter.VAR_KEYWORD
        for p in parameters.values()
    )

    if accepts_kwargs:
        return kwargs

    return {
        key: value
        for key, value in kwargs.items()
        if key in parameters
    }

class BaseService(typing.Generic[T]):

    @classmethod
    async def getLoader(cls, ctx) -> T:
        # return T
        raise NotImplementedError("getLoader method must be implemented by subclass of BaseService")
    
    @classmethod
    def EnsureId(cls, ctx, entity: BaseCreateProtocol) -> BaseCreateProtocol:
        if entity.id is None:
            entity.id = uuid.uuid4()
        return entity
    
    @classmethod
    async def Model(cls, ctx, **attributes) -> typing.Any:
        loader = await cls.getLoader(ctx)
        model = loader.getModel()(**attributes)
        return model
    
    @classmethod
    async def Create(cls, ctx: ServiceContext, entity, extraAttributes=None) -> typing.Any:
        extraAttributes = extraAttributes or {}
        loader = await cls.getLoader(ctx)
        result = await loader.insert(entity=entity, extraAttributes=extraAttributes)
        return result
        
    @classmethod
    async def ReadById(cls, ctx: ServiceContext, id) -> typing.Any:
        loader = await cls.getLoader(ctx)
        result = await loader.load(id)
        return result
    
    @classmethod
    async def ReadPage(
        cls, 
        ctx: ServiceContext, 
        skip: int = 0, 
        limit: int = 10, 
        where: typing.Any = None,
        orderby: str = None,
        desc: bool = None,
        extendedfilter: dict= None
    ) -> list[typing.Any]:
        loader = await cls.getLoader(ctx)
        result = await loader.page(
            skip=skip, 
            limit=limit, 
            where=where,
            orderby=orderby,
            desc=desc,
            extendedfilter=extendedfilter
        )
        return result
    
    @classmethod
    async def Update(cls, ctx: ServiceContext, entity, extraValues=None) -> typing.Any:
        extraValues = extraValues or {}
        loader = await cls.getLoader(ctx)
        result = await loader.update(entity=entity, extraValues=extraValues)
        return result
    
    @classmethod
    async def Delete(cls, ctx: ServiceContext, entity) -> typing.Any:
        loader = await cls.getLoader(ctx)
        result = await loader.delete(entity.id)
        return result

    @classmethod
    def getUserId(cls, ctx) -> uuid.UUID | None:
        """Acting user id from the service context (``None`` when anonymous)."""
        user = getattr(ctx, 'user', None)
        if user is None:
            return None
        user_id = user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)
        if user_id is None:
            return None
        return uuid.UUID(user_id) if isinstance(user_id, str) else user_id

    @classmethod
    async def InsertEntity(cls, ctx, entity) -> typing.Any:
        """Insert an input model, stamping ``createdby_id`` from the context.

        Mirrors the semantics of ``uoishelpers.resolvers.Insert.DoItSafeWay``
        so resolvers can delegate the whole operation to the service.
        """
        loader = await cls.getLoader(ctx)
        entity_ = entity
        if hasattr(entity_, 'intoModel'):
            try:
                entity_ = await maybe_await(entity_.intoModel(ctx))
            except NotImplementedError:
                # Input model without ``getLoader``; the loader can map the
                # input model attributes directly.
                entity_ = entity

        user_id = cls.getUserId(ctx)
        if user_id is not None:
            if getattr(entity_, 'rbacobject_id', None) is None and hasattr(entity_, 'rbacobject_id'):
                entity_.rbacobject_id = user_id
            entity_.createdby_id = user_id

        if getattr(entity_, 'id', None) is None:
            entity_.id = uuid.uuid4()

        return await loader.insert(entity_)

    @classmethod
    async def UpdateEntity(cls, ctx, entity) -> typing.Any:
        """Update an entity, stamping ``changedby_id`` from the context."""
        loader = await cls.getLoader(ctx)
        user_id = cls.getUserId(ctx)
        if user_id is not None:
            entity.changedby_id = user_id
        return await loader.update(entity)

    @classmethod
    async def DeleteEntity(cls, ctx, entity) -> typing.Any:
        """Delete an entity after the optimistic ``lastchange`` check."""
        loader = await cls.getLoader(ctx)
        row = await loader.load(entity.id)
        timestamp = getattr(row, 'lastchange', None)
        if timestamp is not None and timestamp != getattr(entity, 'lastchange', None):
            raise ServiceExceptionWithCode(
                'Someone changed entity',
                code='7163dd9c-752c-4d1d-a89e-0bdbc7988a8e',
            )
        await loader.delete(entity.id)
        return None

    @classmethod
    async def ExecuteServiceMethod(
        cls,
        coroutine,
        *,
        Error,
        OK=lambda result: result,
    ):
        """
Spustí zadanou asynchronní corutinu a sjednotí zpracování výsledků i chyb.

Metoda obaluje volání asynchronní služby (`coroutine`) a zajišťuje:
- předání úspěšného výsledku callbacku `OK`,
- zachycení databázových chyb (`SQLAlchemyError`),
- zachycení doménových chyb (`ServiceExceptionWithCode`),
- zachycení neočekávaných výjimek včetně informace o místě vzniku.

Args:
    coroutine:
        Awaitable objekt nebo coroutine určená ke spuštění.

    Error:
        Callback volaný při chybě.
        Callback může být synchronní i asynchronní a přijímá pojmenované argumenty
        podle typu chyby (`msg`, `exception`, `exception_type`, `code`, `filename`, `lineno`).

    OK:
        Callback volaný při úspěšném dokončení.
        Výchozí implementace vrací původní výsledek bez úprav.
        Callback přijímá argument `result`.

Returns:
    Výsledek callbacku `OK` při úspěchu nebo callbacku `Error` při chybě.

Handled exceptions:
    sqlalchemy.exc.SQLAlchemyError:
        Databázová chyba obsahující SQLAlchemy specifické informace.

    ServiceExceptionWithCode:
        Aplikační/doménová chyba s vlastním kódem.

    Exception:
        Obecná neočekávaná výjimka. Součástí odpovědi je také
        soubor a číslo řádku, kde chyba vznikla.

Examples:
    return await EventTypeService.ExecuteServiceMethod(

        EventTypeService.Update(
            ctx=info.ServiceCtx,
            entity=event_type
        ),
        Error=EventTypeService.CreateErrorCallback(
            ErrorClass=UpdateError[EventTypeGQLModel],
            code="737a0c8e-62a5-46a2-90ab-c853e1c09798",
            location="event_type_update",
            _input=event_type,
            _entity=EventTypeGQLModel.load_with_loader(info=info, id=event_type.id)
        ),
        OK=EventTypeGQLModel.from_dataclass
    )
        
"""
        try:
            result = await coroutine
            return await cls.call_callback(OK, result)

        except sqlalchemy.exc.SQLAlchemyError as e:
            return await cls.call_callback(
                Error,
                msg=f"Database error: {e} code({getattr(e, 'code', 'unknown')})",
                exception=e,
                code = getattr(e, 'code', 'unknown')
            )

        except ServiceExceptionWithCode as e:
            return await cls.call_callback(
                Error,
                msg=f"Service error: {e} code({e.code})",
                exception=e,
                code=e.code,
            )

        except Exception as e:
            for origin in traceback.extract_tb(e.__traceback__):
                print(f"ERR\t{origin.filename}:{origin.lineno}")

            origin = traceback.extract_tb(e.__traceback__)[-1]
            code = getattr(e, "code", "unknown")

            return await cls.call_callback(
                Error,
                msg=f"{origin.filename}:{origin.lineno} => {type(e).__name__}: {e} code({code})",
                exception=e,
                filename=origin.filename,
                lineno=origin.lineno,
                code=code,
            )

    @classmethod
    async def call_callback(cls, callback, *args, **kwargs):
        print(f"call_callback\n{args}\n{kwargs}")
        safe_kwargs = filter_kwargs_for_callable(callback, kwargs)
        result = callback(*args, **safe_kwargs)
        return await maybe_await(result)

    @classmethod
    async def CreateError(
        cls,
        *,
        ErrorClass,
        code,
        location,
        msg,
        _input=None,
        _entity=None,
        exception,
        filename,
        lineno,
        extraParams=None,
    ):
        _entity=await maybe_await(
            _entity() if callable(_entity) else _entity
        )
        params = {
            "code": code,
            "location": f"{location} (File {filename}, line {lineno})",
            "msg": msg,
            "_input": _input,
            "_entity": _entity,
            **(extraParams or {}),
        }

        safe_params = filter_kwargs_for_callable(ErrorClass, params)
        return ErrorClass(**safe_params)
        
    @classmethod
    def CreateErrorCallback(
        cls,
        *,
        ErrorClass,
        **predefinedParams
    ):
        async def result(**args):
            allParams = {
                **predefinedParams,
                **args
            }
            return await cls.CreateError(
                ErrorClass=ErrorClass,
                **allParams)
        return result