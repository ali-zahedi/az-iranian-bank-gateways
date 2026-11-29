"""Default settings for messaging."""

from django.conf import settings

from azbankgateways.apps import AZIranianBankGatewaysConfig


BANK_CLASS = getattr(
    settings,
    "CLASS",
    {
        "BMI": "azbankgateways.banks.BMI",
        "SEP": "azbankgateways.banks.SEP",
        "ZARINPAL": "azbankgateways.banks.Zarinpal",
        "ZIBAL": "azbankgateways.banks.Zibal",
        "BAHAMTA": "azbankgateways.banks.Bahamta",
        "MELLAT": "azbankgateways.banks.Mellat",
        "IRANDARGAH": "azbankgateways.banks.irandargah.IranDargah",
        "ASANPARDAKHT": "azbankgateways.banks.asanpardakht.AsanPardakht",
        "PARSIAN": "azbankgateways.banks.Parsian",
        "PASARGAD": "azbankgateways.banks.Pasargad",
        "IRANKISH": "azbankgateways.banks.Irankish",
        "SEPEHR": "azbankgateways.banks.Sepehr",
        "PNA": "azbankgateways.banks.Pna",
        "PAYPING": "azbankgateways.banks.Payping",
        "VANDAR": "azbankgateways.banks.Vandar",
        "NEXTPAY": "azbankgateways.banks.Nextpay",
        "JIBIT": "azbankgateways.banks.Jibit",
        "AQAYEPARDAKHT": "azbankgateways.banks.Aqayepardakht",
        "ATIPAY": "azbankgateways.banks.Atipay",
        "DARACARD": "azbankgateways.banks.Daracard",
        "FANAVACARD": "azbankgateways.banks.Fanavacard",
        "GOOYAPAY": "azbankgateways.banks.Gooyapay",
        "MINIPAY": "azbankgateways.banks.Minipay",
        "NOVINOPAY": "azbankgateways.banks.Novinopay",
        "OMIDPAY": "azbankgateways.banks.Omidpay",
        "PANAPAL": "azbankgateways.banks.Panapal",
        "PARSPAL": "azbankgateways.banks.Parspal",
        "PAYFA": "azbankgateways.banks.Payfa",
        "PAYSTAR": "azbankgateways.banks.Paystar",
        "POOLAM": "azbankgateways.banks.Poolam",
        "RAYANPAY": "azbankgateways.banks.Rayanpay",
        "REFAH": "azbankgateways.banks.Refah",
        "SAMAN": "azbankgateways.banks.Saman",
        "SEPORDEH": "azbankgateways.banks.Sepordeh",
        "SHEPA": "azbankgateways.banks.Shepa",
        "SIZPAY": "azbankgateways.banks.Sizpay",
        "TOMAN": "azbankgateways.banks.Toman",
        "AZKI": "azbankgateways.banks.Azki",
        "BAJET": "azbankgateways.banks.Bajet",
        "DIGIFY": "azbankgateways.banks.Digify",
        "DIGIPAY": "azbankgateways.banks.Digipay",
        "ETEBARINO": "azbankgateways.banks.Etebarino",
        "SNAPPPAY": "azbankgateways.banks.SnappPay",
        "TOROBPAY": "azbankgateways.banks.TorobPay",
        "BITPAY": "azbankgateways.banks.Bitpay",
        "CRYPTOMUS": "azbankgateways.banks.Cryptomus",
        "PAYPAL": "azbankgateways.banks.Paypal",
        "SKRILL": "azbankgateways.banks.Skrill",
        "STRIPE": "azbankgateways.banks.Stripe",
        "XENDIT": "azbankgateways.banks.Xendit",
        "YEKPAY": "azbankgateways.banks.Yekpay",
    },
)
_AZ_IRANIAN_BANK_GATEWAYS = getattr(settings, "AZ_IRANIAN_BANK_GATEWAYS", {})
BANK_PRIORITIES = _AZ_IRANIAN_BANK_GATEWAYS.get("BANK_PRIORITIES", [])
BANK_GATEWAYS = _AZ_IRANIAN_BANK_GATEWAYS.get("GATEWAYS", {})
BANK_DEFAULT = _AZ_IRANIAN_BANK_GATEWAYS.get("DEFAULT", "BMI")
BANK_TIMEOUT = _AZ_IRANIAN_BANK_GATEWAYS.get("BANK_TIMEOUT", 5)
SETTING_VALUE_READER_CLASS = _AZ_IRANIAN_BANK_GATEWAYS.get(
    "SETTING_VALUE_READER_CLASS", "azbankgateways.readers.DefaultReader"
)
CURRENCY = _AZ_IRANIAN_BANK_GATEWAYS.get("CURRENCY", "IRR")
TRACKING_CODE_QUERY_PARAM = _AZ_IRANIAN_BANK_GATEWAYS.get("TRACKING_CODE_QUERY_PARAM", "tc")
TRACKING_CODE_LENGTH = _AZ_IRANIAN_BANK_GATEWAYS.get("TRACKING_CODE_LENGTH", 16)
IS_SAMPLE_FORM_ENABLE = _AZ_IRANIAN_BANK_GATEWAYS.get("IS_SAMPLE_FORM_ENABLE", False)
IS_SAFE_GET_GATEWAY_PAYMENT = _AZ_IRANIAN_BANK_GATEWAYS.get("IS_SAFE_GET_GATEWAY_PAYMENT", False)
CUSTOM_APP = _AZ_IRANIAN_BANK_GATEWAYS.get("CUSTOM_APP")
if CUSTOM_APP:
    CALLBACK_NAMESPACE = f"{CUSTOM_APP}:{AZIranianBankGatewaysConfig.name}:callback"
    GO_TO_BANK_GATEWAY_NAMESPACE = f"{CUSTOM_APP}:{AZIranianBankGatewaysConfig.name}:go-to-bank-gateway"
    SAMPLE_RESULT_NAMESPACE = f"{CUSTOM_APP}:{AZIranianBankGatewaysConfig.name}:sample-result"
else:
    CALLBACK_NAMESPACE = _AZ_IRANIAN_BANK_GATEWAYS.get(
        "CALLBACK_NAMESPACE", f"{AZIranianBankGatewaysConfig.name}:callback"
    )
    GO_TO_BANK_GATEWAY_NAMESPACE = _AZ_IRANIAN_BANK_GATEWAYS.get(
        "GO_TO_BANK_GATEWAY_NAMESPACE", f"{AZIranianBankGatewaysConfig.name}:go-to-bank-gateway"
    )
    SAMPLE_RESULT_NAMESPACE = _AZ_IRANIAN_BANK_GATEWAYS.get(
        "SAMPLE_RESULT_NAMESPACE", f"{AZIranianBankGatewaysConfig.name}:sample-result"
    )
