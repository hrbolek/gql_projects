from __future__ import annotations

import os
import typing

import strawberry
from strawberry.extensions import ParserCache, ValidationCache
from strawberry.schema.config import StrawberryConfig

from src.GraphTypeDefinitions.ApplicationInfo import ApplicationInfo
from src.GraphTypeDefinitions.BaseGQLModel import IDType, Relation
from src.GraphTypeDefinitions.default_resolver import gql_default_resolver
from src.GraphTypeDefinitions.SessionCommitExtension import SessionCommitExtension
from src.GraphTypeDefinitions.Domain_Projects import (
    Mutation_Domain_Projects,
    Query_Domain_Projects,
)
from src.GraphTypeDefinitions.Domain_UG import GroupGQLModel, UserGQLModel
from src.GraphTypeDefinitions.mutation import Mutation
from src.GraphTypeDefinitions.query import Query


ExtensionSpec = typing.Any


def get_production_extensions(*, identity_extension) -> list[ExtensionSpec]:
    """Return production schema extensions.

    ``identity_extension`` differs per deployment profile:

    * ``gql_ug`` (provider) uses its own ``UGWhoAmIExtension`` which resolves
      the user from JWT keys it owns.
    * consumer subgraphs (``gql_office``, ``gql_granting``, ``gql_projects``)
      use ``uoishelpers.schema.WhoAmIExtension`` which forwards the JWT to
      ``GQLUG_ENDPOINT_URL``.
    """

    from uoishelpers.gqlpermissions.RolePermissionSchemaExtension import RolePermissionSchemaExtension
    from uoishelpers.schema import PrometheusExtension, ProfilingExtension

    extensions: list[ExtensionSpec] = [
        SessionCommitExtension,
        identity_extension,
        RolePermissionSchemaExtension,
        PrometheusExtension(prefix="prom"),
        ParserCache(1000),
        ValidationCache(1000),
    ]

    if os.getenv("PROFILING", None) in ["True", "true", True]:
        print("ProfilingExtension is enabled")
        extensions.insert(0, ProfilingExtension)

    return extensions


def create_schema(
    *,
    identity_extension,
    extensions: list[ExtensionSpec] | None = None,
    include_cache_extensions: bool = False,
):
    """Create Strawberry federation schema.

    Parameters
    ----------
    identity_extension:
        Schema extension responsible for resolving the acting user. This is the
        only part that differs between the ``gql_ug`` provider and the consumer
        subgraphs.
    extensions:
        Exact extension list to use. When omitted, production extensions are
        used, including ``identity_extension``.
    include_cache_extensions:
        Convenience flag for tests that pass their own extension list but still
        want ParserCache and ValidationCache appended.
    """

    from uoishelpers.gqlpermissions.ApplyPermissionCheckRoleDirectiveMixin import PermissionCheckRoleDirective

    selected_extensions = (
        list(extensions)
        if extensions is not None
        else get_production_extensions(identity_extension=identity_extension)
    )

    if include_cache_extensions:
        selected_extensions.extend([
            ParserCache(1000),
            ValidationCache(1000),
        ])

    return strawberry.federation.Schema(
        query=Query,
        mutation=Mutation,
        types=[UserGQLModel, GroupGQLModel, IDType],
        config=StrawberryConfig(
            default_resolver=gql_default_resolver,
            info_class=ApplicationInfo,
        ),
        extensions=selected_extensions,
        schema_directives=[Relation, PermissionCheckRoleDirective],
    )
