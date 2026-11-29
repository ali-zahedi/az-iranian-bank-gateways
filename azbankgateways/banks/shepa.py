import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Shepa(RestBankMixin, BaseBank):
    _merchant_code = None
    _sandbox = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        if self._sandbox:
            self._token_api_url = "https://sandbox.shepa.com/api/v1/token"
            self._payment_url = "https://sandbox.shepa.com/v1/{}"
            self._verify_api_url = "https://sandbox.shepa.com/api/v1/verify"
        else:
            self._token_api_url = "https://merchant.shepa.com/api/v1/token"
            self._payment_url = "https://merchant.shepa.com/v1/{}"
            self._verify_api_url = "https://merchant.shepa.com/api/v1/verify"

    def get_bank_type(self):
        return BankType.SHEPA

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"], optional_keys={"SANDBOX": False})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "api": "sandbox" if self._sandbox else self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "callback": self._get_gateway_callback_url(),
            "mobile": self.get_mobile_number(),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        token = (payload.get("result") or {}).get("token")
        if not payload.get("error") and not payload.get("errors") and token:
            self._set_reference_number(str(token))
        else:
            errors = payload.get("error") or payload.get("errors") or [str(payload)]
            msg = ", ".join(errors) if isinstance(errors, list) else str(errors)
            self._set_transaction_status_text(msg)
            logging.critical("Shepa gateway reject payment")
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.GET.get("token") or request.POST.get("token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "api": "sandbox" if self._sandbox else self._merchant_code,
            "token": self.get_reference_number(),
            "amount": int(self.get_gateway_amount()),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        status_param = request.GET.get("status") or request.POST.get("status")
        if status_param != "success":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        if not payload.get("error") and not payload.get("errors") and (payload.get("result") or {}).get("refid"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Shepa gateway unapprove payment")
