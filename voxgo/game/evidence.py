"""Post-freeze candidate. Only alters ambiguous rules, requires a second independent cue."""

import re

from . import contextual, extra, scene

CUE = re.compile(
    "\\b(?:respawn|enemy|enemies|cooldown|buff|nerf|ultimate|ults?|ammo|headshot|hp|spike|shield|payload|defuse|healer|healing|heals|healing|flank|revive|spawning|loadout|reloading|reload|weapon|full buy|sniper|armor|point blank|medkit|support hero|genji|winston|lucio|reinhardt|tank diff|dragon pit|gank|turret|creeps|mana|drake|jungler|baron|jungle|one shot|buy phase|site [abc])\\b",
    re.I,
)
AVOID = re.compile(
    "\\b(?:spring|summer|april|june|calendar|shoes?|shoestrings|shoelace|shiny|wear|feet|fashion|shoe store|birthday|party|shoes|leather|coat|taste|sandals|order|high heels|clothes|month|reschedule|date|clothing|invitation|schedule|dress|skirt|foot|trainers|drinks|pay|checkout|round of|coffee|first name|miss may|her name|ticket|boots|heels for|tomorrow|year)\\b",
    re.I,
)
SUSPECT = re.compile("\\b(?:heels|may|mai|manner|manna|sight|causic slow)\\b", re.I)


class Gate:
    def __init__(self):
        self.time = -99.0
        self.game = ""

    def evidence(self, t, g, ts):
        if scene.blocked(t, g) or AVOID.search(t):
            return False
        return bool(CUE.search(t) or (self.game == g and 0 <= ts - self.time <= 3.6))

    def observe(self, t, g, ts):
        if scene.blocked(t, g) or AVOID.search(t) or self.game != g:
            self.time = -99.0
        self.game = g
        if CUE.search(t) and (not (scene.blocked(t, g) or AVOID.search(t))):
            self.time = ts

    def short(self, t, g, ts):
        ok = self.evidence(t, g, ts)
        self.observe(t, g, ts)
        if AVOID.search(t) or (SUSPECT.search(t) and (not ok)):
            return t
        return scene.short(t, g)

    def translate(self, t, g, ts):
        if scene.blocked(t, g) or AVOID.search(t):
            return ""
        if re.search("\\bon (?:me|us)\\b", t, re.I) and (not self.evidence(t, g, ts)):
            return ""
        return scene.translate(t, g) or contextual.tactical(t, g, extra.fuller)
