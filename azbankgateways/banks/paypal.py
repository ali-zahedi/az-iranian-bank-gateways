import base64
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Paypal(RestBankMixin, BaseBank):
    _client_id = None
    _client_secret = None
    _sandbox = False
    _currency_code = "USD"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        if self._sandbox:
            self._oauth_url = "https://api-m.sandbox.paypal.com/v1/oauth2/token"
            self._purchase_url = "https://api-m.sandbox.paypal.com/v2/checkout/orders"
            self._payment_url = "https://www.sandbox.paypal.com/checkoutnow?token={}"
            self._verify_url = "https://api-m.sandbox.paypal.com/v2/checkout/orders/{}/capture"
        else:
            self._oauth_url = "https://api-m.paypal.com/v1/oauth2/token"
            self._purchase_url = "https://api-m.paypal.com/v2/checkout/orders"
            self._payment_url = "https://www.paypal.com/checkoutnow?token={}"
            self._verify_url = "https://api-m.paypal.com/v2/checkout/orders/{}/capture"

    def get_bank_type(self):
        return BankType.PAYPAL

    def set_default_settings(self):
        self._require_settings(
            ["CLIENT_ID", "CLIENT_SECRET"],
            optional_keys={"SANDBOX": False, "CURRENCY_CODE": "USD"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _get_access_token(self):
        basic = base64.b64encode(f"{self._client_id}:{self._client_secret}".encode("utf-8")).decode("utf-8")
        status_code, payload = self._request_json(
            self._oauth_url,
            data={"grant_type": "client_credentials"},
            headers={"Authorization": f"Basic {basic}"},
            use_form=True,
        )
        token = payload.get("access_token")
        if status_code != 200 or not token:
            raise BankGatewayRejectPayment("PayPal OAuth failed")
        return token

    def get_pay_data(self):
        callback = self._get_gateway_callback_url()
        data = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": str(self.get_tracking_code()),
                    "amount": {
                        "currency_code": self._currency_code,
                        "value": str(self.get_gateway_amount()),
                    },
                }
            ],
            "application_context": {
                "return_url": callback,
                "cancel_url": callback,
            },
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        token = self._get_access_token()
        status_code, payload = self._request_json(
            self._purchase_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        if status_code == 201 and payload.get("id"):
            self._set_reference_number(str(payload["id"]))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload))
            logging.critical("PayPal gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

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
        return {"order_id": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        token = self._get_access_token()
        status_code, payload = self._request_json(
            self._verify_url.format(self.get_reference_number()),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        if status_code in (200, 201) and payload.get("status") == "COMPLETED":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("PayPal gateway unapprove payment")
