import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Poolam(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://poolam.ir/invoice/request/"
        self._payment_url = "https://poolam.ir/invoice/pay/{}"
        self._verify_api_url = "https://poolam.ir/invoice/check/{}"

    def get_bank_type(self):
        return BankType.POOLAM

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "api_key": self._merchant_code,
            "amount": int(self.get_gateway_amount()),
            "return_url": self._get_gateway_callback_url(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        _, payload = self._request_json(self._token_api_url, data=self.get_pay_data(), use_form=True)
        if payload.get("status") == 1 and payload.get("invoice_key"):
            self._set_reference_number(str(payload["invoice_key"]))
        else:
            self._set_transaction_status_text(str(payload.get("status") or payload))
            logging.critical("Poolam gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        invoice_key = request.GET.get("invoice_key") or request.POST.get("invoice_key")
        self._set_reference_number(str(invoice_key))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"api_key": self._merchant_code}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(
            self._verify_api_url.format(self.get_reference_number()),
            data=self.get_verify_data(),
            use_form=True,
        )
        if payload.get("status") == 1:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Poolam gateway unapprove payment")
