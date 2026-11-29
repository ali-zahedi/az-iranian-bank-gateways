import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Payfa(RestBankMixin, BaseBank):
    _api_key = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://payment.payfa.com/v2/api/Transaction/Request"
        self._payment_url = "https://payment.payfa.ir/v2/api/Transaction/Pay/{}"
        self._verify_api_url = "https://payment.payfa.com/v2/api/Transaction/Verify/{}"

    def get_bank_type(self):
        return BankType.PAYFA

    def set_default_settings(self):
        self._require_settings(["API_KEY"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "callbackUrl": self._get_gateway_callback_url(),
            "mobileNumber": self.get_mobile_number(),
            "invoiceId": str(self.get_tracking_code()),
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
            headers={"X-API-Key": self._api_key, "Content-Type": "application/json"},
        )
        if status_code == 200 and payload.get("paymentId"):
            self._set_reference_number(str(payload["paymentId"]))
        else:
            self._set_transaction_status_text(str(payload.get("title") or payload))
            logging.critical("Payfa gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        payment_id = request.GET.get("paymentId") or request.POST.get("paymentId")
        self._set_reference_number(str(payment_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"paymentId": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            self._verify_api_url.format(self.get_reference_number()),
            headers={"X-API-Key": self._api_key, "Content-Type": "application/json"},
        )
        if status_code == 200 and payload.get("transactionId"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Payfa gateway unapprove payment")
