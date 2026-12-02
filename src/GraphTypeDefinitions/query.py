import strawberry

from src.GraphTypeDefinitions.Domain_Projects import Query_Domain_Projects


@strawberry.type(description='Root query')
class Query(Query_Domain_Projects):
    pass
