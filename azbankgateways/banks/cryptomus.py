import base64
import hashlib
import json
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Cryptomus(RestBankMixin, BaseBank):
    _merchant_code = None
    _api_key = None
    _currency_code = "USD"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://api.cryptomus.com/v1/payment"
        self._verify_api_url = "https://api.cryptomus.com/v1/payment/info"

    def get_bank_type(self):
        return BankType.CRYPTOMUS

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE", "API_KEY"], optional_keys={"CURRENCY_CODE": "USD"})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _sign_headers(self, data):
        encoded_body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        b64 = base64.b64encode(encoded_body).decode("utf-8")
        sign = hashlib.md5((b64 + self._api_key).encode("utf-8")).hexdigest()
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "merchant": self._merchant_code,
            "sign": sign,
        }

    def get_pay_data(self):
        callback = self._get_gateway_callback_url()
        data = {
            "amount": str(self.get_gateway_amount()),
            "currency": self._currency_code,
            "order_id": str(self.get_tracking_code()),
            "url_return": callback,
            "url_success": callback,
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        data = self.get_pay_data()
        status_code, payload = self._request_json(
            self._token_api_url,
            data=data,
            headers=self._sign_headers(data),
        )
        result = payload.get("result") or {}
        if status_code == 200 and result.get("uuid") and result.get("url"):
            self._payment_url = result["url"]
            self._set_reference_number(str(result["uuid"]))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload))
            logging.critical("Cryptomus gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        order_id = request.GET.get("order_id") or request.POST.get("order_id")
        if order_id:
            self._set_tracking_code(order_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"uuid": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        data = self.get_verify_data()
        status_code, payload = self._request_json(
            self._verify_api_url,
            data=data,
            headers=self._sign_headers(data),
        )
        result = payload.get("result") or {}
        if status_code == 200 and result.get("payment_status") in ("paid", "paid_over"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(result)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Cryptomus gateway unapprove payment")
