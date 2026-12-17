"""Optional parameters for real-time Chat Completions requests."""
import json
import re

from .base import TranslationConfig, normalize_translation_provider, normalized_chat_endpoint

# Match the whole route and model ID. A compatible gateway may use the same
# model name with a different API. In particular, GLM-5.3-Flash requires thinking.
_BOOLEAN_SWITCH = {
    "https://api.siliconflow.cn/v1/chat/completions": {
        "deepseek-ai/DeepSeek-V4.1-Flash", "deepseek-ai/DeepSeek-V4-Flash",
        "Qwen/Qwen3.5-4B", "Qwen/Qwen3.5-35B-A3B", "Qwen/Qwen3-8B",
        "XingChenAGI/Xing4.1-Preview",
    },
    "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions": {
        "qwen-plus", "qwen-flash", "qwen3.5-plus", "qwen3.5-flash",
        "qwen3.6-plus", "qwen3.6-flash", "qwen3.7-plus", "qwen3.7-flash",
    },
}
_DEEPSEEK_MODELS = {"deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro"}
_TYPED_SWITCH = {
    "https://api.deepseek.com/chat/completions": _DEEPSEEK_MODELS,
    "https://api.deepseek.com/v1/chat/completions": _DEEPSEEK_MODELS,
    "https://open.bigmodel.cn/api/paas/v4/chat/completions": {
        "glm-4.7", "glm-4.7-flash", "glm-5", "glm-5.1", "glm-5.2",
    },
}


def non_thinking_options(config: TranslationConfig) -> dict:
    if normalize_translation_provider(config.provider, default="") != "openai_compatible":
        return {}
    endpoint = normalized_chat_endpoint(config.endpoint)
    if config.model in _BOOLEAN_SWITCH.get(endpoint, ()):
        return {"enable_thinking": False}
    if config.model in _TYPED_SWITCH.get(endpoint, ()):
        return {"thinking": {"type": "disabled"}}
    return {}


_OPTION_NAMES = ("max_completion_tokens", "enable_thinking", "thinking")
_UNSUPPORTED = re.compile(r"unsupported|unrecognized|unknown|not supported|does not support|不支持")


def rejected_option(status, body, payload):
    """Only negotiate a named, unsupported option actually sent on this attempt."""
    if status not in (400, 422):
        return None
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    error = data.get("error", data)
    if not isinstance(error, dict):
        return None
    param = error.get("param")
    code = str(error.get("code", "")).lower()
    message = str(error.get("message", "")).lower()
    sent = [field for field in _OPTION_NAMES if field in payload]
    if param:
        field = "thinking" if param == "thinking.type" else param
        if field not in sent:
            return None
        if code in {"unsupported_parameter", "unknown_parameter"} or _UNSUPPORTED.search(message):
            return field
        if field != "max_completion_tokens" and code == "unsupported_value":
            return field
        return None

    # Validation errors may use a JSON path rather than OpenAI's error.param.
    details = data.get("detail")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict) and item.get("type") == "extra_forbidden":
                for field in sent:
                    if item.get("loc") == ["body", field]:
                        return field

    # A bare model/auth error mentioning an option is not a rejection of it.
    message = re.sub(r"\W+", " ", message)
    for field in sent:
        if (re.search(rf"\b(?:unknown|unsupported|unrecognized) (?:request )?"
                      rf"(?:argument|parameter|field) (?:supplied )?{field}\b", message)
                or re.search(rf"\b{field} (?:parameter )?(?:is )?(?:not supported|unsupported)\b", message)
                or re.search(rf"\b(?:does not|doesn t) support (?:the )?(?:(?:parameter|field) )?{field}\b", message)
                or re.search(rf"不支持 *(?:参数 *)?{field}(?![a-z0-9_])", message)):
            return field
    return None
