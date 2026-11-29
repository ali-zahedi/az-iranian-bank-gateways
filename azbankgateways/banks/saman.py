import logging

from zeep import Client, Transport

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayConnectionError, BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Saman(RestBankMixin, BaseBank):
    _merchant_code = None
    _password = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._purchase_wsdl = "https://sep.shaparak.ir/Payments/InitPayment.asmx?WSDL"
        self._payment_url = "https://sep.shaparak.ir/payment.aspx"
        self._verify_wsdl = "https://sep.shaparak.ir/payments/referencepayment.asmx?WSDL"

    def get_bank_type(self):
        return BankType.SAMAN

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"], optional_keys={"PASSWORD": ""})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {
            "Token": self.get_reference_number(),
            "RedirectUrl": self._get_gateway_callback_url(),
        }

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _get_client(self, wsdl_url):
        try:
            transport = Transport(timeout=self.get_timeout(), operation_timeout=self.get_timeout())
            return Client(wsdl_url, transport=transport)
        except Exception as exc:
            logging.exception("Saman SOAP connection error: %s", exc)
            raise BankGatewayConnectionError() from exc

    def get_pay_data(self):
        data = {
            "MID": self._merchant_code,
            "ResNum": str(self.get_tracking_code()),
            "Amount": int(self.get_gateway_amount()),
            "CellNumber": self.get_mobile_number() or "",
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        data = self.get_pay_data()
        client = self._get_client(self._purchase_wsdl)
        try:
            response = client.service.RequestToken(
                data["MID"], data["ResNum"], data["Amount"], data["CellNumber"]
            )
        except Exception as exc:
            logging.exception("Saman RequestToken error: %s", exc)
            raise BankGatewayConnectionError() from exc

        try:
            if int(response) < 0:
                self._set_transaction_status_text(str(response))
                raise BankGatewayRejectPayment(str(response))
        except (TypeError, ValueError):
            pass

        if response:
            self._set_reference_number(str(response))
        else:
            raise BankGatewayRejectPayment("Saman purchase failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        res_num = request.POST.get("ResNum") or request.GET.get("ResNum")
        if res_num:
            self._set_tracking_code(res_num)
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "RefNum": request.POST.get("RefNum") or request.GET.get("RefNum"),
            "merchantId": self._merchant_code,
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        data = self.get_verify_data()
        if not data["RefNum"]:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        client = self._get_client(self._verify_wsdl)
        try:
            status = int(client.service.VerifyTransaction(data["RefNum"], data["merchantId"]))
        except Exception as exc:
            logging.exception("Saman VerifyTransaction error: %s", exc)
            raise BankGatewayConnectionError() from exc

        if status > 0 and status == int(self.get_gateway_amount()):
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information({"RefNum": data["RefNum"], "verified_amount": status})
        else:
            if status > 0 and self._password:
                client.service.ReverseTransaction(data["RefNum"], data["merchantId"], self._password, status)
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Saman gateway unapprove payment: %s", status)
