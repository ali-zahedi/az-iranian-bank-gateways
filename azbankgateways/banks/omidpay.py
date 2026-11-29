import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Omidpay(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _merchant_code = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._token_api_url = "https://ref.sayancard.ir/ref-payment/RestServices/mts/generateTokenWithNoSign/"
        self._payment_url = "https://say.shaparak.ir/_ipgw_/MainTemplate/payment/"
        self._verify_api_url = "https://ref.sayancard.ir/ref-payment/RestServices/mts/verifyMerchantTrans/"

    def get_bank_type(self):
        return BankType.OMIDPAY

    def set_default_settings(self):
        self._require_settings(["USERNAME", "PASSWORD", "MERCHANT_CODE"])

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"token": self.get_reference_number(), "language": "fa"}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def _ws_context(self):
        return {"UserId": self._username, "Password": self._password}

    def get_pay_data(self):
        data = {
            "WSContext": self._ws_context(),
            "TransType": "EN_GOODS",
            "ReserveNum": str(self.get_tracking_code()),
            "MerchantId": self._merchant_code,
            "Amount": int(self.get_gateway_amount()),
            "RedirectUrl": self._get_gateway_callback_url(),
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
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        if status_code == 200 and payload.get("Result") == "erSucceed" and payload.get("Token"):
            self._set_reference_number(str(payload["Token"]))
        else:
            self._set_transaction_status_text(str(payload.get("Result") or payload))
            logging.critical("Omidpay gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        token = request.POST.get("token") or request.GET.get("token")
        self._set_reference_number(str(token))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        request = self.get_request()
        return {
            "WSContext": self._ws_context(),
            "Token": self.get_reference_number(),
            "RefNum": request.POST.get("RefNum") or request.GET.get("RefNum"),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(
            self._verify_api_url,
            data=self.get_verify_data(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        if payload.get("Result") == "erSucceed":
            self._set_payment_status(PaymentStatus.COMPLETE)
            self._save_extra_information(payload)
        else:
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            logging.debug("Omidpay gateway unapprove payment")
