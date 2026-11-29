import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Sepordeh(RestBankMixin, BaseBank):
    _merchant_code = None
    _mode = "normal"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)
        self._token_api_url = "https://sepordeh.com/merchant/invoices/add"
        self._payment_url = (
            "https://sepordeh.com/merchant/invoices/pay/automatic:true/id:{}"
            if self._mode == "direct"
            else "https://sepordeh.com/merchant/invoices/pay/id:{}"
        )
        self._verify_api_url = "https://sepordeh.com/merchant/invoices/verify"

    def get_bank_type(self):
        return BankType.SEPORDEH

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"], optional_keys={"MODE": "normal"})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "merchant": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "phone": self.get_mobile_number(),
            "orderId": str(self.get_tracking_code()),
            "callback": self._get_gateway_callback_url(),
            "description": f"خرید با شماره پیگیری - {self.get_tracking_code()}",
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        invoice_id = (payload.get("information") or {}).get("invoice_id")
        if int(payload.get("status", 0)) == 200 and invoice_id:
            self._set_reference_number(str(invoice_id))
        else:
            self._set_transaction_status_text(str(payload.get("message") or payload))
            logging.critical("Sepordeh gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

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
            "merchant": self._merchant_code,
            "authority": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(self._verify_api_url, data=self.get_verify_data(), use_form=True)
        if int(payload.get("status", 0)) == 200:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Sepordeh gateway unapprove payment")
