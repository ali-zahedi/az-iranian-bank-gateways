import json
import logging

import requests

from azbankgateways.exceptions import BankGatewayConnectionError, SettingDoesNotExist


class RestBankMixin:
    """Shared HTTP and settings helpers for REST-based bank gateways."""

    def _require_settings(self, required_keys, optional_keys=None):
        """Load required and optional settings from default_setting_kwargs."""
        for item in required_keys:
            if item not in self.default_setting_kwargs:
                raise SettingDoesNotExist()
            setattr(self, f"_{item.lower()}", self.default_setting_kwargs[item])

        if optional_keys:
            for item, default in optional_keys.items():
                value = self.default_setting_kwargs.get(item, default)
                setattr(self, f"_{item.lower()}", value)

    def _request_json(
        self,
        url,
        data=None,
        headers=None,
        method="POST",
        use_form=False,
        params=None,
    ):
        """Send an HTTP request and return (status_code, parsed_json_or_dict)."""
        try:
            kwargs = {
                "method": method,
                "url": url,
                "headers": headers or {},
                "timeout": self.get_timeout(),
            }
            if params is not None:
                kwargs["params"] = params
            if data is not None:
                if use_form:
                    kwargs["data"] = data
                else:
                    kwargs["json"] = data
            response = requests.request(**kwargs)
        except (requests.Timeout, requests.ConnectionError) as exc:
            logging.exception("Gateway connection error for %s: %s", url, exc)
            raise BankGatewayConnectionError() from exc
        except requests.RequestException as exc:
            logging.exception("Gateway request error for %s: %s", url, exc)
            raise BankGatewayConnectionError() from exc

        try:
            payload = response.json()
        except ValueError:
            payload = {"raw": response.text}

        return response.status_code, payload

    def _save_extra_information(self, data):
        """Persist gateway verification payload on the Bank record."""
        if self._bank is not None:
            self._bank.extra_information = json.dumps(data, ensure_ascii=False, default=str)
            self._bank.save()
