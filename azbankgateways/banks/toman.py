import base64
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Toman(RestBankMixin, BaseBank):
    _shop_slug = None
    _auth_code = None
    _base_url = "https://escrow-api.toman.ir/api/v1"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)

    def get_bank_type(self):
        return BankType.TOMAN

    def set_default_settings(self):
        self._require_settings(
            ["SHOP_SLUG", "AUTH_CODE"],
            optional_keys={"BASE_URL": "https://escrow-api.toman.ir/api/v1"},
        )

    def _auth_header(self):
        token = base64.b64encode(f"{self._shop_slug}:{self._auth_code}".encode("utf-8")).decode("utf-8")
        return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    def _get_gateway_payment_url_parameter(self):
        return f"{self._base_url.rstrip('/')}/deals/{self.get_reference_number()}/redirect"

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "callback_url": self._get_gateway_callback_url(),
            "order_id": str(self.get_tracking_code()),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        url = f"{self._base_url.rstrip('/')}/users/me/shops/{self._shop_slug}/deals"
        _, payload = self._request_json(url, data=self.get_pay_data(), headers=self._auth_header())
        if payload.get("trace_number"):
            self._set_reference_number(str(payload["trace_number"]))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Toman gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        trace_number = request.GET.get("trace_number") or request.POST.get("trace_number")
        if trace_number:
            self._set_reference_number(str(trace_number))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"trace_number": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        state = request.GET.get("state") or request.POST.get("state")
        if state != "funded":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        url = (
            f"{self._base_url.rstrip('/')}/users/me/shops/{self._shop_slug}"
            f"/deals/{self.get_reference_number()}/verify"
        )
        status_code, payload = self._request_json(url, method="PATCH", headers=self._auth_header())
        if 200 <= status_code < 300:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Toman gateway unapprove payment")
