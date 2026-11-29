import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import SettingDoesNotExist
from azbankgateways.exceptions.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class IranDargah(RestBankMixin, BaseBank):
    _api_key = None
    _sandbox = False

    def __init__(self, **kwargs):
        self._gateway_url = ""
        kwargs.setdefault("SANDBOX", 0)
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._sandbox = bool(kwargs.get("SANDBOX", 0))

        base_url = "https://sandbox.irandargah.com" if self._sandbox else "https://api.irandargah.com"
        self._payment_url = f"{base_url}/v2/payments"
        self._verify_url = f"{base_url}/v2/verifications"

    def get_bank_type(self):
        return BankType.IRANDARGAH

    def set_default_settings(self):
        api_key = self.default_setting_kwargs.get("API_KEY") or self.default_setting_kwargs.get(
            "MERCHANT_CODE"
        )
        if not api_key:
            raise SettingDoesNotExist("API_KEY or MERCHANT_CODE not in settings")
        self._api_key = api_key

    def _headers(self):
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _get_gateway_payment_url_parameter(self):
        return self._gateway_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "callback_url": self._get_gateway_callback_url(),
            "order_id": str(self.get_tracking_code()),
        }
        if self.get_mobile_number():
            data["mobile"] = self.get_mobile_number()
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, result = self._request_json(
            self._payment_url,
            data=self.get_pay_data(),
            headers=self._headers(),
        )
        data = result.get("data") or {}
        msg = result.get("message") or (result.get("error") or {}).get("message") or "no message"
        self._set_transaction_status_text(msg)

        authority = data.get("authority")
        gateway_url = data.get("gateway_url") or data.get("payment_url")
        if status_code in (200, 201) and result.get("success") and authority and gateway_url:
            self._gateway_url = gateway_url
            self._set_reference_number(str(authority))
        else:
            logging.critical("IranDargah reject payment: %s", msg)
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        authority = request.GET.get("authority") or request.POST.get("authority")
        self._set_reference_number(str(authority))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "authority": self.get_reference_number(),
            "amount": int(self.get_gateway_amount()),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, result = self._request_json(
            self._verify_url,
            data=self.get_verify_data(),
            headers=self._headers(),
        )
        msg = result.get("message") or (result.get("error") or {}).get("message") or "no message"
        self._set_transaction_status_text(msg)

        if status_code in (200, 201) and result.get("success"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(result)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("IranDargah verify failed: %s", msg)
