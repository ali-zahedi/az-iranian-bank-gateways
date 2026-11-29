import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from Crypto.PublicKey import RSA
from django.test import RequestFactory

from azbankgateways import bankfactories
from azbankgateways import default_settings as az_settings
from azbankgateways.exceptions import SettingDoesNotExist
from azbankgateways.models import BankType, PaymentStatus


RSA_TEST_KEY = RSA.generate(1024).export_key().decode("utf-8")


def make_http_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    if json_data is not None:
        resp.json.return_value = json_data
        resp.text = json.dumps(json_data)
    else:
        resp.json.side_effect = ValueError("No JSON")
        resp.text = text
    return resp


GATEWAY_SPECS = [
    {
        "bank_type": BankType.IRANDARGAH,
        "settings": {"API_KEY": "idg_test_123", "SANDBOX": 1},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                201,
                {
                    "success": True,
                    "data": {
                        "authority": "idg-auth-1",
                        "gateway_url": "https://sandbox.irandargah.com/pay/idg-auth-1",
                    },
                },
            )
        ],
        "callback": {"GET": {"authority": "idg-auth-1"}},
        "verify_responses": [
            make_http_response(200, {"success": True, "data": {"ref_id": "idg-ref-1", "status": "VERIFIED"}})
        ],
    },
    {
        "bank_type": BankType.PARSIAN,
        "settings": {"MERCHANT_CODE": "test-pin"},
        "kind": "soap",
        "pay_soap": lambda: SimpleNamespace(Status=0, Token=123456, Message="OK"),
        "callback": {"GET": {"Token": "123456"}},
        "verify_soap": lambda: SimpleNamespace(Status=0, RRN=987654, Message="OK"),
    },
    {
        "bank_type": BankType.PASARGAD,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "TERMINAL_CODE": "123"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"resultCode": 0, "token": "jwt-tok"}),
            make_http_response(200, {"resultCode": 0, "data": {"url": "https://pep.shaparak.ir/pay/1"}}),
        ],
        "callback": {"GET": {"invoiceId": "__TRACKING__"}},
        "verify_responses": [
            make_http_response(200, {"resultCode": 0, "token": "jwt-tok"}),
            make_http_response(
                200,
                {
                    "resultCode": 0,
                    "data": {"status": 0, "amount": 50000, "url": "url-id-1"},
                },
            ),
            make_http_response(200, {"resultCode": 0, "token": "jwt-tok"}),
            make_http_response(200, {"resultCode": 0, "data": {"maskedCardNumber": "6037****1234"}}),
        ],
    },
    {
        "bank_type": BankType.IRANKISH,
        "settings": {
            "TERMINAL_CODE": "12345678",
            "PASSWORD": "1234",
            "ACCEPTOR_ID": "9999",
            "PUB_KEY": RSA_TEST_KEY,
        },
        "kind": "http",
        "pay_responses": [make_http_response(200, {"responseCode": "00", "result": {"token": "ik-tok"}})],
        "callback": {
            "POST": {
                "token": "ik-tok",
                "responseCode": "00",
                "retrievalReferenceNumber": "111222",
                "systemTraceAuditNumber": "333",
            }
        },
        "verify_responses": [make_http_response(200, {"responseCode": "00"})],
    },
    {
        "bank_type": BankType.SEPEHR,
        "settings": {"TERMINAL_CODE": "112233"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"Status": 0, "Accesstoken": "sep-tok"})],
        "callback": {
            "POST": {
                "respcode": "0",
                "digitalreceipt": "dr-1",
                "invoiceid": "__TRACKING__",
            }
        },
        "verify_responses": [make_http_response(200, {"Status": "Ok", "ReturnId": 50000})],
    },
    {
        "bank_type": BankType.PNA,
        "settings": {"CORPORATION_PIN": "pin-123"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": "0", "token": "pna-tok"})],
        "callback": {"GET": {"Token": "pna-tok"}},
        "verify_responses": [make_http_response(200, {"status": "0", "rrn": "778899"})],
    },
    {
        "bank_type": BankType.PAYPING,
        "settings": {"MERCHANT_CODE": "pp-tok"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"paymentCode": "pp-code-1"})],
        "callback": {"GET": {"paymentCode": "pp-code-1", "refid": "ref-1", "clientRefId": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"cardNumber": "6219****1111"})],
    },
    {
        "bank_type": BankType.VANDAR,
        "settings": {"MERCHANT_CODE": "vn-key"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": 1, "token": "vn-tok"})],
        "callback": {"GET": {"token": "vn-tok", "payment_status": "OK"}},
        "verify_responses": [make_http_response(200, {"status": 1, "amount": 50000})],
    },
    {
        "bank_type": BankType.NEXTPAY,
        "settings": {"MERCHANT_CODE": "np-key"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"code": -1, "trans_id": "np-trans"})],
        "callback": {"GET": {"trans_id": "np-trans", "order_id": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"code": 0, "Shaparak_Ref_Id": "9988"})],
    },
    {
        "bank_type": BankType.JIBIT,
        "settings": {"API_KEY": "jb-k", "API_SECRET": "jb-s"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"accessToken": "jb-jwt"}),
            make_http_response(
                200, {"purchaseId": "jb-pid", "pspSwitchingUrl": "https://jibit.ir/pay/1"}
            ),
        ],
        "callback": {"GET": {"purchaseId": "jb-pid"}},
        "verify_responses": [
            make_http_response(200, {"accessToken": "jb-jwt"}),
            make_http_response(200, {"status": "SUCCESSFUL"}),
        ],
    },
    {
        "bank_type": BankType.AQAYEPARDAKHT,
        "settings": {"PIN": "aq-pin"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": "success", "transid": "aq-tr"})],
        "callback": {"POST": {"transid": "aq-tr", "tracking_number": "12345"}},
        "verify_responses": [make_http_response(200, {"status": "success"})],
    },
    {
        "bank_type": BankType.ATIPAY,
        "settings": {"API_KEY": "at-key"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": 1, "token": "at-tok"})],
        "callback": {"POST": {"state": "OK", "referenceNumber": "at-ref", "reservationNumber": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"amount": 50000})],
    },
    {
        "bank_type": BankType.DARACARD,
        "settings": {
            "MERCHANT_CODE": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3",
            "TERMINAL_CODE": "1234",
        },
        "kind": "http",
        "pay_responses": [make_http_response(200, {"ResultData": {"PurchaseToken": "dc-tok"}})],
        "callback": {"GET": {"Token": "dc-tok"}},
        "verify_responses": [make_http_response(200, {"resultCode": 0, "IssuerRRN": "123"})],
    },
    {
        "bank_type": BankType.FANAVACARD,
        "settings": {"USERNAME": "u", "PASSWORD": "p"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"Result": "erSucceed", "Token": "fn-tok"})],
        "callback": {"POST": {"token": "fn-tok", "RefNum": "fn-ref", "transactionAmount": "50000"}},
        "verify_responses": [make_http_response(200, {"Result": "erSucceed", "Amount": 50000})],
    },
    {
        "bank_type": BankType.GOOYAPAY,
        "settings": {"MERCHANT_CODE": "gp-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"Status": 100, "Authority": "gp-auth"})],
        "callback": {"GET": {"Authority": "gp-auth", "PaymentStatus": "OK"}},
        "verify_responses": [make_http_response(200, {"Status": 100, "RefID": "gp-ref"})],
    },
    {
        "bank_type": BankType.MINIPAY,
        "settings": {"MERCHANT_CODE": "mp-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"data": {"authority": "mp-auth"}})],
        "callback": {"GET": {"Authority": "mp-auth"}},
        "verify_responses": [make_http_response(200, {"data": {"id": "mp-ref"}})],
    },
    {
        "bank_type": BankType.NOVINOPAY,
        "settings": {"MERCHANT_CODE": "nv-m"},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                200,
                {"status": 100, "data": {"authority": "nv-auth", "payment_url": "https://novinopay.com/p/1"}},
            )
        ],
        "callback": {"GET": {"Authority": "nv-auth", "PaymentStatus": "OK"}},
        "verify_responses": [make_http_response(200, {"status": 100, "data": {"ref_id": "nv-ref"}})],
    },
    {
        "bank_type": BankType.OMIDPAY,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "MERCHANT_CODE": "om-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"Result": "erSucceed", "Token": "om-tok"})],
        "callback": {"POST": {"token": "om-tok", "RefNum": "om-ref"}},
        "verify_responses": [make_http_response(200, {"Result": "erSucceed", "RefNum": "om-ref"})],
    },
    {
        "bank_type": BankType.PANAPAL,
        "settings": {"MERCHANT_CODE": "pn-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"Status": 100, "Authority": "pn-auth"})],
        "callback": {"GET": {"Authority": "pn-auth", "PaymentStatus": "OK"}},
        "verify_responses": [make_http_response(200, {"Status": 100, "RefID": "pn-ref"})],
    },
    {
        "bank_type": BankType.PARSPAL,
        "settings": {"MERCHANT_CODE": "pr-m"},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                200,
                {"status": "ACCEPTED", "payment_id": "pr-pid", "link": "https://parspal.com/p/1"},
            )
        ],
        "callback": {"POST": {"payment_id": "pr-pid", "status": "100", "receipt_number": "rc-1"}},
        "verify_responses": [make_http_response(200, {"status": "SUCCESSFUL"})],
    },
    {
        "bank_type": BankType.PAYFA,
        "settings": {"API_KEY": "pf-k"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"paymentId": "pf-pid"})],
        "callback": {"GET": {"paymentId": "pf-pid"}},
        "verify_responses": [make_http_response(200, {"transactionId": "pf-tx"})],
    },
    {
        "bank_type": BankType.PAYSTAR,
        "settings": {"GATEWAY_ID": "ps-gw", "SIGN_KEY": "ps-sign"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": 1, "data": {"ref_num": "ps-ref", "token": "ps-tok"}})],
        "callback": {"POST": {"ref_num": "ps-ref", "tracking_code": "ps-tr", "card_number": "6037****"}},
        "verify_responses": [make_http_response(200, {"status": 1})],
    },
    {
        "bank_type": BankType.POOLAM,
        "settings": {"MERCHANT_CODE": "pl-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": 1, "invoice_key": "pl-key"})],
        "callback": {"GET": {"invoice_key": "pl-key"}},
        "verify_responses": [make_http_response(200, {"status": 1, "bank_code": "123"})],
    },
    {
        "bank_type": BankType.RAYANPAY,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "CLIENT_ID": "c"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, text="rayan-jwt"),
            make_http_response(200, {"bankRedirectHtml": '<input name="RefId" value="ry-ref">'}),
        ],
        "callback": {"POST": {"referenceId": "__TRACKING__"}},
        "verify_responses": [
            make_http_response(200, text="rayan-jwt"),
            make_http_response(200, {"paymentId": "ry-pid"}),
        ],
    },
    {
        "bank_type": BankType.REFAH,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "TERMINAL_CODE": "123"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"success": True, "data": {"token": "rf-tok"}})],
        "callback": {"GET": {"Token": "rf-tok", "RRN": "1234", "status": "0"}},
        "verify_responses": [make_http_response(200, {"success": True, "data": {"rrn": "1234"}})],
    },
    {
        "bank_type": BankType.SAMAN,
        "settings": {"MERCHANT_CODE": "sm-m"},
        "kind": "soap",
        "pay_soap": lambda: "sm-tok",
        "callback": {"POST": {"RefNum": "sm-ref", "ResNum": "__TRACKING__"}},
        "verify_soap": lambda: 50000,
    },
    {
        "bank_type": BankType.SEPORDEH,
        "settings": {"MERCHANT_CODE": "sp-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"status": 200, "information": {"invoice_id": "sp-inv"}})],
        "callback": {"GET": {"authority": "sp-inv"}},
        "verify_responses": [make_http_response(200, {"status": 200})],
    },
    {
        "bank_type": BankType.SHEPA,
        "settings": {"MERCHANT_CODE": "sh-m"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"result": {"token": "sh-tok"}})],
        "callback": {"GET": {"token": "sh-tok", "status": "success"}},
        "verify_responses": [make_http_response(200, {"result": {"refid": "sh-ref"}})],
    },
    {
        "bank_type": BankType.SIZPAY,
        "settings": {"MERCHANT_CODE": "sz-m", "TERMINAL_CODE": "1", "USERNAME": "u", "PASSWORD": "p"},
        "kind": "soap",
        "pay_soap": lambda: json.dumps({"ResCod": "00", "Token": "sz-tok"}),
        "callback": {"POST": {"Token": "sz-tok", "ResCod": "00"}},
        "verify_soap": lambda: json.dumps({"ResCod": "00", "RefNo": "sz-ref"}),
    },
    {
        "bank_type": BankType.TOMAN,
        "settings": {"SHOP_SLUG": "shop", "AUTH_CODE": "code"},
        "kind": "http",
        "pay_responses": [make_http_response(200, {"trace_number": "tm-trace"})],
        "callback": {"GET": {"trace_number": "tm-trace", "state": "funded"}},
        "verify_responses": [make_http_response(200, {"ok": True})],
    },
    {
        "bank_type": BankType.AZKI,
        "settings": {"MERCHANT_CODE": "az-m", "KEY": "00" * 32},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                200,
                {"rsCode": 0, "result": {"ticket_id": "az-tkt", "payment_uri": "https://azkivam.com/p/1"}},
            )
        ],
        "callback": {"GET": {"ticketId": "az-tkt"}},
        "verify_responses": [
            make_http_response(200, {"rsCode": 0, "result": {"status": 8}}),
            make_http_response(200, {"rsCode": 0, "result": {}}),
        ],
    },
    {
        "bank_type": BankType.BAJET,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "TERMINAL_CODE": "1"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"status": 200, "success": True, "result": {"token": "bj-jwt"}}),
            make_http_response(
                200,
                {
                    "status": 200,
                    "success": True,
                    "result": {"referenceId": "bj-ref", "referUrl": "https://jetpay.mybajet.ir/p/1"},
                },
            ),
        ],
        "callback": {"GET": {"referenceId": "bj-ref"}},
        "verify_responses": [
            make_http_response(200, {"status": 200, "success": True, "result": {"token": "bj-jwt"}}),
            make_http_response(
                200,
                {"status": 200, "success": True, "result": {"finalStatus": "SUCCESS", "amount": 50000}},
            ),
            make_http_response(
                200,
                {"status": 200, "success": True, "result": {"creditAmount": 50000, "cashAmount": 0}},
            ),
        ],
    },
    {
        "bank_type": BankType.DIGIFY,
        "settings": {"API_KEY": "df-k", "BASE_URL": "https://digify.example.com"},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                200, {"order_uuid": "df-uuid", "order_start_url": "https://digify.example.com/start/1"}
            )
        ],
        "callback": {"GET": {"order_uuid": "df-uuid", "merchant_order_id": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"is_paid": True, "status": 9})],
    },
    {
        "bank_type": BankType.DIGIPAY,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "CLIENT_ID": "c", "CLIENT_SECRET": "s"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"access_token": "dp-tok"}),
            make_http_response(200, {"ticket": "dp-tkt", "redirectUrl": "https://mydigipay.com/p/1"}),
        ],
        "callback": {"POST": {"providerId": "__TRACKING__", "trackingCode": "dp-tr", "type": "11"}},
        "verify_responses": [
            make_http_response(200, {"access_token": "dp-tok"}),
            make_http_response(200, {"result": {"status": "SUCCESS"}}),
        ],
    },
    {
        "bank_type": BankType.ETEBARINO,
        "settings": {"MERCHANT_CODE": "et-m", "TERMINAL_CODE": "1", "USERNAME": "u", "PASSWORD": "p"},
        "kind": "http",
        "pay_responses": [make_http_response(200, text="et-tok")],
        "callback": {"GET": {"token": "et-tok", "referenceCode": "et-ref"}},
        "verify_responses": [make_http_response(200, {"ok": True})],
    },
    {
        "bank_type": BankType.SNAPPPAY,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "CLIENT_ID": "c", "CLIENT_SECRET": "s"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"access_token": "sn-tok"}),
            make_http_response(
                200,
                {
                    "successful": True,
                    "response": {"paymentToken": "sn-ptok", "paymentPageUrl": "https://snapppay.ir/p/1"},
                },
            ),
        ],
        "callback": {"POST": {"transactionId": "__TRACKING__"}},
        "verify_responses": [
            make_http_response(200, {"access_token": "sn-tok"}),
            make_http_response(200, {"successful": True}),
        ],
    },
    {
        "bank_type": BankType.TOROBPAY,
        "settings": {"USERNAME": "u", "PASSWORD": "p", "CLIENT_ID": "c", "CLIENT_SECRET": "s"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"access_token": "tb-tok"}),
            make_http_response(
                200,
                {
                    "successful": True,
                    "response": {"paymentToken": "tb-ptok", "paymentPageUrl": "https://torobpay.com/p/1"},
                },
            ),
        ],
        "callback": {"POST": {"transactionId": "__TRACKING__"}},
        "verify_responses": [
            make_http_response(200, {"access_token": "tb-tok"}),
            make_http_response(200, {"successful": True}),
        ],
    },
    {
        "bank_type": BankType.BITPAY,
        "settings": {"API_TOKEN": "bp-tok"},
        "kind": "http",
        "pay_responses": [make_http_response(200, text="123456")],
        "callback": {"GET": {"id_get": "123456", "trans_id": "654321"}},
        "verify_responses": [make_http_response(200, {"status": 1, "amount": 50000})],
    },
    {
        "bank_type": BankType.CRYPTOMUS,
        "settings": {"MERCHANT_CODE": "cm-m", "API_KEY": "cm-k"},
        "kind": "http",
        "pay_responses": [
            make_http_response(
                200, {"result": {"uuid": "cm-uuid", "url": "https://pay.cryptomus.com/p/1"}}
            )
        ],
        "callback": {"GET": {"order_id": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"result": {"payment_status": "paid"}})],
    },
    {
        "bank_type": BankType.PAYPAL,
        "settings": {"CLIENT_ID": "pp-c", "CLIENT_SECRET": "pp-s"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"access_token": "pp-oauth"}),
            make_http_response(201, {"id": "pp-order-1"}),
        ],
        "callback": {"GET": {"token": "pp-order-1"}},
        "verify_responses": [
            make_http_response(200, {"access_token": "pp-oauth"}),
            make_http_response(201, {"status": "COMPLETED", "id": "pp-order-1"}),
        ],
    },
    {
        "bank_type": BankType.SKRILL,
        "settings": {"MERCHANT_EMAIL": "m@example.com", "MQI_PASSWORD": "secret"},
        "kind": "http",
        "pay_responses": [make_http_response(200, text="SKRILLSID123")],
        "callback": {"GET": {"transaction_id": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, text="200\t\tOK\nstatus=2&amount=50000")],
    },
    {
        "bank_type": BankType.STRIPE,
        "settings": {"SECRET_KEY": "sk_test_123"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/1"})
        ],
        "callback": {"GET": {"session_id": "cs_test_1"}},
        "verify_responses": [make_http_response(200, {"payment_status": "paid", "id": "cs_test_1"})],
    },
    {
        "bank_type": BankType.XENDIT,
        "settings": {"SECRET_KEY": "xnd_test_123"},
        "kind": "http",
        "pay_responses": [
            make_http_response(200, {"id": "xnd-inv-1", "invoice_url": "https://checkout.xendit.co/1"})
        ],
        "callback": {"GET": {"invoice_id": "xnd-inv-1", "external_id": "__TRACKING__"}},
        "verify_responses": [make_http_response(200, {"id": "xnd-inv-1", "status": "PAID", "amount": 50000})],
    },
    {
        "bank_type": BankType.YEKPAY,
        "settings": {"MERCHANT_CODE": "yk-m"},
        "kind": "soap",
        "pay_soap": lambda: json.dumps({"Code": 100, "Authority": "yk-auth"}),
        "callback": {"GET": {"authority": "yk-auth"}},
        "verify_soap": lambda: json.dumps({"Code": 100, "Reference": "yk-ref"}),
    },
]


