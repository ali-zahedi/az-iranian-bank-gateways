import logging
import time

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Digify(RestBankMixin, BaseBank):
    _api_key = None
    _base_url = None

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.DIGIFY

    def set_default_settings(self):
        self._require_settings(["API_KEY", "BASE_URL"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _headers(self):
        return {
            "Authorization": f"Api-Key {self._api_key}",
            "Content-Type": "application/json",
        }

    def get_pay_data(self):
        amount = int(self.get_gateway_amount())
        tracking = str(self.get_tracking_code())
        data = {
            "merchant_unique_id": tracking,
            "merchant_order_id": tracking,
            "main_amount": amount,
            "discount_amount": 0,
            "loyalty_amount": 0,
            "tax_amount": 0,
            "final_amount": amount,
            "callback_url": self._get_gateway_callback_url(),
            "reservation_expired_at": int(time.time()) + 1200,
            "items": [],
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/orders/api/v1/create-order/",
            data=self.get_pay_data(),
            headers=self._headers(),
        )
        if status_code < 400 and payload.get("order_uuid") and payload.get("order_start_url"):
            self._payment_url = payload["order_start_url"]
            self._set_reference_number(str(payload["order_uuid"]))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Digify gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        order_uuid = request.GET.get("order_uuid") or request.POST.get("order_uuid")
        self._set_reference_number(str(order_uuid))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "merchant_unique_id": request.GET.get("merchant_order_id")
            or request.POST.get("merchant_order_id")
            or str(self.get_tracking_code())
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        order_uuid = self.get_reference_number()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/orders/api/v1/manager/{order_uuid}/verify/",
            data=self.get_verify_data(),
            headers=self._headers(),
        )
        if status_code == 200 and payload.get("is_paid") and payload.get("status") == 9:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Digify gateway unapprove payment")
