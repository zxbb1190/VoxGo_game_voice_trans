"""Proxy policy shared by the settings test, translation and background HTTP clients."""
from dataclasses import dataclass
from ipaddress import ip_address
import re
import threading
import urllib.request
from urllib.parse import urlsplit


def loopback(host):
    if (host or '').lower().rstrip('.') == 'localhost':
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class ProxySettings:
    mode: str = 'system'
    host: str = '127.0.0.1'
    port: int = 7890

    @classmethod
    def from_config(cls, settings):
        return cls(getattr(settings, 'proxy_mode', 'system'), getattr(settings, 'proxy_host', '127.0.0.1'),
                   getattr(settings, 'proxy_port', 7890))

    def for_url(self, url):
        target = urlsplit(str(url))
        if loopback(target.hostname) or self.mode == 'direct':
            return None
        if self.mode == 'system':
            if urllib.request.proxy_bypass(target.hostname or ''):
                return None
            proxies = urllib.request.getproxies()
            return proxies.get(target.scheme) or proxies.get('all')
        host = str(self.host or '').strip()
        if host.startswith('[') and host.endswith(']'):
            host = host[1:-1]
        try:
            address = ip_address(host)
        except ValueError:
            if not re.fullmatch(r'[a-zA-Z0-9_-]+(?:[.][a-zA-Z0-9_-]+)*', host):
                raise ValueError('Invalid proxy host')
        else:
            host = f'[{address}]' if address.version == 6 else str(address)
        if self.mode != 'manual' or type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError('Invalid proxy configuration')
        return f'http://{host}:{self.port}'

    def request_options(self, url):
        proxy = self.for_url(url)
        return {'proxy': proxy} if proxy else {}


_active = ProxySettings()


def configure_proxy(config):
    global _active
    _active = ProxySettings.from_config(config)


class _ProxyHandler(urllib.request.ProxyHandler):
    def __init__(self):
        super().__init__({'https': '', 'http': ''})

    def proxy_open(self, req, proxy, scheme):
        policy = _active
        proxy = policy.for_url(req.full_url)
        if proxy is None:
            return None
        if policy.mode == 'system':
            return super().proxy_open(req, proxy, scheme)
        req.set_proxy(urlsplit(proxy).netloc, 'http')
        return None


def build_opener(*handlers):
    return urllib.request.build_opener(_ProxyHandler(), *handlers)


def urlopen(request, **kwargs):
    return build_opener().open(request, **kwargs)

_hub_lock = threading.Lock()
_hub_configured = False


def configure_hub_downloads():
    """Route Hugging Face redirects and model files through the current VoxGo policy."""
    global _hub_configured
    with _hub_lock:
        if _hub_configured:
            return
        from huggingface_hub import constants, set_client_factory
        from huggingface_hub.utils import _http

        # The pinned release uses httpx2. Older supported environments use httpx.
        http = getattr(_http, 'httpx2', None) or _http.httpx

        class RoutedTransport(http.BaseTransport):
            def __init__(self):
                self.transports = {}
                self.lock = threading.Lock()

            def handle_request(self, request):
                proxy = _active.for_url(request.url)
                with self.lock:
                    if proxy not in self.transports:
                        self.transports[proxy] = http.HTTPTransport(proxy=proxy, trust_env=False)
                    transport = self.transports[proxy]
                return transport.handle_request(request)

            def close(self):
                for transport in self.transports.values():
                    transport.close()

        def client():
            return http.Client(transport=RoutedTransport(), trust_env=False, follow_redirects=True,
                               event_hooks={'request': [_http.hf_request_event_hook]}, timeout=None)

        # The native Xet downloader opens separate connections outside the SDK client.
        constants.HF_HUB_DISABLE_XET = True
        set_client_factory(client)
        _hub_configured = True
