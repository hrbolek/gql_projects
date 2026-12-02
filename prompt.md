Mám tento kód, který představuje specifickou vývojovou verzi.



Je to backend aplikace založená na 

- vrstvě SQL data (postgres + sqlalchemy)

- vrstvě asynchronních dataloaderů, přes které jdou všechny databázové dotazy a které dělají lokální cache a globální cache (valkey)

- vrstvě service, která obsluhuje požadavky resolverů

- vrstvě gql typů s queries, mutations a odpovídajících resolverů



Existují BaseTypes

- pro základní DBModel, 

  - který je postaven jako dataclass

  - který nese základní atributy id, created, changed, createdby_id, changedby_id, rbacobject_id

- pro základní service

- pro základní gql typ (musí být interface)



Kompletní backend je připraven pro integraci pod apollo federací a rozšiřuje další prvky federace, typicky

- UserGQLModel



GQL má specifický kontext ApplicationInfo

GQL typy by měly mít vnitřní / neveřejný atribut __data, který nese db entitu,

podle toho by mělo schéma mít definovaný odpovídající default resolver



Je snaha jednotlivé prvky seskupovat do domén, aby v budoucnu bylo jednoduché provést kompozici zdrojových kódů a vytvořit tak jediný kód pro celou federaci, pokud je federace tvořena jen python kontejnery



Build Docker images má být založen (spolu s github workflow) na kombinaci s python kontejnery verzí 12, 13, 14 a podverzemi (trixie, bookworm, ...)



vytvoř (odvoď) mi studenskou základnu pro projekt, aby studenti nadefinovali db modely v příslušné doméně a bylo jednoduché odvodit odpovídající doplnění prvků (LoaderMap),

Services, GQLTypes



Potřebuješ ještě nějaká doplnění? jak bys převykládal toto zadání?


__data je atribut, který se má naplnit v konstruktoru GQLTypu, aby zbytečně nedocházelo k transformaci dat přes dataclass dict, pojmenuj jej vhodně podle vlastní úvahy, změň logiku konstruktorů

GQL typy, services mají by explicitně definovány, 

LoaderMap taktéž explicitně definována

RBAC je sada helperů, které umožňují deklarativně určit přístupová práva, 

verze kontejnerů jsou nyní v dockerhub definované ve více variantách pro jednu python verzi, odtud dovozuji, že je vhodné v github workflow pomocí matrix připravit pro jeden gqlendpoint více image verzí



Já chci nyní vytvořit demonstrační platformu, na základě které jsou studenti schopni pokrýt definovanou doménu, například klasifikace, věda a výzkum apod.


ohledně vazeb mezi vrstavami DB (loader) / service / gqltype bych rád měl anotaci na bázi Protocol, aby decoupling byl co nejsilnější

ok, pojď mi vytvořit základní projekt, kde jsou DB modely, Event, EventInvitation (vazba Event - User se stavem),

nezapomeň, že UserGQLModel je externí entita z hlediska apollo federace


v gql vrstvě nikdy nesmí být odkaz na db vrstvu a to ani typově





filtry pro page resolvery (where parametr) musi byt vzdy



@createInputs2

class FinanceInputFilter:

    name: str

    name_en: str

    description: str

    finance_type_id: IDType

    masterfinance_id: IDType

    id: IDType



BaseService musí mít následující metodu, která umožní "obalení" volání metody u příslušné service a 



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

            print(f"ERR\tresult = {result}")

            print(f"ERR\tOK = {OK}")

            print(f"ERR\tError = {Error}")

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



je důležitá pro encapsulation v rámci resolverů



tam by měl vzniknou při implementaci mutace tento vzor



@strawberry.interface(

    description="""ProjectDependency mutations"""

)

class ProjectDependencyMutation:

    from .ProjectGQLModel import ProjectGQLModel

    @strawberry.mutation(

        description="""Make a projectdependency""",

        permission_classes=[

            OnlyForAuthentized

            # SimpleInsertPermission[ProjectGQLModel](roles=["administrátor"])

        ],

        extensions=[

            UserAccessControlExtension[InsertError, ProjectDependencyGQLModel](

                roles=[

                    "administrátor"

                ]

            ),

            UserRoleProviderExtension[InsertError, ProjectDependencyGQLModel](),

            RbacProviderExtension[InsertError, ProjectDependencyGQLModel](),

            LoadDataExtension[InsertError, ProjectDependencyGQLModel](

                getLoader=ProjectGQLModel.getLoader,

                primary_key_name="previous_id"

            )

        ],

    )

    async def project_dependency_insert(

        self,

        info: ApplicationInfo,

        project_dependency: ProjectDependencyInsertGQLModel,

        db_row: typing.Any,

        rbacobject_id: IDType,

        user_roles: typing.List[dict],

    ) -> typing.Union[ProjectDependencyGQLModel, InsertError[ProjectDependencyGQLModel]]:

        from .ProjectGQLModel import ProjectGQLModel

        project_dependency.rbacobject_id = rbacobject_id

        ProjectDependencyService = info.ServiceCtx.Services.ProjectDependencyService

        result = await ProjectDependencyService.ExecuteServiceMethod(

            ProjectDependencyService.Create(

                ctx=info.ServiceCtx,

                entity=project_dependency

            ),

            OK=lambda result: ProjectDependencyGQLModel.from_dataclass(result),

            Error=lambda msg: InsertError[ProjectDependencyGQLModel](

                msg=msg,

                _input=project_dependency,

                code="3a9b8eb5-88c9-4432-9c0c-a48c53a43179",

                location="ProjectDependencyMutation.project_dependency_insert"

            )

        )

        return result