def _resolve_params(params, tracking_code):
    return {
        k: (str(tracking_code) if v == "__TRACKING__" else v)
        for k, v in params.items()
    }


@pytest.mark.django_db
@pytest.mark.parametrize("spec", GATEWAY_SPECS, ids=[s["bank_type"].value for s in GATEWAY_SPECS])
def test_gateway_pay_and_verify(spec, monkeypatch):
    bank_type = spec["bank_type"]
    monkeypatch.setitem(az_settings.BANK_GATEWAYS, bank_type.value, spec["settings"])

    factory = bankfactories.BankFactory()
    bank = factory.create(bank_type)
    assert bank.get_bank_type() == bank_type

    rf = RequestFactory()
    req = rf.get("/pay/")
    bank.set_request(req)
    bank.set_amount(50000)
    bank.set_mobile_number("09123456789")
    bank.set_client_callback_url("/done/")

    if spec["kind"] == "http":
        with patch("azbankgateways.banks.mixins.requests.request", side_effect=spec["pay_responses"]):
            bank_record = bank.ready()
    else:
        mock_client = MagicMock()
        mock_client.service.SalePaymentRequest.return_value = spec["pay_soap"]()
        mock_client.service.RequestToken.return_value = spec["pay_soap"]()
        mock_client.service.GetToken2.return_value = spec["pay_soap"]()
        mock_client.service.request.return_value = spec["pay_soap"]()
        with patch.object(bank, "_get_client", return_value=mock_client):
            bank_record = bank.ready()

    assert bank_record.status == PaymentStatus.WAITING
    gw_info = bank.get_gateway()
    assert gw_info["url"]
    assert gw_info["method"] in ("GET", "POST")

    # Simulate callback from bank
    cb_spec = spec["callback"]
    if "POST" in cb_spec:
        cb_req = rf.post("/callback/", data=_resolve_params(cb_spec["POST"], bank.get_tracking_code()))
    else:
        cb_req = rf.get("/callback/", data=_resolve_params(cb_spec["GET"], bank.get_tracking_code()))

    verify_bank = factory.create(bank_type)
    if spec["kind"] == "http":
        with patch("azbankgateways.banks.mixins.requests.request", side_effect=spec["verify_responses"]):
            verify_bank.verify_from_gateway(cb_req)
    else:
        mock_client = MagicMock()
        mock_client.service.ConfirmPayment.return_value = spec["verify_soap"]()
        mock_client.service.VerifyTransaction.return_value = spec["verify_soap"]()
        mock_client.service.Confirm2.return_value = spec["verify_soap"]()
        mock_client.service.verify.return_value = spec["verify_soap"]()
        with patch.object(verify_bank, "_get_client", return_value=mock_client):
            verify_bank.verify_from_gateway(cb_req)

    bank_record.refresh_from_db()
    assert bank_record.status == PaymentStatus.COMPLETE


@pytest.mark.parametrize("spec", GATEWAY_SPECS, ids=[s["bank_type"].value for s in GATEWAY_SPECS])
def test_gateway_missing_settings_raises(spec, monkeypatch):
    bank_type = spec["bank_type"]
    monkeypatch.setitem(az_settings.BANK_GATEWAYS, bank_type.value, {})
    factory = bankfactories.BankFactory()
    with pytest.raises(SettingDoesNotExist):
        factory.create(bank_type)
