import base64
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus
from azbankgateways.utils import append_querystring


class Stripe(RestBankMixin, BaseBank):
    _secret_key = None
    _currency_code = "usd"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._api_url = "https://api.stripe.com/v1/checkout/sessions"

    def get_bank_type(self):
        return BankType.STRIPE

    def set_default_settings(self):
        self._require_settings(["SECRET_KEY"], optional_keys={"CURRENCY_CODE": "usd"})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _auth_header(self):
        basic = base64.b64encode(f"{self._secret_key}:".encode("utf-8")).decode("utf-8")
        return {"Authorization": f"Basic {basic}"}

    def get_pay_data(self):
        callback = append_querystring(
            self._get_gateway_callback_url(),
            {"session_id": "{CHECKOUT_SESSION_ID}"},
        )
        data = {
            "payment_method_types[]": "card",
            "line_items[0][price_data][currency]": self._currency_code.lower(),
            "line_items[0][price_data][unit_amount]": int(self.get_gateway_amount()),
            "line_items[0][price_data][product_data][name]": f"Order #{self.get_tracking_code()}",
            "line_items[0][quantity]": 1,
            "mode": "payment",
            "success_url": callback,
            "cancel_url": callback,
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            self._api_url,
            data=self.get_pay_data(),
            headers=self._auth_header(),
            use_form=True,
        )
        if status_code == 200 and payload.get("id") and payload.get("url"):
            self._payment_url = payload["url"]
            self._set_reference_number(str(payload["id"]))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Stripe gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        session_id = request.GET.get("session_id") or request.POST.get("session_id")
        self._set_reference_number(str(session_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"session_id": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            f"{self._api_url}/{self.get_reference_number()}",
            method="GET",
            headers=self._auth_header(),
        )
        if status_code == 200 and payload.get("payment_status") == "paid":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Stripe gateway unapprove payment")
