import hashlib
import logging
import time
import uuid

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Irankish(RestBankMixin, BaseBank):
    _terminal_code = None
    _password = None
    _acceptor_id = None
    _pub_key = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://ikc.shaparak.ir/api/v3/tokenization/make"
        self._payment_url = "https://ikc.shaparak.ir/iuiv3/IPG/Index/"
        self._verify_api_url = "https://ikc.shaparak.ir/api/v3/confirmation/purchase"

    def get_bank_type(self):
        return BankType.IRANKISH

    def set_default_settings(self):
        self._require_settings(["TERMINAL_CODE", "PASSWORD", "ACCEPTOR_ID", "PUB_KEY"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"tokenIdentity": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _generate_authentication_envelope(self, amount):
        raw_hex = f"{self._terminal_code}{self._password}{str(int(amount)).zfill(12)}00"
        data = bytes.fromhex(raw_hex)
        aes_key = get_random_bytes(16)
        iv = get_random_bytes(16)
        cipher = AES.new(aes_key, AES.MODE_CBC, iv)
        ciphertext = cipher.encrypt(pad(data, AES.block_size))
        hmac_digest = hashlib.sha256(ciphertext).digest()
        rsa_key = RSA.import_key(self._pub_key)
        rsa_cipher = PKCS1_v1_5.new(rsa_key)
        encrypted = rsa_cipher.encrypt(aes_key + hmac_digest)
        return {"data": encrypted.hex(), "iv": iv.hex()}

    def get_pay_data(self):
        amount = int(self.get_gateway_amount())
        envelope = self._generate_authentication_envelope(amount)
        data = {
            "request": {
                "acceptorId": self._acceptor_id,
                "amount": amount,
                "billInfo": None,
                "paymentId": None,
                "requestId": uuid.uuid4().hex[:13],
                "requestTimestamp": int(time.time()),
                "revertUri": self._get_gateway_callback_url(),
                "terminalId": self._terminal_code,
                "transactionType": "Purchase",
            },
            "authenticationEnvelope": envelope,
        }
        data["request"].update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json"},
        )
        self._set_transaction_status_text(payload.get("description", ""))
        if payload.get("responseCode") == "00" and payload.get("result", {}).get("token"):
            self._set_reference_number(payload["result"]["token"])
        else:
            logging.critical("Irankish gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "Irankish purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.POST.get("token") or request.GET.get("token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "terminalId": self._terminal_code,
            "retrievalReferenceNumber": request.POST.get("retrievalReferenceNumber")
            or request.GET.get("retrievalReferenceNumber"),
            "systemTraceAuditNumber": request.POST.get("systemTraceAuditNumber")
            or request.GET.get("systemTraceAuditNumber"),
            "tokenIdentity": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        response_code = request.POST.get("responseCode") or request.GET.get("responseCode")
        data = self.get_verify_data()
        if response_code != "00" or not data.get("retrievalReferenceNumber"):
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        status_code, payload = self._request_json(
            self._verify_api_url,
            data=data,
            headers={"Content-Type": "application/json"},
        )
        if status_code == 200 and payload.get("responseCode") in ("00", None):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Irankish gateway unapprove payment")
