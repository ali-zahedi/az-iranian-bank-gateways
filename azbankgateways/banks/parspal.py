import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Parspal(RestBankMixin, BaseBank):
    _merchant_code = None
    _sandbox = False

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        if self._sandbox:
            self._token_api_url = "https://sandbox.api.parspal.com/v1/payment/request"
            self._verify_api_url = "https://sandbox.api.parspal.com/v1/payment/verify"
        else:
            self._token_api_url = "https://api.parspal.com/v1/payment/request"
            self._verify_api_url = "https://api.parspal.com/v1/payment/verify"

    def get_bank_type(self):
        return BankType.PARSPAL

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"], optional_keys={"SANDBOX": False})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "return_url": self._get_gateway_callback_url(),
            "order_id": str(self.get_tracking_code()),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
            "payer": {
                "mobile": self.get_mobile_number(),
            },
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
            headers={"ApiKey": self._merchant_code, "Content-Type": "application/json"},
        )
        if payload.get("status") == "ACCEPTED" and payload.get("payment_id") and payload.get("link"):
            self._payment_url = payload["link"]
            self._set_reference_number(str(payload["payment_id"]))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload))
            logging.critical("Parspal gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        payment_id = request.POST.get("payment_id") or request.GET.get("payment_id")
        if payment_id:
            self._set_reference_number(str(payment_id))
        order_id = request.POST.get("order_id") or request.GET.get("order_id")
        if order_id:
            self._set_tracking_code(order_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        receipt_number = request.POST.get("receipt_number") or request.GET.get("receipt_number")
        return {
            "amount": int(self.get_gateway_amount()),
            "receipt_number": receipt_number,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        status_code = request.POST.get("status") or request.GET.get("status")
        if str(status_code) != "100":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"ApiKey": self._merchant_code, "Content-Type": "application/json"},
        )
        if payload.get("status") == "SUCCESSFUL":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Parspal gateway unapprove payment")
