import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Sepehr(RestBankMixin, BaseBank):
    _terminal_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://sepehr.shaparak.ir:8081/V1/PeymentApi/GetToken"
        self._payment_url = "https://sepehr.shaparak.ir:8080/Pay"
        self._verify_api_url = "https://sepehr.shaparak.ir:8081/V1/PeymentApi/Advice"

    def get_bank_type(self):
        return BankType.SEPEHR

    def set_default_settings(self):
        self._require_settings(["TERMINAL_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {
            "token": self.get_reference_number(),
            "terminalID": self._terminal_code,
        }

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def get_pay_data(self):
        data = {
            "Amount": int(self.get_gateway_amount()),
            "callbackURL": self._get_gateway_callback_url(),
            "InvoiceID": str(self.get_tracking_code()),
            "TerminalID": self._terminal_code,
            "Payload": "",
        }
        if self.get_mobile_number():
            data["CellNumber"] = self.get_mobile_number()
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        status = payload.get("Status")
        access_token = payload.get("Accesstoken")
        self._set_transaction_status_text(str(status or ""))
        if status == 0 and access_token:
            self._set_reference_number(str(access_token))
        else:
            logging.critical("Sepehr gateway reject payment: %s", status)
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or "Sepehr purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        invoice_id = request.POST.get("invoiceid") or request.GET.get("invoiceid")
        if invoice_id:
            self._set_tracking_code(invoice_id)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "digitalreceipt": request.POST.get("digitalreceipt") or request.GET.get("digitalreceipt"),
            "Tid": self._terminal_code,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        resp_code = request.POST.get("respcode") or request.GET.get("respcode")
        if str(resp_code) != "0":
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(self._verify_api_url, data=self.get_verify_data(), use_form=True)
        if payload.get("Status") == "Ok" and int(payload.get("ReturnId", 0)) == int(self.get_gateway_amount()):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Sepehr gateway unapprove payment")
