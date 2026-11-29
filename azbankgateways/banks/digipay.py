import base64
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Digipay(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _client_id = None
    _client_secret = None
    _base_url = "https://api.mydigipay.com"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.DIGIPAY

    def set_default_settings(self):
        self._require_settings(
            ["USERNAME", "PASSWORD", "CLIENT_ID", "CLIENT_SECRET"],
            optional_keys={"BASE_URL": "https://api.mydigipay.com"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _oauth(self):
        basic = base64.b64encode(f"{self._client_id}:{self._client_secret}".encode("utf-8")).decode("utf-8")
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/digipay/api/oauth/token",
            data={
                "username": self._username,
                "password": self._password,
                "grant_type": "password",
            },
            headers={"Authorization": f"Basic {basic}"},
            use_form=True,
        )
        token = payload.get("access_token")
        if status_code != 200 or not token:
            raise BankGatewayRejectPayment("Digipay OAuth failed")
        return token

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "cellNumber": self.get_mobile_number(),
            "providerId": str(self.get_tracking_code()),
            "callbackUrl": self._get_gateway_callback_url(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        token = self._oauth()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/digipay/api/tickets/business",
            data=self.get_pay_data(),
            params={"type": 11},
            headers={
                "Agent": "WEB",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "Digipay-Version": "2022-02-02",
            },
        )
        if status_code == 200 and payload.get("ticket") and payload.get("redirectUrl"):
            self._payment_url = payload["redirectUrl"]
            self._set_reference_number(str(payload["ticket"]))
        else:
            msg = (payload.get("result") or {}).get("message") or str(payload)
            self._set_transaction_status_text(msg)
            logging.critical("Digipay gateway reject payment")
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        provider_id = request.POST.get("providerId") or request.GET.get("providerId")
        if provider_id:
            self._set_tracking_code(provider_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "trackingCode": request.POST.get("trackingCode") or request.GET.get("trackingCode"),
            "type": request.POST.get("type") or request.GET.get("type"),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        token = self._oauth()
        vdata = self.get_verify_data()
        tracking_id = vdata.get("trackingCode")
        if not tracking_id:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/digipay/api/purchases/verify/{tracking_id}",
            params={"type": vdata.get("type")},
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        if status_code == 200:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Digipay gateway unapprove payment")
