import logging
from pathlib import Path
from typing import cast

from mopidy import config, exceptions, ext
from mopidy.config import ConfigSchema

logger = logging.getLogger(__name__)


class Extension(ext.Extension):
    dist_name = "mopidy-http"
    ext_name = "http"

    def get_default_config(self) -> str:
        return config.read(Path(__file__).parent / "ext.conf")

    def get_config_schema(self) -> ConfigSchema:
        schema = super().get_config_schema()
        schema["hostname"] = config.Hostname()
        schema["port"] = config.Port()
        schema["static_dir"] = config.Deprecated()
        schema["zeroconf"] = config.String(optional=True)
        schema["allowed_origins"] = config.List(
            optional=True,
            unique=True,
            subtype=config.String(transformer=lambda x: x.lower()),
        )
        schema["csrf_protection"] = config.Boolean(optional=True)
        schema["default_app"] = config.String(optional=True)
        return schema

    def validate_environment(self) -> None:
        try:
            import tornado.web  # noqa: F401, PLC0415 (Imported to test if available)
        except ImportError as exc:
            msg = "tornado library not found"
            raise exceptions.ExtensionError(msg) from exc

    def setup(self, registry: ext.Registry) -> None:
        from .actor import HttpFrontend  # noqa: PLC0415
        from .handlers import make_mopidy_app_factory  # noqa: PLC0415
        from .types import HttpApp, HttpAsgi, HttpStatic  # noqa: PLC0415

        HttpFrontend.apps = cast(list[HttpApp], registry["http:app"])
        HttpFrontend.statics = cast(list[HttpStatic], registry["http:static"])
        HttpFrontend.asgis = cast(list[HttpAsgi], registry["http:asgi"])

        registry.add("frontend", HttpFrontend)
        registry.add(
            "http:app",
            {
                "name": "mopidy",
                "factory": make_mopidy_app_factory(
                    apps=cast(list[HttpApp], registry["http:app"]),
                    statics=cast(list[HttpStatic], registry["http:static"]),
                    asgis=cast(list[HttpAsgi], registry["http:asgi"]),
                ),
            },
        )
