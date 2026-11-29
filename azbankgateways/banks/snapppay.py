import base64
import logging
import re

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class SnappPay(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _client_id = None
    _client_secret = None
    _base_url = "https://fms-gateway-staging.apps.public.teh-1.snappcloud.io"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.SNAPPPAY

    def set_default_settings(self):
        self._require_settings(
            ["USERNAME", "PASSWORD", "CLIENT_ID", "CLIENT_SECRET"],
            optional_keys={"BASE_URL": "https://fms-gateway-staging.apps.public.teh-1.snappcloud.io"},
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
            f"{self._base_url.rstrip('/')}/api/online/v1/oauth/token",
            data={
                "grant_type": "password",
                "scope": "online-merchant",
                "username": self._username,
                "password": self._password,
            },
            headers={"Authorization": f"Basic {basic}"},
            use_form=True,
        )
        token = payload.get("access_token")
        if status_code != 200 or not token:
            raise BankGatewayRejectPayment("SnappPay OAuth failed")
        return token

    def get_pay_data(self):
        mobile = self.get_mobile_number() or ""
        if mobile:
            mobile = re.sub(r"^0", "+98", mobile)
        data = {
            "amount": int(self.get_gateway_amount()),
            "mobile": mobile,
            "paymentMethodTypeDto": "INSTALLMENT",
            "transactionId": str(self.get_tracking_code()),
            "returnURL": self._get_gateway_callback_url(),
            "cartList": [],
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        token = self._oauth()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/api/online/payment/v1/token",
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        resp = payload.get("response") or {}
        if status_code == 200 and payload.get("successful") and resp.get("paymentToken"):
            self._payment_url = resp.get("paymentPageUrl", "")
            self._set_reference_number(str(resp["paymentToken"]))
        else:
            msg = (payload.get("errorData") or {}).get("message") or str(payload)
            self._set_transaction_status_text(msg)
            logging.critical("SnappPay gateway reject payment")
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        tx_id = request.POST.get("transactionId") or request.GET.get("transactionId")
        if tx_id:
            self._set_tracking_code(tx_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"paymentToken": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        token = self._oauth()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/api/online/payment/v1/verify",
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        if status_code == 200 and payload.get("successful"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("SnappPay gateway unapprove payment")
