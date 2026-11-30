"""Browser is an Agent execution capability, not a platform-specific scraper.

The Agent uses the shared Playwright session and records verified candidates
through /api/browser/creators. The deterministic provider API must not pretend
it can infer an arbitrary website's selectors or extract people without observing it.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from .base import Provider, ProviderUnavailable


class BrowserProvider(Provider):
    name = 'browser'
    kind = 'free'
    platform = 'mixed'

    def available(self):
        root=Path(os.environ.get('CREATOROPS_BROWSER_STATE') or (Path(__file__).resolve().parents[3]/'console/.state/browser'))
        try:return json.loads((root/'browser.json').read_text()).get('state') in {'ready','working'}
        except (OSError, ValueError):return False

    def search(self, plan, limit):
        raise ProviderUnavailable('网页检索由当前助手通过 Playwright 执行，请把需求交给工作台；无需平台 Token')
