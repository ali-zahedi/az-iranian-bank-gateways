import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Atipay(RestBankMixin, BaseBank):
    _api_key = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://mipg.atipay.net/v1/get-token"
        self._payment_url = "https://mipg.atipay.net/v1/redirect-to-gateway"
        self._verify_api_url = "https://mipg.atipay.net/v1/verify-payment"

    def get_bank_type(self):
        return BankType.ATIPAY

    def set_default_settings(self):
        self._require_settings(["API_KEY"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def get_pay_data(self):
        data = {
            "apiKey": self._api_key,
            "redirectUrl": self._get_gateway_callback_url(),
            "invoiceNumber": str(self.get_tracking_code()),
            "amount": int(self.get_gateway_amount()),
            "cellNumber": self.get_mobile_number(),
        }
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
        if payload.get("status") == 1 and payload.get("token"):
            self._set_reference_number(str(payload["token"]))
        else:
            msg = payload.get("errorDescription") or payload.get("faMessage") or "Atipay purchase failed"
            self._set_transaction_status_text(msg)
            logging.critical("Atipay gateway reject payment")
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        tracking_code = request.POST.get("reservationNumber") or request.GET.get("reservationNumber")
        if tracking_code:
            self._set_tracking_code(tracking_code)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        ref_num = request.POST.get("referenceNumber") or request.GET.get("referenceNumber")
        return {
            "apiKey": self._api_key,
            "referenceNumber": ref_num,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        state = request.POST.get("state") or request.GET.get("state")
        if state != "OK":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        if payload.get("amount") and int(payload["amount"]) == int(self.get_gateway_amount()):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Atipay gateway unapprove payment")
