import logging

from zeep import Client, Transport

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayConnectionError, BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Parsian(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._purchase_wsdl = "https://pec.shaparak.ir/NewIPGServices/Sale/SaleService.asmx?wsdl"
        self._payment_url = "https://pec.shaparak.ir/NewIPG/"
        self._verify_wsdl = "https://pec.shaparak.ir/NewIPGServices/Confirm/ConfirmService.asmx?wsdl"

    def get_bank_type(self):
        return BankType.PARSIAN

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"Token": self.get_reference_number()}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _get_client(self, wsdl_url):
        try:
            transport = Transport(timeout=self.get_timeout(), operation_timeout=self.get_timeout())
            return Client(wsdl_url, transport=transport)
        except Exception as exc:
            logging.exception("Parsian SOAP connection error: %s", exc)
            raise BankGatewayConnectionError() from exc

    def get_pay_data(self):
        description = f"خرید با شماره پیگیری - {self.get_tracking_code()}"
        data = {
            "LoginAccount": self._merchant_code,
            "Amount": int(self.get_gateway_amount()),
            "OrderId": int(self.get_tracking_code()),
            "CallBackUrl": self._get_gateway_callback_url(),
            "Originator": self.get_mobile_number() or "",
            "AdditionalData": description,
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
            response = client.service.SalePaymentRequest(requestData=data)
        except Exception as exc:
            logging.exception("Parsian SalePaymentRequest error: %s", exc)
            raise BankGatewayConnectionError() from exc

        status = getattr(response, "Status", None)
        token = getattr(response, "Token", None)
        message = getattr(response, "Message", "") or ""
        self._set_transaction_status_text(message)

        if status == 0 and token:
            self._set_reference_number(str(token))
        else:
            logging.critical("Parsian gateway reject payment: %s", status)
            raise BankGatewayRejectPayment(self.get_transaction_status_text() or str(status))

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.GET.get("Token") or request.POST.get("Token") or request.GET.get("token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "LoginAccount": self._merchant_code,
            "Token": int(self.get_reference_number()),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        data = self.get_verify_data()
        client = self._get_client(self._verify_wsdl)
        try:
            response = client.service.ConfirmPayment(requestData=data)
        except Exception as exc:
            logging.exception("Parsian ConfirmPayment error: %s", exc)
            raise BankGatewayConnectionError() from exc

        status = getattr(response, "Status", None)
        rrn = getattr(response, "RRN", 0) or 0
        message = getattr(response, "Message", "") or ""
        self._set_transaction_status_text(message)

        if status == 0 and int(rrn) > 0:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information({"Status": status, "RRN": rrn, "Message": message})
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Parsian gateway unapprove payment: %s", status)
