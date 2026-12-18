import threading
import time
from dataclasses import replace

from loguru import logger

from voxgo.app_info import USER_AGENT
from voxgo.update.checker import (
    UpdateCheckResult,
    UpdateSettings,
    check_for_update,
    normalize_update_channel,
    should_check_for_update,
)


class UpdateRuntime:
    def __init__(self, app_version: str, get_config, migrate_defaults, save_settings, notify_user):
        self._app_version = app_version
        self._get_config = get_config
        self._migrate_defaults = migrate_defaults
        self._save_settings = save_settings
        self._notify_user = notify_user
        self._thread = None
        self._lock = threading.Lock()
        self._checking = False
        self._manual_requested = False

    def snapshot_settings(self) -> UpdateSettings:
        config = self._get_config()
        self._migrate_defaults(config)
        return UpdateSettings(
            enabled=bool(getattr(config.update, "enabled", True)),
            channel=normalize_update_channel(getattr(config.update, "channel", "stable")),
            last_check_at=float(getattr(config.update, "last_check_at", 0) or 0),
            ignored_version=str(getattr(config.update, "ignored_version", "") or "")
            .strip()
            .lstrip("v"),
            manifest_url=str(getattr(config.update, "manifest_url", "") or "").strip(),
        )

    def request(self, manual: bool, overlay, is_stopping, *, startup=False) -> bool:
        if is_stopping():
            return False
        if not manual and not startup and not should_check_for_update(self._get_config().update):
            return False
        settings = self.snapshot_settings()
        if not manual and not settings.enabled:
            return False
        if manual and overlay:
            overlay.set_update_checking(True)
        with self._lock:
            if self._checking:
                # A click while the background download runs still deserves a manual result.
                self._manual_requested |= manual
                return False
            self._checking = True
            self._manual_requested = manual
        self._thread = threading.Thread(
            target=self._run,
            args=(settings, bool(manual), overlay, is_stopping),
            name="update-check",
            daemon=True,
        )
        self._thread.start()
        return True

    def _run(self, settings: UpdateSettings, manual: bool, overlay, is_stopping):
        try:
            result = self._check(settings, manual, is_stopping)
            config = self._get_config()
            config.update.last_check_at = float(result.checked_at or time.time())
            self._save_settings()
        except Exception as exc:
            result = UpdateCheckResult("error", message=str(exc))
        finally:
            with self._lock:
                manual = manual or self._manual_requested
                self._checking = False
        if manual and result.status == "ignored" and result.update:
            result = replace(result, status="available", message="")
        logger.info("更新检查完成: status={}, message={}", result.status, result.message)
        if overlay and not is_stopping():
            overlay.handle_update_check_result(result, manual)
        if manual and result.status == "error" and not is_stopping():
            self._notify_user("更新检查失败", result.message, "错误")

    def _check(self, settings, manual, is_stopping):
        try:
            result = check_for_update(
                self._app_version,
                settings,
                manual=manual,
                user_agent=USER_AGENT,
            )
        except Exception as exc:
            result = UpdateCheckResult("error", message=str(exc))

        if result.status in ("current", "available") and (manual or settings.enabled) and not is_stopping():
            from voxgo.update.patch_client import check_patch
            try:
                def cancelled():
                    return is_stopping() or (settings.enabled and not self._get_config().update.enabled)

                if result.status == "available":
                    patch = check_patch(self._app_version, settings, cancelled, product_version=result.update.latest)
                    if patch and patch.status == "patch_ready":
                        result = replace(patch, update=result.update)
                else:
                    result = check_patch(self._app_version, settings, cancelled) or result
            except Exception as exc:
                logger.warning("Patch check failed: {}", exc)
                if result.status == "current":
                    result = UpdateCheckResult("patch_error")
        return result

    def ignore_version(self, version: str):
        config = self._get_config()
        config.update.ignored_version = str(version or "").strip().lstrip("v")
        self._save_settings()
        logger.info("已忽略更新版本: v{}", config.update.ignored_version)
