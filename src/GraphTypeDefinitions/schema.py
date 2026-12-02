"""Consumer subgraph schema.

``gql_projects`` is a consumer of the ``gql_ug`` identity provider: the acting
user is resolved by ``uoishelpers.schema.WhoAmIExtension``, which forwards the
JWT to ``GQLUG_ENDPOINT_URL``. There is no local ``readonlyschema`` because this
subgraph does not own the ``me`` query.
"""

from uoishelpers.schema import WhoAmIExtension

from src.GraphTypeDefinitions.schema_factory import create_schema

schema = create_schema(identity_extension=WhoAmIExtension)

__all__ = ['schema']
