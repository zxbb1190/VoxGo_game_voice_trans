from .base import TRANSLATION_PROVIDERS as TRANSLATION_PROVIDERS, normalize_translation_provider
from .google import GoogleCloudProvider
from .local import LocalTranslationProvider
from .openai_compatible import OpenAICompatibleProvider


PROVIDER_CLASSES = {
    "openai_compatible": OpenAICompatibleProvider,
    "google": GoogleCloudProvider,
    "local": LocalTranslationProvider,
}


def create_provider(config, *, history=None):
    provider = normalize_translation_provider(getattr(config, "provider", "openai_compatible"))
    cls = PROVIDER_CLASSES.get(provider, OpenAICompatibleProvider)
    if cls is OpenAICompatibleProvider:
        return cls(config, history=history)
    return cls(config)

