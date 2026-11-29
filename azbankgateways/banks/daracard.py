import base64
import logging
from datetime import datetime

from Crypto.Cipher import DES3
from Crypto.Util.Padding import pad

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Daracard(RestBankMixin, BaseBank):
    _merchant_code = None
    _terminal_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://ipg.daracard.co/api/v0/Request/PaymentRequest/"
        self._payment_url = "https://ipg.daracard.co/#/purchase/"
        self._verify_api_url = "https://ipg.daracard.co/api/v0/Advice/Verify/"

    def get_bank_type(self):
        return BankType.DARACARD

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE", "TERMINAL_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _encrypt_pkcs7(self, raw_text, base64_key):
        key = base64.b64decode(base64_key)
        cipher = DES3.new(key, DES3.MODE_ECB)
        encrypted = cipher.encrypt(pad(raw_text.encode("utf-8"), DES3.block_size))
        return base64.b64encode(encrypted).decode("utf-8")

    def get_pay_data(self):
        order_id = str(self.get_tracking_code())
        amount = int(self.get_gateway_amount())
        sign_data = self._encrypt_pkcs7(f"{self._terminal_code};{order_id};{amount}", self._merchant_code)
        data = {
            "TerminalId": self._terminal_code,
            "MerchantId": self._merchant_code,
            "description": f"خرید با شماره پیگیری - {order_id}",
            "Amount": amount,
            "OrderId": order_id,
            "LocalDateTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "SignData": sign_data,
            "ReturnUrl": self._get_gateway_callback_url(),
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
        token = (payload.get("ResultData") or {}).get("PurchaseToken")
        if status_code == 200 and token:
            self._set_reference_number(str(token))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Daracard gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.GET.get("Token") or request.POST.get("Token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"Token": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json"},
        )
        if payload.get("resultCode") == 0:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Daracard gateway unapprove payment")
