from app.services.processing.providers.nvidia_provider import (
    NvidiaFlux1DevCatalog,
    NvidiaFlux1KontextDevProvider,
    NvidiaFlux1SchnellCatalog,
    NvidiaFlux2KleinProvider,
    NvidiaFlux3KleinProvider,
    NvidiaQwenImageEdit2509Catalog,
    NvidiaQwenImageEdit2511Catalog,
    NvidiaQwenImageEditProvider,
)
from app.services.processing.providers.replicate_provider import ReplicateRealEsrganProvider
from app.services.processing.providers.stability_provider import (
    StabilityConservativeProvider,
    StabilityCreativeProvider,
    StabilityFastProvider,
)

__all__ = [
    "NvidiaFlux1DevCatalog",
    "NvidiaFlux1KontextDevProvider",
    "NvidiaFlux1SchnellCatalog",
    "NvidiaFlux2KleinProvider",
    "NvidiaFlux3KleinProvider",
    "NvidiaQwenImageEdit2509Catalog",
    "NvidiaQwenImageEdit2511Catalog",
    "NvidiaQwenImageEditProvider",
    "ReplicateRealEsrganProvider",
    "StabilityConservativeProvider",
    "StabilityCreativeProvider",
    "StabilityFastProvider",
]
