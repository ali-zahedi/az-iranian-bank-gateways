import hashlib
import hmac
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Paystar(RestBankMixin, BaseBank):
    _gateway_id = None
    _sign_key = None

    def __init__(self, **kwargs):
        self._token = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://core.paystar.ir/api/pardakht/create/"
        self._payment_url = "https://core.paystar.ir/api/pardakht/payment/"
        self._verify_api_url = "https://core.paystar.ir/api/pardakht/verify/"

    def get_bank_type(self):
        return BankType.PAYSTAR

    def set_default_settings(self):
        self._require_settings(["GATEWAY_ID", "SIGN_KEY"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self._token}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _sign(self, message):
        return hmac.new(
            self._sign_key.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()

    def get_pay_data(self):
        amount = int(self.get_gateway_amount())
        order_id = str(self.get_tracking_code())
        callback = self._get_gateway_callback_url()
        data = {
            "amount": amount,
            "order_id": order_id,
            "phone": self.get_mobile_number(),
            "description": f"خرید با شماره پیگیری - {order_id}",
            "callback": callback,
            "sign": self._sign(f"{amount}#{order_id}#{callback}"),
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
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self._gateway_id}",
            },
        )
        data = payload.get("data") or {}
        if payload.get("status") == 1 and data.get("ref_num") and data.get("token"):
            self._token = data["token"]
            self._set_reference_number(str(data["ref_num"]))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload.get("status")))
            logging.critical("Paystar gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        ref_num = request.POST.get("ref_num") or request.GET.get("ref_num")
        self._set_reference_number(str(ref_num))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        amount = int(self.get_gateway_amount())
        ref_num = request.POST.get("ref_num") or request.GET.get("ref_num") or self.get_reference_number()
        card_number = request.POST.get("card_number") or request.GET.get("card_number") or ""
        tracking_code = request.POST.get("tracking_code") or request.GET.get("tracking_code") or ""
        return {
            "amount": amount,
            "ref_num": ref_num,
            "tracking_code": tracking_code,
            "sign": self._sign(f"{amount}#{ref_num}#{card_number}#{tracking_code}"),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        gw_tracking = request.POST.get("tracking_code") or request.GET.get("tracking_code")
        if not gw_tracking:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self._gateway_id}",
            },
        )
        if payload.get("status") == 1:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Paystar gateway unapprove payment")
