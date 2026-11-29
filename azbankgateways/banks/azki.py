import logging
import time

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Azki(RestBankMixin, BaseBank):
    _merchant_code = None
    _key = None
    _base_url = "https://api.azkivam.com"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.AZKI

    def set_default_settings(self):
        self._require_settings(
            ["MERCHANT_CODE", "KEY"],
            optional_keys={"BASE_URL": "https://api.azkivam.com"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"ticketId": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _make_signature(self, sub_url, method="POST"):
        plain = f"{sub_url}#{int(time.time())}#{method}#{self._key}".encode("utf-8")
        secret_key = bytes.fromhex(self._key)
        cipher = AES.new(secret_key, AES.MODE_CBC, iv=b"\x00" * 16)
        return cipher.encrypt(pad(plain, AES.block_size)).hex()

    def _api_call(self, sub_url, data):
        url = f"{self._base_url.rstrip('/')}{sub_url}"
        status_code, payload = self._request_json(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Signature": self._make_signature(sub_url, "POST"),
                "MerchantId": self._merchant_code,
            },
        )
        return status_code, payload

    def get_pay_data(self):
        callback = self._get_gateway_callback_url()
        data = {
            "amount": int(self.get_gateway_amount()),
            "redirect_uri": callback,
            "fallback_uri": callback,
            "provider_id": str(self.get_tracking_code()),
            "mobile_number": self.get_mobile_number(),
            "merchant_id": self._merchant_code,
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "items": [],
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._api_call("/payment/purchase", self.get_pay_data())
        result = payload.get("result") or {}
        if status_code == 200 and payload.get("rsCode") == 0 and result.get("ticket_id"):
            self._payment_url = result.get("payment_uri", "")
            self._set_reference_number(str(result["ticket_id"]))
        else:
            self._set_transaction_status_text(str(payload.get("rsCode") or payload))
            logging.critical("Azki gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        ticket_id = request.GET.get("ticketId") or request.GET.get("ticket_id") or request.POST.get("ticketId")
        if ticket_id:
            self._set_reference_number(str(ticket_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"ticket_id": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        data = self.get_verify_data()
        status_code, status_payload = self._api_call("/payment/status", data)
        if status_code != 200 or (status_payload.get("result") or {}).get("status") != 8:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        v_status, v_payload = self._api_call("/payment/verify", data)
        if v_status == 200 and v_payload.get("rsCode") == 0:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(v_payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Azki gateway unapprove payment")
