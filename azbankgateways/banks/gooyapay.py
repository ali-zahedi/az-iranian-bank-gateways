import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Gooyapay(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)
        self._token_api_url = "https://gooyapay.ir/webservice/rest/PaymentRequest"
        self._payment_url = "https://gooyapay.ir/startPay/{}"
        self._verify_api_url = "https://gooyapay.ir/webservice/rest/PaymentVerification"

    def get_bank_type(self):
        return BankType.GOOYAPAY

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "MerchantID": self._merchant_code,
            "Amount": int(self.get_gateway_amount()),
            "InvoiceID": str(self.get_tracking_code()),
            "Description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "FullName": "",
            "Email": "",
            "Mobile": self.get_mobile_number() or "",
            "CallbackURL": self._get_gateway_callback_url(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data())
        self._set_transaction_status_text(str(payload.get("Message", "")))
        if payload.get("Status") == 100 and payload.get("Authority"):
            self._set_reference_number(str(payload["Authority"]))
        else:
            logging.critical("Gooyapay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "Gooyapay purchase failed")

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
            "MerchantID": self._merchant_code,
            "Authority": self.get_reference_number(),
            "Amount": int(self.get_gateway_amount()),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        status_param = request.GET.get("PaymentStatus") or request.POST.get("PaymentStatus")
        if status_param != "OK":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(self._verify_api_url, data=self.get_verify_data())
        if payload.get("Status") == 100:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Gooyapay gateway unapprove payment")
