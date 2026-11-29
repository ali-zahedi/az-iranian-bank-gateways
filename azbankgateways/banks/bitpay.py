import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Bitpay(RestBankMixin, BaseBank):
    _api_token = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://bitpay.ir/payment/gateway-send"
        self._payment_url = "https://bitpay.ir/payment/gateway-{}-get"
        self._verify_api_url = "https://bitpay.ir/payment/gateway-result-second"

    def get_bank_type(self):
        return BankType.BITPAY

    def set_default_settings(self):
        self._require_settings(["API_TOKEN"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "api": self._api_token,
            "amount": int(self.get_gateway_amount()),
            "redirect": self._get_gateway_callback_url(),
            "factorId": str(self.get_tracking_code()),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        raw = payload.get("raw") if isinstance(payload, dict) and "raw" in payload else payload
        try:
            id_get = int(str(raw).strip())
        except (TypeError, ValueError):
            id_get = -1
        if id_get > 0:
            self._set_reference_number(str(id_get))
        else:
            self._set_transaction_status_text(str(raw))
            logging.critical("Bitpay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        id_get = request.GET.get("id_get") or request.POST.get("id_get")
        self._set_reference_number(str(id_get))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "api": self._api_token,
            "id_get": self.get_reference_number(),
            "trans_id": request.GET.get("trans_id") or request.POST.get("trans_id"),
            "json": 1,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(self._verify_api_url, data=self.get_verify_data(), use_form=True)
        if payload.get("status") == 1:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Bitpay gateway unapprove payment")
