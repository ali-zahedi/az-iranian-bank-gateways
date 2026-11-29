import base64
import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Xendit(RestBankMixin, BaseBank):
    _secret_key = None
    _currency_code = "IDR"
    _base_url = "https://api.xendit.co"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.XENDIT

    def set_default_settings(self):
        self._require_settings(
            ["SECRET_KEY"],
            optional_keys={"CURRENCY_CODE": "IDR", "BASE_URL": "https://api.xendit.co"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _headers(self):
        basic = base64.b64encode(f"{self._secret_key}:".encode("utf-8")).decode("utf-8")
        return {
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/json",
        }

    def get_pay_data(self):
        callback = self._get_gateway_callback_url()
        data = {
            "external_id": str(self.get_tracking_code()),
            "amount": int(self.get_gateway_amount()),
            "currency": self._currency_code,
            "description": f"Payment #{self.get_tracking_code()}",
            "invoice_duration": 86400,
            "success_redirect_url": callback,
            "failure_redirect_url": callback,
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/v2/invoices",
            data=self.get_pay_data(),
            headers=self._headers(),
        )
        if status_code in (200, 201) and payload.get("id") and payload.get("invoice_url"):
            self._payment_url = payload["invoice_url"]
            self._set_reference_number(str(payload["id"]))
        else:
            self._set_transaction_status_text(str(payload.get("error_code") or payload))
            logging.critical("Xendit gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        invoice_id = (
            request.GET.get("invoice_id")
            or request.GET.get("id")
            or request.POST.get("invoice_id")
            or request.POST.get("id")
        )
        if invoice_id:
            self._set_reference_number(str(invoice_id))
        external_id = request.GET.get("external_id") or request.POST.get("external_id")
        if external_id:
            self._set_tracking_code(external_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"id": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            f"{self._base_url.rstrip('/')}/v2/invoices/{self.get_reference_number()}",
            method="GET",
            headers=self._headers(),
        )
        if (
            status_code == 200
            and str(payload.get("status", "")).lower() == "paid"
            and int(payload.get("amount", 0)) == int(self.get_gateway_amount())
        ):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Xendit gateway unapprove payment")
