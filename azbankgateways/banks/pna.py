import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Pna(RestBankMixin, BaseBank):
    _corporation_pin = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://pna.shaparak.ir/mhipg/api/Payment/NormalSale"
        self._payment_url = "https://pna.shaparak.ir/mhui/home/index/{}"
        self._verify_api_url = "https://pna.shaparak.ir/mhipg/api/Payment/confirm"

    def get_bank_type(self):
        return BankType.PNA

    def set_default_settings(self):
        self._require_settings(["CORPORATION_PIN"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "CorporationPin": self._corporation_pin,
            "Amount": int(self.get_gateway_amount()),
            "OrderId": int(self.get_tracking_code()),
            "CallBackUrl": self._get_gateway_callback_url(),
            "AdditionalData": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
        }
        if self.get_mobile_number():
            data["Originator"] = self.get_mobile_number()
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json"},
        )
        self._set_transaction_status_text(payload.get("message") or payload.get("title") or "")
        if str(payload.get("status")) == "0" and payload.get("token"):
            self._set_reference_number(str(payload["token"]))
        else:
            logging.critical("PNA gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "PNA purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = (
            request.GET.get("Token")
            or request.GET.get("token")
            or request.POST.get("Token")
            or request.POST.get("token")
        )
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "CorporationPin": self._corporation_pin,
            "Token": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        status = str(payload.get("status", ""))
        rrn = str(payload.get("rrn", "0"))
        if status in ("0", "2") and rrn != "0":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("PNA gateway unapprove payment")
