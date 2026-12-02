from __future__ import annotations

import typing

import strawberry

from src.ServiceDefinitions.ServiceContext import ServiceContext


class ApplicationInfo(strawberry.Info):
    """Strawberry ``Info`` used by every resolver in this project.

    This subgraph is a *consumer* of the ``gql_ug`` identity provider:
    ``uoishelpers.schema.WhoAmIExtension`` writes ``context["user"]`` and
    ``context["ug_client"]`` **after** ``SessionCommitExtension`` has created the
    ``ServiceContext``. ``ServiceCtx`` is therefore built lazily on first access
    so it always observes the resolved user.
    """

    @property
    def ServiceCtx(self) -> ServiceContext:
        context = self.context

        service_ctx = getattr(context, 'ServiceCtx', None)
        if isinstance(service_ctx, ServiceContext):
            return service_ctx

        if isinstance(context, ServiceContext):
            return context

        get = getattr(context, 'get', None)
        if get is not None:
            service_ctx = get('ServiceCtx') or get('service_ctx')
            if isinstance(service_ctx, ServiceContext):
                return service_ctx

            service_ctx = ServiceContext(
                loaders=get('loaders'),
                user=get('user'),
                ug_client=get('ug_client'),
                request=get('request'),
                session=get('session'),
            )
            try:
                context['ServiceCtx'] = service_ctx
                context['service_ctx'] = service_ctx
            except TypeError:
                pass
            return service_ctx

        raise RuntimeError('GraphQL context does not contain ServiceContext')

    @property
    def loaders(self):
        try:
            return self.ServiceCtx.loaders
        except RuntimeError:
            context = self.context
            get = getattr(context, 'get', None)
            loaders = get('loaders') if get is not None else None
            if loaders is None:
                raise
            return loaders

    @property
    def user(self) -> typing.Any:
        try:
            return self.ServiceCtx.user
        except RuntimeError:
            context = self.context
            get = getattr(context, 'get', None)
            return get('user') if get is not None else None
