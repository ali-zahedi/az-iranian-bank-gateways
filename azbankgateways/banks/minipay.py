import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Minipay(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://v1.minipay.me/api/pg/request/"
        self._payment_url = "https://ipg.minipay.me/"
        self._verify_api_url = "https://v1.minipay.me/api/pg/verify/"

    def get_bank_type(self):
        return BankType.MINIPAY

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"authority": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "merchant_id": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "callback_url": self._get_gateway_callback_url(),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "metadata": {"mobile": self.get_mobile_number()},
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json"},
        )
        authority = (payload.get("data") or {}).get("authority")
        if status_code == 200 and authority:
            self._set_reference_number(str(authority))
        else:
            messages = payload.get("messages") or []
            msg = messages[0].get("text") if messages else str(payload)
            self._set_transaction_status_text(str(msg))
            logging.critical("Minipay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        authority = request.GET.get("Authority") or request.GET.get("authority")
        self._set_reference_number(str(authority))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "merchant_id": self._merchant_code,
            "authority": self.get_reference_number(),
            "amount": int(self.get_gateway_amount()),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        if status_code == 200 and (payload.get("data") or {}).get("id"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Minipay gateway unapprove payment")
