import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Pasargad(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _terminal_code = None
    _base_url = "https://pep.shaparak.ir/dorsa1"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.PASARGAD

    def set_default_settings(self):
        self._require_settings(
            ["USERNAME", "PASSWORD", "TERMINAL_CODE"],
            optional_keys={"BASE_URL": "https://pep.shaparak.ir/dorsa1"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _get_token(self):
        _, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/token/getToken",
            data={"username": self._username, "password": self._password},
            headers={"Content-Type": "application/json"},
        )
        self._set_transaction_status_text(payload.get("resultMsg", ""))
        if payload.get("resultCode") != 0 or not payload.get("token"):
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "Authentication failed")
        return payload["token"]

    def _post_with_token(self, path, data):
        token = self._get_token()
        _, payload = self._request_json(
            f"{self._base_url.rstrip('/')}{path}",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        self._set_transaction_status_text(payload.get("resultMsg", ""))
        return payload

    def get_pay_data(self):
        invoice_date = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y/%m/%d %H:%M:%S")
        data = {
            "invoice": str(self.get_tracking_code()),
            "invoiceDate": invoice_date,
            "amount": int(self.get_gateway_amount()),
            "serviceCode": 8,
            "serviceType": "PURCHASE",
            "terminalNumber": self._terminal_code,
            "callbackApi": self._get_gateway_callback_url(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        data = self.get_pay_data()
        payload = self._post_with_token("/api/payment/purchase", data)
        if payload.get("resultCode") == 0 and payload.get("data", {}).get("url"):
            self._payment_url = payload["data"]["url"]
            self._set_reference_number(str(data["invoice"]))
        else:
            logging.critical("Pasargad gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "Pasargad purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        invoice_id = request.GET.get("invoiceId") or request.POST.get("invoiceId")
        self._set_reference_number(str(invoice_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"invoiceId": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        inquiry = self._post_with_token("/api/payment/payment-inquiry", self.get_verify_data())
        details = inquiry.get("data") or {}
        if (
            inquiry.get("resultCode") == 0
            and details.get("status") == 0
            and int(details.get("amount", 0)) == int(self.get_gateway_amount())
        ):
            confirm = self._post_with_token(
                "/api/payment/confirm-transactions",
                {"invoice": self.get_reference_number(), "urlId": details.get("url")},
            )
            if confirm.get("resultCode") == 0:
                self._set_payment_status(PaymentStatus.COMPLETE)
                self._save_extra_information({"inquiry": inquiry, "confirm": confirm})
                return

        self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
        logging.debug("Pasargad gateway unapprove payment")
