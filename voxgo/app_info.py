import sys

APP_NAME = "VoxGo"
APP_VERSION = "0.7.3"
TRIAL_VERSION = "0.7.3-beta.2"
if getattr(sys, "_voxgo_game_trial", False):
    APP_VERSION = TRIAL_VERSION
APP_WEBSITE = "https://voxgo.cn/"
GITHUB_REPOSITORY = "zxbb1190/VoxGo_game_voice_trans"
GITHUB_URL = f"https://github.com/{GITHUB_REPOSITORY}"
GITHUB_ISSUES_URL = f"{GITHUB_URL}/issues/new"
# Populate only with verified community invitation URLs.
KOOK_URL = "https://kook.vip/hr0hMS"
DISCORD_URL = "https://discord.gg/mtnFmUJJ4y"
SERVICE_NAME = "voxgo"
USER_AGENT = f"{APP_NAME}/{APP_VERSION}"
