import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Aqayepardakht(RestBankMixin, BaseBank):
    _pin = None
    _sandbox = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRT)
        self._token_api_url = "https://panel.aqayepardakht.ir/api/v2/create"
        self._payment_url = (
            "https://panel.aqayepardakht.ir/startpay/sandbox/{}"
            if self._sandbox
            else "https://panel.aqayepardakht.ir/startpay/{}"
        )
        self._verify_api_url = "https://panel.aqayepardakht.ir/api/v2/verify"

    def get_bank_type(self):
        return BankType.AQAYEPARDAKHT

    def set_default_settings(self):
        self._require_settings(["PIN"], optional_keys={"SANDBOX": False})

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url.format(self.get_reference_number())

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def get_pay_data(self):
        data = {
            "pin": "sandbox" if self._sandbox else self._pin,
            "amount": int(self.get_gateway_amount()),
            "callback": self._get_gateway_callback_url(),
            "invoice_id": str(self.get_tracking_code()),
            "mobile": self.get_mobile_number() or "",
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
            headers={"Accept": "application/json"},
        )
        if payload.get("status") == "success" and payload.get("transid"):
            self._set_reference_number(str(payload["transid"]))
        else:
            self._set_transaction_status_text(str(payload.get("code", "")))
            logging.critical("Aqayepardakht gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        transid = request.POST.get("transid") or request.GET.get("transid")
        self._set_reference_number(str(transid))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "pin": "sandbox" if self._sandbox else self._pin,
            "amount": int(self.get_gateway_amount()),
            "transid": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        request = self.get_request()
        tracking_number = request.POST.get("tracking_number") or request.GET.get("tracking_number")
        if not tracking_number:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Accept": "application/json"},
        )
        if payload.get("status") == "success":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Aqayepardakht gateway unapprove payment")
