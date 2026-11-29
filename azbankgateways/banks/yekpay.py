import json
import logging

from zeep import Client, Transport

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayConnectionError, BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Yekpay(RestBankMixin, BaseBank):
    _merchant_code = None
    _from_currency_code = 978
    _to_currency_code = 364

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._wsdl_url = "https://gate.yekpay.com/api/payment/server?wsdl"
        self._payment_url = "https://gate.yekpay.com/api/payment/start/{}"

    def get_bank_type(self):
        return BankType.YEKPAY

    def set_default_settings(self):
        self._require_settings(
            ["MERCHANT_CODE"],
            optional_keys={"FROM_CURRENCY_CODE": 978, "TO_CURRENCY_CODE": 364},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _get_client(self):
        try:
            transport = Transport(timeout=self.get_timeout(), operation_timeout=self.get_timeout())
            return Client(self._wsdl_url, transport=transport)
        except Exception as exc:
            logging.exception("Yekpay SOAP connection error: %s", exc)
            raise BankGatewayConnectionError() from exc

    def get_pay_data(self):
        data = {
            "merchantId": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "callback": self._get_gateway_callback_url(),
            "orderNumber": str(self.get_tracking_code()),
            "fromCurrencyCode": int(self._from_currency_code),
            "toCurrencyCode": int(self._to_currency_code),
            "mobile": self.get_mobile_number() or "",
            "description": f"Payment #{self.get_tracking_code()}",
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        client = self._get_client()
        try:
            raw = client.service.request(self.get_pay_data())
        except Exception as exc:
            logging.exception("Yekpay request error: %s", exc)
            raise BankGatewayConnectionError() from exc

        result = json.loads(raw) if isinstance(raw, str) else raw
        if result.get("Code") == 100 and result.get("Authority"):
            self._set_reference_number(str(result["Authority"]))
        else:
            msg = result.get("Description") or "Yekpay purchase failed"
            self._set_transaction_status_text(msg)
            raise BankGatewayRejectPayment(msg)

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        authority = request.GET.get("authority") or request.POST.get("authority")
        self._set_reference_number(str(authority))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "merchantId": self._merchant_code,
            "authority": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        client = self._get_client()
        try:
            raw = client.service.verify(self.get_verify_data())
        except Exception as exc:
            logging.exception("Yekpay verify error: %s", exc)
            raise BankGatewayConnectionError() from exc

        result = json.loads(raw) if isinstance(raw, str) else raw
        if result.get("Code") == 100:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(result)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Yekpay gateway unapprove payment")
