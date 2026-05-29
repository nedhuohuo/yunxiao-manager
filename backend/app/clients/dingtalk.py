"""钉钉自定义机器人客户端（加签 + Markdown 推送）。

加签规则：
1. sign_str = f"{timestamp}\n{secret}"
2. HmacSHA256(secret, sign_str) -> Base64 -> urlEncode
3. webhook 后拼接 &timestamp=...&sign=...
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
import urllib.parse

import httpx


class DingTalkError(RuntimeError):
    pass


class DingTalkClient:
    def __init__(self, webhook: str, secret: str = ""):
        if not webhook:
            raise DingTalkError("钉钉 webhook 未配置")
        self._webhook = webhook
        self._secret = secret

    def _signed_url(self) -> str:
        if not self._secret:
            return self._webhook
        timestamp = str(round(time.time() * 1000))
        sign_str = f"{timestamp}\n{self._secret}"
        hmac_code = hmac.new(
            self._secret.encode("utf-8"),
            sign_str.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        sep = "&" if "?" in self._webhook else "?"
        return f"{self._webhook}{sep}timestamp={timestamp}&sign={sign}"

    async def send_markdown(self, title: str, text: str) -> dict:
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": text},
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(self._signed_url(), json=payload)
        data = resp.json()
        if data.get("errcode") not in (0, None):
            raise DingTalkError(
                f"钉钉推送失败: {data.get('errcode')} {data.get('errmsg')}"
            )
        return data
