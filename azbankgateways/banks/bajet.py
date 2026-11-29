import logging

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Bajet(RestBankMixin, BaseBank):
    _username = None
    _password = None
    _terminal_code = None
    _base_url = "https://jetpay.mybajet.ir"

    def __init__(self, **kwargs):
        self._payment_url = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)

    def get_bank_type(self):
        return BankType.BAJET

    def set_default_settings(self):
        self._require_settings(
            ["USERNAME", "PASSWORD", "TERMINAL_CODE"],
            optional_keys={"BASE_URL": "https://jetpay.mybajet.ir"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {}

    def _get_gateway_payment_method_parameter(self):
        return "GET"

    def _post(self, operation, payload, token=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        status_code, body = self._request_json(
            f"{self._base_url.rstrip('/')}/api/v1/jetpay/{operation}",
            data=payload,
            headers=headers,
        )
        if status_code != 200 or body.get("status") != 200 or body.get("success") is not True:
            raise BankGatewayRejectPayment(f"Bajet {operation} failed")
        return body.get("result") or {}

    def _get_token(self):
        result = self._post(
            "token",
            {
                "username": self._username,
                "password": self._password,
                "terminalId": self._terminal_code,
            },
        )
        return result["token"]

    def get_pay_data(self):
        data = {
            "orderId": str(self.get_tracking_code()),
            "amount": int(self.get_gateway_amount()),
            "mobile": self.get_mobile_number() or "",
            "returnUrl": self._get_gateway_callback_url(),
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        token = self._get_token()
        result = self._post("order", self.get_pay_data(), token=token)
        ref_id = result.get("referenceId")
        refer_url = result.get("referUrl")
        if ref_id and refer_url:
            self._payment_url = refer_url
            self._set_reference_number(str(ref_id))
        else:
            logging.critical("Bajet gateway reject payment")
            raise BankGatewayRejectPayment("Bajet order failed")

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        ref_id = request.GET.get("referenceId") or request.POST.get("referenceId")
        if ref_id:
            self._set_reference_number(str(ref_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {"referenceId": self.get_reference_number()}

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        token = self._get_token()
        payload = self.get_verify_data()
        inquiry = self._post("inquiry", payload, token=token)
        if inquiry.get("finalStatus") != "SUCCESS" or int(inquiry.get("amount", 0)) != int(
            self.get_gateway_amount()
        ):
            self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
            return

        result = self._post("verify", payload, token=token)
        self._set_payment_status(PaymentStatus.COMPLETE)
        self._save_extra_information(result)
