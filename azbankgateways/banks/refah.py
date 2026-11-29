import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Refah(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _terminal_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://pna.shaparak.ir/refipg/api/purchase"
        self._payment_url = "https://pna.shaparak.ir/refui"
        self._verify_api_url = "https://pna.shaparak.ir/refipg/api/confirm-transaction"

    def get_bank_type(self):
        return BankType.REFAH

    def set_default_settings(self):
        self._require_settings(["USERNAME", "PASSWORD", "TERMINAL_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "userName": self._username,
            "password": self._password,
            "amount": int(self.get_gateway_amount()),
            "callBack": self._get_gateway_callback_url(),
            "celNo": self.get_mobile_number(),
            "additionalData": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "terminalNumber": self._terminal_code,
            "orderId": str(self.get_tracking_code()),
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
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        token = (payload.get("data") or {}).get("token")
        if status_code == 200 and payload.get("success") and token:
            self._set_reference_number(str(token))
        else:
            errors = payload.get("errors") or []
            msg = errors[0].get("message") if errors else str(payload)
            self._set_transaction_status_text(str(msg))
            logging.critical("Refah gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.GET.get("Token") or request.POST.get("Token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "userName": self._username,
            "password": self._password,
            "amount": int(self.get_gateway_amount()),
            "token": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        rrn = request.GET.get("RRN") or request.POST.get("RRN") or 0
        status = request.GET.get("status") or request.POST.get("status")
        if int(rrn) <= 0 or str(status) != "0":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        status_code, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        if status_code == 200 and payload.get("success"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Refah gateway unapprove payment")
