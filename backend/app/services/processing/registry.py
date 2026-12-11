from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ValidationError
from app.models.audit import AppSetting
from app.models.user import User
from app.services.processing.base import BaseImageProcessingProvider
from app.services.processing.local_provider import LocalProcessingProvider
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
from app.services.processing.schemas.provider import ProviderStatus

LEGACY_ALIASES = {
    "local_opencv": "local:local-processing",
    "local": "local:local-processing",
}


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: Dict[str, BaseImageProcessingProvider] = {}
        ordered: List[BaseImageProcessingProvider] = [
            LocalProcessingProvider(),
            # NVIDIA Category A: Hosted Image-Editing API Available (Selectable)
            NvidiaQwenImageEditProvider(),
            NvidiaFlux1KontextDevProvider(),
            NvidiaFlux2KleinProvider(),
            NvidiaFlux3KleinProvider(),
            # NVIDIA Category B: Downloadable / Self-Hosted Only (Non-Selectable)
            NvidiaQwenImageEdit2509Catalog(),
            NvidiaQwenImageEdit2511Catalog(),
            # NVIDIA Category C: Hosted Generation-Only (Non-Selectable)
            NvidiaFlux1DevCatalog(),
            NvidiaFlux1SchnellCatalog(),
            # Stability AI (Preserved)
            StabilityConservativeProvider(),
            StabilityCreativeProvider(),
            StabilityFastProvider(),
            # Replicate (Preserved)
            ReplicateRealEsrganProvider(),
        ]
        for p in ordered:
            self._providers[p.provider_id] = p

    def normalize_provider_id(
        self,
        provider_id: Optional[str] = None,
        provider_name: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> str:
        if provider_name and model_name:
            candidate = f"{provider_name.strip()}:{model_name.strip()}"
            return LEGACY_ALIASES.get(candidate, candidate)
        if provider_id:
            clean = provider_id.strip()
            return LEGACY_ALIASES.get(clean, clean)
        return "local:local-processing"

    def get_provider(self, provider_id: str) -> BaseImageProcessingProvider:
        canonical = self.normalize_provider_id(provider_id=provider_id)
        provider = self._providers.get(canonical)
        if not provider:
            raise ValidationError(f"Unknown processing provider '{provider_id}'.", code="unknown_provider")
        return provider

    def get_provider_by_pair(self, provider_name: str, model_name: str) -> BaseImageProcessingProvider:
        return self.get_provider(f"{provider_name}:{model_name}")

    def resolve_active_selection(self, db: Session) -> Tuple[str, str]:
        settings = get_settings()
        prov_row = db.query(AppSetting).filter(AppSetting.key == "active_ai_provider").first()
        model_row = db.query(AppSetting).filter(AppSetting.key == "active_ai_model").first()

        prov = str(prov_row.value_json) if prov_row and prov_row.value_json else settings.AI_ACTIVE_PROVIDER
        model = str(model_row.value_json) if model_row and model_row.value_json else settings.AI_ACTIVE_MODEL

        canonical = self.normalize_provider_id(provider_name=prov, model_name=model)
        if canonical not in self._providers or not self._providers[canonical].selectable:
            return "local", "local-processing"
        provider = self._providers[canonical]
        return provider.provider_name, provider.model_name

    def get_active_provider(self, db: Session) -> BaseImageProcessingProvider:
        prov, model = self.resolve_active_selection(db)
        return self.get_provider_by_pair(prov, model)

    def set_active_selection(
        self,
        db: Session,
        *,
        provider_name: str,
        model_name: str,
        actor: User,
    ) -> ProviderStatus:
        provider = self.get_provider_by_pair(provider_name, model_name)
        if not provider.selectable:
            _, reason = provider.validate_configuration()
            raise ValidationError(
                reason or f"Model '{provider.display_name}' cannot be selected for hosted image enhancement.",
                code="model_not_selectable",
            )

        for key, val, desc in [
            (
                "active_ai_provider",
                provider.provider_name,
                "Single active image-processing provider (local, nvidia, stability, replicate).",
            ),
            (
                "active_ai_model",
                provider.model_name,
                "Single active model identifier for the active provider.",
            ),
            (
                "active_processing_provider",
                provider.provider_id,
                "Legacy alias for active processing provider.",
            ),
        ]:
            row = db.query(AppSetting).filter(AppSetting.key == key).first()
            if row:
                row.value_json = val
                row.updated_by_id = actor.id
            else:
                db.add(AppSetting(key=key, value_json=val, description=desc, updated_by_id=actor.id))

        db.flush()
        return provider.get_provider_status(is_active=True)

    def list_provider_statuses(self, db: Session) -> List[ProviderStatus]:
        active_prov, active_model = self.resolve_active_selection(db)
        active_id = f"{active_prov}:{active_model}"
        return [
            p.get_provider_status(is_active=(p.provider_id == active_id))
            for p in self._providers.values()
        ]

    def validate_active_provider_for_execution(
        self,
        db: Session,
        *,
        requested_provider_id: Optional[str] = None,
        requested_provider_name: Optional[str] = None,
        requested_model_name: Optional[str] = None,
    ) -> BaseImageProcessingProvider:
        active_prov, active_model = self.resolve_active_selection(db)
        active_id = f"{active_prov}:{active_model}"

        if requested_provider_id or (requested_provider_name and requested_model_name):
            req_id = self.normalize_provider_id(
                provider_id=requested_provider_id,
                provider_name=requested_provider_name,
                model_name=requested_model_name,
            )
            req_provider = self.get_provider(req_id)
            if not req_provider.selectable:
                _, reason = req_provider.validate_configuration()
                raise ValidationError(
                    reason or f"Model '{req_provider.display_name}' cannot be selected for hosted image enhancement.",
                    code="model_not_selectable",
                )
            if req_id != active_id:
                raise ConflictError(
                    f"Single active provider policy enforced: active engine is '{active_id}', "
                    f"cannot execute '{req_id}'. Switch the active engine first.",
                    code="provider_mismatch",
                )

        provider = self.get_provider(active_id)
        if not provider.selectable:
            _, reason = provider.validate_configuration()
            raise ValidationError(
                reason or f"Model '{provider.display_name}' is not selectable.",
                code="model_not_selectable",
            )

        configured, reason = provider.validate_configuration()
        if not configured:
            raise ValidationError(
                reason or f"Active provider '{provider.display_name}' is not configured.",
                code="provider_unavailable",
            )
        return provider


provider_registry = ProviderRegistry()
