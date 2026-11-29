import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Novinopay(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://api.novinopay.com/payment/ipg/v2/request"
        self._verify_api_url = "https://api.novinopay.com/payment/ipg/v2/verification"

    def get_bank_type(self):
        return BankType.NOVINOPAY

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "merchant_id": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "callback_url": self._get_gateway_callback_url(),
            "invoice_id": str(self.get_tracking_code()),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
        }
        if self.get_mobile_number():
            data["mobile"] = self.get_mobile_number()
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={"Accept": "application/json"},
        )
        data = payload.get("data") or {}
        if str(payload.get("status")) == "100" and data.get("authority") and data.get("payment_url"):
            self._payment_url = data["payment_url"]
            self._set_reference_number(str(data["authority"]))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload))
            logging.critical("Novinopay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        authority = request.GET.get("Authority") or request.POST.get("Authority")
        self._set_reference_number(str(authority))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "merchant_id": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "authority": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        payment_status = request.GET.get("PaymentStatus") or request.POST.get("PaymentStatus")
        if payment_status is not None and payment_status != "OK":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Accept": "application/json"},
        )
        if str(payload.get("status")) == "100" and (payload.get("data") or {}).get("ref_id"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Novinopay gateway unapprove payment")
