import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Jibit(RestBankMixin, BaseBank):
    _api_key = None
    _api_secret = None
    _base_url = "https://napi.jibit.ir/ppg/v3"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.JIBIT

    def set_default_settings(self):
        self._require_settings(
            ["API_KEY", "API_SECRET"],
            optional_keys={"BASE_URL": "https://napi.jibit.ir/ppg/v3"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _get_access_token(self):
        _, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/tokens",
            data={"apiKey": self._api_key, "secretKey": self._api_secret},
            headers={"Content-Type": "application/json"},
        )
        token = payload.get("accessToken")
        if not token:
            raise BankGatewayRejectPayment("Jibit token generation failed")
        return f"Bearer {token}"

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "callbackUrl": self._get_gateway_callback_url(),
            "clientReferenceNumber": str(self.get_tracking_code()),
            "currency": "IRR",
            "userIdentifier": self.get_mobile_number(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        auth_header = self._get_access_token()
        _, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/purchases",
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json", "Authorization": auth_header},
        )
        if payload.get("errors"):
            msg = "\n".join(err.get("code", "") for err in payload["errors"])
            self._set_transaction_status_text(msg)
            raise BankGatewayRejectPayment(msg)

        purchase_id = payload.get("purchaseId")
        switching_url = payload.get("pspSwitchingUrl")
        if purchase_id and switching_url:
            self._payment_url = switching_url
            self._set_reference_number(str(purchase_id))
        else:
            logging.critical("Jibit gateway reject payment")
            raise BankGatewayRejectPayment("Jibit purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        purchase_id = request.GET.get("purchaseId") or request.POST.get("purchaseId")
        if purchase_id:
            self._set_reference_number(str(purchase_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"purchaseId": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        auth_header = self._get_access_token()
        purchase_id = self.get_reference_number()
        _, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/purchases/{purchase_id}/verify",
            method="GET",
            headers={"Content-Type": "application/json", "Authorization": auth_header},
        )
        if payload.get("status") == "SUCCESSFUL":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Jibit gateway unapprove payment")
