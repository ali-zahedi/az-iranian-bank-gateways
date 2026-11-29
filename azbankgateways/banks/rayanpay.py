import logging
import re
from urllib.parse import urlencode

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Rayanpay(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _client_id = None

    def __init__(self, **kwargs):
        self._ref_id = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://pms.rayanpay.com/api/v1/auth/token/generate"
        self._pay_start_url = "https://pms.rayanpay.com/api/v1/ipg/payment/start"
        self._payment_url = "https://bpm.shaparak.ir/pgwchannel/startpay.mellat"
        self._verify_api_url = "https://pms.rayanpay.com/api/v1/ipg/payment/response/parse"

    def get_bank_type(self):
        return BankType.RAYANPAY

    def set_default_settings(self):
        self._require_settings(["USERNAME", "PASSWORD", "CLIENT_ID"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"x_GateChanged": 0, "RefId": self._ref_id}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _get_token(self):
        status_code, payload = self._request_json(
            self._token_api_url,
            data={
                "clientId": self._client_id,
                "userName": self._username,
                "password": self._password,
            },
            headers={"Content-Type": "application/json"},
        )
        token = payload.get("raw") if isinstance(payload, dict) and "raw" in payload else payload
        if status_code != 200 or not token:
            raise BankGatewayRejectPayment(f"Rayanpay auth failed ({status_code})")
        return str(token).strip().strip('"')

    def get_pay_data(self):
        data = {
            "referenceId": int(self.get_tracking_code()),
            "amount": int(self.get_gateway_amount()),
            "msisdn": self.get_mobile_number() or "",
            "gatewayId": 100,
            "callbackUrl": self._get_gateway_callback_url(),
            "gateSwitchingAllowed": True,
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        token = self._get_token()
        status_code, payload = self._request_json(
            self._pay_start_url,
            data=self.get_pay_data(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        html = payload.get("bankRedirectHtml", "") if isinstance(payload, dict) else ""
        match = re.search(r'name=["\']RefId["\'][^>]*value=["\']([^"\']+)["\']', html)
        if status_code == 200 and match:
            self._ref_id = match.group(1)
            self._set_reference_number(str(self.get_tracking_code()))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Rayanpay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        ref_id = request.GET.get("referenceId") or request.POST.get("referenceId")
        if ref_id:
            self._set_reference_number(str(ref_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "referenceId": int(self.get_reference_number()),
            "header": "",
            "content": urlencode(request.POST.dict() if hasattr(request.POST, "dict") else {}),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        token = self._get_token()
        status_code, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        if status_code == 200 and payload.get("paymentId"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Rayanpay gateway unapprove payment")
