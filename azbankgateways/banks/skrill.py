import hashlib
import logging
from urllib.parse import parse_qs

from azbankgateways.banks import BaseBank
from azbankgateways.banks.mixins import RestBankMixin
from azbankgateways.exceptions import BankGatewayRejectPayment
from azbankgateways.models import BankType, CurrencyEnum, PaymentStatus


class Skrill(RestBankMixin, BaseBank):
    _merchant_email = None
    _mqi_password = None
    _currency_code = "USD"
    _language = "EN"

    def __init__(self, **kwargs):
        self._session_id = ""
        super().__init__(**kwargs)
        self.set_gateway_currency(CurrencyEnum.IRR)
        self._payment_url = "https://pay.skrill.com"
        self._query_url = "https://www.skrill.com/app/query.pl"

    def get_bank_type(self):
        return BankType.SKRILL

    def set_default_settings(self):
        self._require_settings(
            ["MERCHANT_EMAIL", "MQI_PASSWORD"],
            optional_keys={"CURRENCY_CODE": "USD", "LANGUAGE": "EN"},
        )

    def _get_gateway_payment_url_parameter(self):
        return self._payment_url

    def _get_gateway_payment_parameter(self):
        return {"sid": self._session_id}

    def _get_gateway_payment_method_parameter(self):
        return "POST"

    def get_pay_data(self):
        callback = self._get_gateway_callback_url()
        data = {
            "pay_to_email": self._merchant_email,
            "transaction_id": str(self.get_tracking_code()),
            "amount": str(self.get_gateway_amount()),
            "currency": self._currency_code,
            "language": self._language,
            "return_url": callback,
            "cancel_url": callback,
            "prepare_only": "1",
        }
        data.update(self.get_custom_data())
        return data

    def prepare_pay(self):
        super().prepare_pay()

    def pay(self):
        super().pay()
        status_code, payload = self._request_json(self._payment_url, data=self.get_pay_data(), use_form=True)
        session_id = str(payload.get("raw", "")).strip()
        if status_code == 200 and session_id and len(session_id) <= 32 and session_id.isalnum():
            self._session_id = session_id
            self._set_reference_number(str(self.get_tracking_code()))
        else:
            self._set_transaction_status_text(session_id or "Skrill session failed")
            logging.critical("Skrill gateway reject payment")
            raise BankGatewayRejectPayment(self.get_transaction_status_text())

    def prepare_verify_from_gateway(self):
        super().prepare_verify_from_gateway()
        request = self.get_request()
        tx_id = request.GET.get("transaction_id") or request.POST.get("transaction_id")
        if tx_id:
            self._set_reference_number(str(tx_id))
        self._set_bank_record()

    def verify_from_gateway(self, request):
        super().verify_from_gateway(request)

    def get_verify_data(self):
        super().get_verify_data()
        return {
            "action": "status_trn",
            "email": self._merchant_email,
            "password": hashlib.md5(self._mqi_password.encode("utf-8")).hexdigest(),
            "trn_id": self.get_reference_number(),
        }

    def prepare_verify(self, tracking_code):
        super().prepare_verify(tracking_code)

    def verify(self, transaction_code):
        super().verify(transaction_code)
        _, payload = self._request_json(
            self._query_url,
            data=self.get_verify_data(),
            headers={"Accept": "text/html"},
            use_form=True,
        )
        raw = str(payload.get("raw", "")).strip()
        lines = raw.split("\n", 1)
        if lines and lines[0].startswith("200") and len(lines) > 1:
            details = {k: v[0] for k, v in parse_qs(lines[1]).items()}
            if details.get("status") == "2":
                self._set_payment_status(PaymentStatus.COMPLETE)
                self._save_extra_information(details)
                return

        self._set_payment_status(PaymentStatus.CANCEL_BY_USER)
        logging.debug("Skrill gateway unapprove payment")
