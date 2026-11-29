import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Nextpay(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)
        self._token_api_url = "https://nextpay.org/nx/gateway/token"
        self._payment_url = "https://nextpay.org/nx/gateway/payment/{}"
        self._verify_api_url = "https://nextpay.org/nx/gateway/verify"

    def get_bank_type(self):
        return BankType.NEXTPAY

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
            "api_key": self._merchant_code,
            "order_id": str(self.get_tracking_code()),
            "amount": int(self.get_gateway_amount()),
            "callback_uri": self._get_gateway_callback_url(),
        }
        if self.get_mobile_number():
            data["customer_phone"] = self.get_mobile_number()
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        code = payload.get("code")
        self._set_transaction_status_text(str(code))
        if code == -1 and payload.get("trans_id"):
            self._set_reference_number(str(payload["trans_id"]))
        else:
            logging.critical("Nextpay gateway reject payment: %s", code)
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        trans_id = request.GET.get("trans_id") or request.POST.get("trans_id")
        self._set_reference_number(str(trans_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        order_id = request.GET.get("order_id") or request.POST.get("order_id") or str(self.get_tracking_code())
        return {
            "api_key": self._merchant_code,
            "order_id": order_id,
            "amount": int(self.get_gateway_amount()),
            "trans_id": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(self._verify_api_url, data=self.get_verify_data(), use_form=True)
        if payload.get("code") == 0:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Nextpay gateway unapprove payment")
