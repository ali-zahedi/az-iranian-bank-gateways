import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Etebarino(RestBankMixin, BaseBank):
    _merchant_code = None
    _terminal_code = None
    _username = None
    _password = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://api.etebarino.com/public/merchant/request-payment"
        self._payment_url = "https://panel.etebarino.com/gateway/public/ipg"
        self._verify_api_url = "https://api.etebarino.com/public/merchant/verify-payment"

    def get_bank_type(self):
        return BankType.ETEBARINO

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE", "TERMINAL_CODE", "USERNAME", "PASSWORD"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "terminalCode": self._terminal_code,
            "terminalUser": self._username,
            "merchantCode": self._merchant_code,
            "terminalPass": self._password,
            "merchantRefCode": str(self.get_tracking_code()),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "returnUrl": self._get_gateway_callback_url(),
            "paymentItems": [],
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json"},
        )
        token = payload.get("raw") if isinstance(payload, dict) and "raw" in payload else payload
        if status_code == 200 and token:
            self._set_reference_number(str(token).strip().strip('"'))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Etebarino gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.GET.get("token") or request.POST.get("token")
        if token:
            self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "terminalCode": self._terminal_code,
            "terminalUser": self._username,
            "merchantCode": self._merchant_code,
            "terminalPass": self._password,
            "merchantRefCode": str(self.get_tracking_code()),
            "referenceCode": request.GET.get("referenceCode") or request.POST.get("referenceCode"),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        if status_code == 200:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Etebarino gateway unapprove payment")
