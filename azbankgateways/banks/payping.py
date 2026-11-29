import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Payping(RestBankMixin, BaseBank):
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)
        self._token_api_url = "https://api.payping.ir/v3/pay/"
        self._payment_url = "https://api.payping.ir/v3/pay/start/{}"
        self._verify_api_url = "https://api.payping.ir/v3/pay/verify/"

    def get_bank_type(self):
        return BankType.PAYPING

    def set_default_settings(self):
        self._require_settings(["MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _extract_case_insensitive(self, body, key_name):
        if not isinstance(body, dict):
            return None
        for key, value in body.items():
            if str(key).lower() == key_name.lower():
                return value
        return None

    def get_pay_data(self):
        data = {
            "amount": int(self.get_gateway_amount()),
            "returnUrl": self._get_gateway_callback_url(),
            "payerIdentity": self.get_mobile_number(),
            "clientRefId": str(self.get_tracking_code()),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(
            self._token_api_url,
            data=self.get_pay_data(),
            headers={
                "Accept": "application/json",
                "Authorization": f"bearer {self._merchant_code}",
            },
        )
        payment_code = self._extract_case_insensitive(payload, "paymentCode")
        if status_code == 200 and payment_code:
            self._set_reference_number(str(payment_code))
        else:
            self._set_transaction_status_text(str(payload))
            logging.critical("Payping gateway reject payment: %s", status_code)
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        client_ref_id = request.GET.get("clientRefId") or request.POST.get("clientRefId")
        payment_code = request.GET.get("paymentCode") or request.POST.get("paymentCode")
        if client_ref_id:
            self._set_tracking_code(client_ref_id)
        if payment_code:
            self._set_reference_number(str(payment_code))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        ref_id = request.GET.get("refid") or request.POST.get("refid")
        return {"paymentRefId": ref_id}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        status_code, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={
                "Accept": "application/json",
                "Authorization": f"bearer {self._merchant_code}",
            },
        )
        if status_code == 200:
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Payping gateway unapprove payment: %s", status_code)
