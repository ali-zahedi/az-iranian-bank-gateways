import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Vandar(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://ipg.vandar.io/api/v3/send"
        self._payment_url = "https://ipg.vandar.io/v3/{}"
        self._verify_api_url = "https://ipg.vandar.io/api/v3/verify"

    def get_bank_type(self):
        return BankType.VANDAR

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
            "amount": int(self.get_gateway_amount()),
            "callback_url": self._get_gateway_callback_url(),
            "mobile_number": self.get_mobile_number(),
            "factorNumber": str(self.get_tracking_code()),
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
            headers={"Accept": "application/json"},
        )
        if int(payload.get("status", 0)) == 1 and payload.get("token"):
            self._set_reference_number(str(payload["token"]))
        else:
            errors = payload.get("errors") or []
            msg = errors[-1] if isinstance(errors, list) and errors else str(payload)
            self._set_transaction_status_text(str(msg))
            logging.critical("Vandar gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        token = self.get_request().GET.get("token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "api_key": self._merchant_code,
            "token": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        payment_status = self.get_request().GET.get("payment_status")
        if payment_status == "FAILED":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Accept": "application/json"},
        )
        if int(payload.get("status", 0)) == 1:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Vandar gateway unapprove payment")
