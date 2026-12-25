"""Explicit profile only. An unrecognized value must never enable game rules."""

MOBA = ("moba", "LoL", "Dota2", "Smite", "HotS", "Strife", "MobileLegends")
SHOOTER = ("fps", "Valorant", "CS2", "Apex", "Overwatch", "Fortnite", "Warzone", "PUBG")


def kind(value):
    return "moba" if value in MOBA else "fps" if value in SHOOTER else "general"


def normalize(value):
    return value if kind(value) != "general" else "general"


def selected(translation):
    if (
        getattr(translation, "provider", "") == "local"
        and getattr(translation, "source_lang", "") == "en"
        and getattr(translation, "target_lang", "") == "zh"
        and getattr(translation, "local_model", "opus-mt-en-zh") == "opus-mt-en-zh"
    ):
        return normalize(getattr(translation, "game_scene", "general"))
    return "general"
