import strawberry

from src.GraphTypeDefinitions.Domain_Projects import Mutation_Domain_Projects


@strawberry.type(description='Root mutation')
class Mutation(Mutation_Domain_Projects):
    pass
