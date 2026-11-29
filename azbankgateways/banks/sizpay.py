import json
import logging

from zeep import Client, Transport

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayConnectionError, BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Sizpay(RestBankMixin, BaseBank):
    _merchant_code = None
    _terminal_code = None
    _username = None
    _password = None
    _sign_data = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._wsdl_url = "https://rt.sizpay.ir/KimiaIPGRouteService.asmx?WSDL"
        self._payment_url = "https://rt.sizpay.ir/Route/Payment"

    def get_bank_type(self):
        return BankType.SIZPAY

    def set_default_settings(self):
        self._require_settings(
            ["MERCHANT_CODE", "TERMINAL_CODE", "USERNAME", "PASSWORD"],
            optional_keys={"SIGN_DATA": ""},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {
            "MerchantID": self._merchant_code,
            "TerminalID": self._terminal_code,
            "Token": self.get_reference_number(),
            "SignData": self._sign_data,
        }

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _get_client(self):
        try:
            transport = Transport(timeout=self.get_timeout(), operation_timeout=self.get_timeout())
            return Client(self._wsdl_url, transport=transport)
        except Exception as exc:
            logging.exception("Sizpay SOAP connection error: %s", exc)
            raise BankGatewayConnectionError() from exc

    def get_pay_data(self):
        order_id = str(self.get_tracking_code())
        data = {
            "MerchantID": self._merchant_code,
            "TerminalID": self._terminal_code,
            "UserName": self._username,
            "Password": self._password,
            "Amount": int(self.get_gateway_amount()),
            "OrderID": order_id,
            "ReturnURL": self._get_gateway_callback_url(),
            "InvoiceNo": order_id,
            "DocDate": "",
            "ExtraInf": order_id,
            "AppExtraInf": "",
            "SignData": self._sign_data,
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        client = self._get_client()
        try:
            raw = client.service.GetToken2(**self.get_pay_data())
        except Exception as exc:
            logging.exception("Sizpay GetToken2 error: %s", exc)
            raise BankGatewayConnectionError() from exc

        result = json.loads(raw) if isinstance(raw, str) else raw
        res_cod = str(result.get("ResCod", ""))
        if res_cod in ("0", "00") and result.get("Token"):
            self._set_reference_number(str(result["Token"]))
        else:
            msg = result.get("Message") or "Sizpay purchase failed"
            self._set_transaction_status_text(msg)
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.POST.get("Token") or request.GET.get("Token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "MerchantID": self._merchant_code,
            "TerminalID": self._terminal_code,
            "UserName": self._username,
            "Password": self._password,
            "Token": self.get_reference_number(),
            "SignData": self._sign_data,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        res_cod = str(request.POST.get("ResCod") or request.GET.get("ResCod") or "")
        if res_cod not in ("0", "00"):
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        client = self._get_client()
        try:
            raw = client.service.Confirm2(**self.get_verify_data())
        except Exception as exc:
            logging.exception("Sizpay Confirm2 error: %s", exc)
            raise BankGatewayConnectionError() from exc

        result = json.loads(raw) if isinstance(raw, str) else raw
        if str(result.get("ResCod", "")) in ("0", "00"):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(result)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Sizpay gateway unapprove payment")
